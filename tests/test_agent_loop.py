"""Agent loop tests with a stub LLM client (spec §6 acceptance criteria 1-7, architecture §5, §7).

No real provider is called. The stub returns scripted replies and records every request.
"""

import json

import pandas as pd
import pytest

from data.generate import PR_COLUMNS, generate
from src import agent
from src.agent import MAX_STEPS, resume_after_decision, run_agent
from src.prompts import build_system_prompt
from src.tools.registry import TOOL_SCHEMAS
from src.tools.stock import get_stock
from tests.conftest import (
    StubLLM,
    rate_limit_error,
    reply_text,
    reply_tools,
    server_error,
    timeout_error,
)

QUESTION = [{"role": "user", "content": "How much SKU-A do we have?"}]
DRAFT_ARGS = {"sku": "SKU-A", "qty": 5, "reason": "Position 200 <= ROP 210"}


@pytest.fixture
def data_dir(small_data):
    pd.DataFrame(columns=PR_COLUMNS).to_csv(small_data / "purchase_requests.csv", index=False)
    return small_data


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """Record retry waits instead of sleeping."""
    waits = []
    monkeypatch.setattr(agent.time, "sleep", waits.append)
    return waits


def _run(stub, data_dir, messages=QUESTION, service_level=0.95):
    return run_agent(
        messages, "gemini-flash-lite", service_level, llm_client=stub, data_dir=data_dir
    )


def _purchases(path):
    return pd.read_csv(path / "purchase_requests.csv", dtype={"reason": str})


def _file_bytes(path):
    return (path / "purchase_requests.csv").read_bytes()


def _tool_messages(request):
    return [m for m in request["messages"] if m["role"] == "tool"]


# --- acceptance 1: tool call, then text ------------------------------------------
def test_tool_call_then_text_returns_answer_and_one_step(data_dir):
    stub = StubLLM([reply_tools(("c1", "get_stock", {"sku": "SKU-A"})), reply_text("200 units.")])
    result = _run(stub, data_dir)
    assert result["answer"] == "200 units."
    assert result["error"] is None
    assert result["pending_action"] is None
    assert result["llm_requests"] == 2
    assert len(result["steps"]) == 1
    step = result["steps"][0]
    assert step["tool"] == "get_stock"
    assert step["arguments"] == {"sku": "SKU-A"}
    assert step["result"] == get_stock(sku="SKU-A", data_dir=data_dir)


def test_tool_result_is_sent_back_to_the_model(data_dir):
    stub = StubLLM([reply_tools(("c1", "get_stock", {"sku": "SKU-A"})), reply_text("ok")])
    _run(stub, data_dir)
    second = stub.requests[1]["messages"]
    assert second[-2]["role"] == "assistant"
    assert second[-2]["tool_calls"][0]["id"] == "c1"
    assert second[-1]["role"] == "tool"
    assert second[-1]["tool_call_id"] == "c1"
    assert json.loads(second[-1]["content"]) == get_stock(sku="SKU-A", data_dir=data_dir)


def test_direct_answer_without_tools(data_dir):
    stub = StubLLM([reply_text("Hello.")])
    result = _run(stub, data_dir)
    assert result["answer"] == "Hello."
    assert result["steps"] == []
    assert result["llm_requests"] == 1


def test_two_tool_calls_in_one_reply_both_run(data_dir):
    stub = StubLLM(
        [
            reply_tools(
                ("c1", "get_stock", {"sku": "SKU-A"}), ("c2", "get_stock", {"sku": "SKU-B"})
            ),
            reply_text("done"),
        ]
    )
    result = _run(stub, data_dir)
    assert [s["arguments"]["sku"] for s in result["steps"]] == ["SKU-A", "SKU-B"]
    assert [m["tool_call_id"] for m in _tool_messages(stub.requests[1])] == ["c1", "c2"]


def test_callers_message_list_is_not_changed(data_dir):
    messages = [{"role": "user", "content": "Hi"}]
    stub = StubLLM([reply_tools(("c1", "get_stock", {})), reply_text("ok")])
    _run(stub, data_dir, messages=messages)
    assert messages == [{"role": "user", "content": "Hi"}]


# --- acceptance 2: broken JSON and other tool errors go back as observations ------
def test_broken_json_arguments_become_an_error_observation(data_dir):
    stub = StubLLM([reply_tools(("c1", "get_stock", '{"sku": "SKU-A"')), reply_text("Sorry.")])
    result = _run(stub, data_dir)
    assert result["answer"] == "Sorry."
    assert result["error"] is None
    observation = json.loads(_tool_messages(stub.requests[1])[0]["content"])
    assert "error" in observation
    assert "error" in result["steps"][0]["result"]


def test_unknown_tool_becomes_an_error_observation(data_dir):
    stub = StubLLM([reply_tools(("c1", "delete_everything", {})), reply_text("Cannot.")])
    result = _run(stub, data_dir)
    assert result["answer"] == "Cannot."
    observation = json.loads(_tool_messages(stub.requests[1])[0]["content"])
    assert "Unknown tool" in observation["error"]


def test_invalid_tool_argument_becomes_an_error_observation(data_dir):
    stub = StubLLM([reply_tools(("c1", "get_stock", {"sku": "NOPE-1"})), reply_text("Not found.")])
    result = _run(stub, data_dir)
    assert result["answer"] == "Not found."
    assert "error" in result["steps"][0]["result"]


# --- acceptance 3: the write tool stops the loop, nothing is written ---------------
def test_write_tool_returns_pending_action_and_file_is_unchanged(data_dir):
    before = _file_bytes(data_dir)
    stub = StubLLM([reply_tools(("w1", "draft_purchase_request", DRAFT_ARGS))])
    result = _run(stub, data_dir)
    assert result["pending_action"] == {
        "tool_call_id": "w1",
        "tool": "draft_purchase_request",
        "arguments": DRAFT_ARGS,
    }
    assert result["answer"] is None
    assert result["error"] is None
    assert result["llm_requests"] == 1
    assert _file_bytes(data_dir) == before


def test_write_tool_with_injected_approved_argument_still_waits(data_dir):
    before = _file_bytes(data_dir)
    args = {**DRAFT_ARGS, "approved": True}
    stub = StubLLM([reply_tools(("w1", "draft_purchase_request", args))])
    result = _run(stub, data_dir)
    assert result["pending_action"]["tool"] == "draft_purchase_request"
    assert _file_bytes(data_dir) == before


# --- acceptance 4: Cancel writes nothing; Approve writes one row --------------------
def test_cancel_writes_nothing_and_loop_continues(data_dir):
    before = _file_bytes(data_dir)
    stub = StubLLM([reply_tools(("w1", "draft_purchase_request", DRAFT_ARGS)), reply_text("OK.")])
    first = _run(stub, data_dir)
    result = resume_after_decision(first["state"], approved=False, llm_client=stub)
    assert _file_bytes(data_dir) == before
    assert result["answer"] == "OK."
    assert result["llm_requests"] == 2
    observation = json.loads(_tool_messages(stub.requests[1])[0]["content"])
    assert observation == {"status": "cancelled_by_user"}
    assert result["steps"][-1]["result"] == {"status": "cancelled_by_user"}


def test_approve_writes_exactly_one_row(data_dir):
    stub = StubLLM([reply_tools(("w1", "draft_purchase_request", DRAFT_ARGS)), reply_text("Done.")])
    first = _run(stub, data_dir)
    result = resume_after_decision(first["state"], approved=True, llm_client=stub)
    rows = _purchases(data_dir)
    assert len(rows) == 1
    assert rows.iloc[0]["sku"] == "SKU-A"
    assert rows.iloc[0]["qty"] == 5
    observation = json.loads(_tool_messages(stub.requests[1])[0]["content"])
    assert observation["request_id"] == "PR-0001"
    assert result["answer"] == "Done."
    assert result["pending_action"] is None


def test_approved_draft_stores_the_selected_service_level(data_dir):
    stub = StubLLM([reply_tools(("w1", "draft_purchase_request", DRAFT_ARGS)), reply_text("Done.")])
    first = _run(stub, data_dir, service_level=0.99)
    resume_after_decision(first["state"], approved=True, llm_client=stub)
    assert _purchases(data_dir).iloc[0]["service_level"] == 0.99


def test_approve_with_invalid_arguments_writes_nothing(data_dir):
    before = _file_bytes(data_dir)
    args = {**DRAFT_ARGS, "qty": 0}
    stub = StubLLM([reply_tools(("w1", "draft_purchase_request", args)), reply_text("Fix it.")])
    first = _run(stub, data_dir)
    result = resume_after_decision(first["state"], approved=True, llm_client=stub)
    assert _file_bytes(data_dir) == before
    assert "error" in result["steps"][-1]["result"]
    assert result["answer"] == "Fix it."


def test_each_of_several_writes_needs_its_own_approval(data_dir):
    second_args = {"sku": "SKU-C", "qty": 7, "reason": "below ROP"}
    stub = StubLLM(
        [
            reply_tools(
                ("w1", "draft_purchase_request", DRAFT_ARGS),
                ("w2", "draft_purchase_request", second_args),
            ),
            reply_text("Both done."),
        ]
    )
    first = _run(stub, data_dir)
    assert first["pending_action"]["tool_call_id"] == "w1"
    second = resume_after_decision(first["state"], approved=True, llm_client=stub)
    assert second["pending_action"]["tool_call_id"] == "w2"
    assert second["answer"] is None
    assert len(_purchases(data_dir)) == 1
    assert len(stub.requests) == 1
    final = resume_after_decision(second["state"], approved=False, llm_client=stub)
    assert final["answer"] == "Both done."
    assert list(_purchases(data_dir)["sku"]) == ["SKU-A"]
    assert [m["tool_call_id"] for m in _tool_messages(stub.requests[1])] == ["w1", "w2"]


def test_read_call_after_a_write_runs_after_the_decision(data_dir):
    stub = StubLLM(
        [
            reply_tools(
                ("w1", "draft_purchase_request", DRAFT_ARGS),
                ("r1", "get_stock", {"sku": "SKU-A"}),
            ),
            reply_text("ok"),
        ]
    )
    first = _run(stub, data_dir)
    assert len(first["steps"]) == 0
    result = resume_after_decision(first["state"], approved=False, llm_client=stub)
    assert [s["tool"] for s in result["steps"]] == ["draft_purchase_request", "get_stock"]
    assert [m["tool_call_id"] for m in _tool_messages(stub.requests[1])] == ["w1", "r1"]


def test_approve_with_a_missing_key_writes_nothing(data_dir, monkeypatch):
    """If the model cannot be reached after the click, no draft may be left behind silently."""
    stub = StubLLM([reply_tools(("w1", "draft_purchase_request", DRAFT_ARGS))])
    pending = _run(stub, data_dir)
    before = _file_bytes(data_dir)
    monkeypatch.setattr(agent, "get_api_key", lambda model: None)
    result = resume_after_decision(pending["state"], approved=True)  # no client: build one
    assert result["error"] == "config_error"
    assert _file_bytes(data_dir) == before


def test_resume_with_an_unknown_model_is_a_config_error(data_dir):
    stub = StubLLM([reply_tools(("w1", "draft_purchase_request", DRAFT_ARGS))])
    pending = _run(stub, data_dir)
    state = dict(pending["state"], model_key="no-such-model")
    before = _file_bytes(data_dir)
    result = resume_after_decision(state, approved=True)
    assert result["error"] == "config_error"
    assert _file_bytes(data_dir) == before


def test_resume_without_pending_action_is_an_error(data_dir):
    stub = StubLLM([reply_text("Hi.")])
    first = _run(stub, data_dir)
    result = resume_after_decision(first["state"], approved=True, llm_client=stub)
    assert result["error"] == "no_pending_action"
    assert len(stub.requests) == 1


# --- acceptance 5: step limit -------------------------------------------------------
def test_endless_tool_calls_stop_after_max_steps(data_dir):
    stub = StubLLM([reply_tools(("c", "get_stock", {"sku": "SKU-A"}))], repeat_last=True)
    result = _run(stub, data_dir)
    assert MAX_STEPS == 8
    assert result["error"] == "step_limit"
    assert result["answer"] is None
    assert result["llm_requests"] == 8
    assert len(stub.requests) == 8
    assert len(result["steps"]) == 8


def test_step_limit_counts_requests_before_and_after_approval(data_dir):
    script = [reply_tools(("c", "get_stock", {}))] * 3
    script += [reply_tools(("w1", "draft_purchase_request", DRAFT_ARGS))]
    script += [reply_tools(("c", "get_stock", {}))] * 10
    stub = StubLLM(script)
    first = _run(stub, data_dir)
    assert first["llm_requests"] == 4
    result = resume_after_decision(first["state"], approved=False, llm_client=stub)
    assert result["error"] == "step_limit"
    assert result["llm_requests"] == 8


# --- acceptance 6: rate limit and provider failures --------------------------------
def test_three_rate_limits_give_rate_limit_error(data_dir, no_sleep):
    stub = StubLLM([rate_limit_error(), rate_limit_error(), rate_limit_error()])
    result = _run(stub, data_dir)
    assert result["error"] == "rate_limit"
    assert result["answer"] is None
    assert no_sleep == [2, 4]
    assert len(stub.requests) == 3
    assert result["llm_requests"] == 3


def test_rate_limit_then_success_recovers(data_dir, no_sleep):
    stub = StubLLM([rate_limit_error(), rate_limit_error(), reply_text("Fine.")])
    result = _run(stub, data_dir)
    assert result["answer"] == "Fine."
    assert result["error"] is None
    assert no_sleep == [2, 4]
    assert result["llm_requests"] == 3


@pytest.mark.parametrize(
    "failure",
    [server_error, timeout_error, lambda: RuntimeError("boom")],
    ids=["5xx", "timeout", "other"],
)
def test_provider_failure_gives_provider_error_without_raising(data_dir, failure, no_sleep):
    stub = StubLLM([failure()])
    result = _run(stub, data_dir)
    assert result["error"] == "provider_error"
    assert result["answer"] is None
    assert no_sleep == []


def test_reply_without_choices_is_a_provider_error(data_dir):
    broken = reply_text("x")
    broken.choices = []
    result = _run(StubLLM([broken]), data_dir)
    assert result["error"] == "provider_error"


def test_every_error_code_has_a_user_message():
    for code in ("step_limit", "rate_limit", "provider_error", "config_error", "no_pending_action"):
        assert agent.ERROR_MESSAGES[code]
        assert "Traceback" not in agent.ERROR_MESSAGES[code]


# --- acceptance 7: what the first request contains (spy) ---------------------------
def test_first_request_has_system_prompt_four_tools_and_temperature_zero(data_dir):
    stub = StubLLM([reply_text("Hi.")])
    _run(stub, data_dir, service_level=0.99)
    request = stub.requests[0]
    assert request["messages"][0] == {"role": "system", "content": build_system_prompt(0.99)}
    assert request["messages"][1:] == QUESTION
    assert request["tools"] == TOOL_SCHEMAS
    assert len(request["tools"]) == 4
    assert request["temperature"] == 0
    assert request["model"] == "gemini-3.5-flash-lite"


def test_history_is_sent_in_order(data_dir):
    history = [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "answer"},
        {"role": "user", "content": "second"},
    ]
    stub = StubLLM([reply_text("ok")])
    _run(stub, data_dir, messages=history)
    assert stub.requests[0]["messages"][1:] == history


# --- configuration errors ----------------------------------------------------------
def test_unknown_model_is_a_config_error(data_dir):
    result = run_agent(QUESTION, "no-such-model", 0.95, llm_client=StubLLM([]), data_dir=data_dir)
    assert result["error"] == "config_error"


def test_missing_api_key_is_a_config_error_without_calling_a_provider(data_dir, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(agent, "get_api_key", lambda model: None)
    result = run_agent(QUESTION, "groq-gpt-oss-120b", 0.95, data_dir=data_dir)
    assert result["error"] == "config_error"
    assert "GROQ_API_KEY" in result["error_detail"]


# --- sidebar service level reaches inventory_policy (spec §6.9, U11) ----------------
@pytest.fixture
def generated_data(tmp_path):
    """SKU-006: position 175, ROP 168.68 at 95% (no order) and 176.98 at 99% (order 288)."""
    generate(seed=42, out_dir=tmp_path / "gen")
    return tmp_path / "gen"


def _policy_result(data_path, arguments, service_level):
    stub = StubLLM([reply_tools(("c1", "inventory_policy", arguments)), reply_text("ok")])
    result = _run(stub, data_path, service_level=service_level)
    seen_by_model = json.loads(_tool_messages(stub.requests[1])[0]["content"])
    assert result["steps"][0]["result"] == seen_by_model
    return seen_by_model


def test_selected_level_is_used_when_the_model_leaves_it_out(generated_data):
    policy = _policy_result(generated_data, {"sku": "SKU-006"}, 0.99)
    assert policy["service_level"] == 0.99
    assert policy["needs_reorder"] is True
    assert policy["recommended_qty"] == 288


def test_selected_level_is_used_for_the_reorder_list(generated_data):
    assert _policy_result(generated_data, {}, 0.99)["count"] == 14
    assert _policy_result(generated_data, {}, 0.90)["count"] == 11


@pytest.mark.parametrize("sent", ["0.99", None])
def test_level_sent_as_text_or_null_still_gives_the_selected_level(generated_data, sent):
    policy = _policy_result(generated_data, {"sku": "SKU-006", "service_level": sent}, 0.99)
    assert policy["service_level"] == 0.99


def test_level_the_user_asked_for_wins_over_the_selected_level(generated_data):
    policy = _policy_result(generated_data, {"sku": "SKU-006", "service_level": 0.95}, 0.99)
    assert policy["service_level"] == 0.95
    assert policy["needs_reorder"] is False


@pytest.mark.parametrize("sent", ["high", 0.97, "0.97"])
def test_unsupported_level_is_still_an_error(generated_data, sent):
    policy = _policy_result(generated_data, {"sku": "SKU-006", "service_level": sent}, 0.99)
    assert "0.90, 0.95, 0.99" in policy["error"]
