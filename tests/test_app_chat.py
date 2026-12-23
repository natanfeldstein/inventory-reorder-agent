"""T8.1 UI tests: chat, New chat, examples and friendly errors (spec §7 U1, U2, U7).

Streamlit's AppTest runs app.py in this process. run_agent is replaced by a fake, so no
provider is called.
"""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src import agent
from src.ui import EXAMPLE_QUESTIONS

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _result(answer=None, error=None, detail=None, pending=None):
    return {
        "answer": answer,
        "steps": [],
        "pending_action": pending,
        "error": error,
        "error_detail": detail,
        "llm_requests": 1,
        "state": {},
    }


@pytest.fixture
def calls(monkeypatch):
    """Replace run_agent; record each call; reply with the next scripted result."""
    recorded = {"args": [], "replies": []}

    def fake_run_agent(messages, model_key, service_level, llm_client=None, **kwargs):
        recorded["args"].append(
            {
                "messages": [dict(m) for m in messages],
                "model_key": model_key,
                "level": service_level,
            }
        )
        reply = recorded["replies"].pop(0) if recorded["replies"] else _result(answer="ok")
        if isinstance(reply, BaseException):
            raise reply
        return reply

    monkeypatch.setattr(agent, "run_agent", fake_run_agent)
    return recorded


def _app():
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


def _texts(at):
    return [m.markdown[0].value for m in at.chat_message if m.markdown]


def test_example_questions_match_the_spec():
    assert len(EXAMPLE_QUESTIONS) == 4
    assert EXAMPLE_QUESTIONS[0].startswith("What should I order today")
    assert "SKU-020" in EXAMPLE_QUESTIONS[1]
    assert "hold the stock" in EXAMPLE_QUESTIONS[2]
    assert "enough history" in EXAMPLE_QUESTIONS[3]


def test_app_starts_with_chat_input_new_chat_and_four_examples(calls):
    at = _app()
    assert len(at.chat_input) == 1
    labels = [b.label for b in at.button]
    assert "New chat" in labels
    for question in EXAMPLE_QUESTIONS:
        assert question in labels
    assert at.title[0].value


def test_typed_question_is_answered(calls):
    calls["replies"] = [_result(answer="SKU-020 needs 92 units.")]
    at = _app()
    at.chat_input[0].set_value("Why SKU-020?").run()
    assert not at.exception
    assert calls["args"][0]["messages"] == [{"role": "user", "content": "Why SKU-020?"}]
    assert _texts(at) == ["Why SKU-020?", "SKU-020 needs 92 units."]


def test_example_button_sends_its_question(calls):
    at = _app()
    next(b for b in at.button if b.label == EXAMPLE_QUESTIONS[1]).click().run()
    assert calls["args"][0]["messages"][-1] == {"role": "user", "content": EXAMPLE_QUESTIONS[1]}
    assert _texts(at)[0] == EXAMPLE_QUESTIONS[1]


def test_history_is_sent_with_the_next_question(calls):
    calls["replies"] = [_result(answer="first answer"), _result(answer="second answer")]
    at = _app()
    at.chat_input[0].set_value("first").run()
    at.chat_input[0].set_value("second").run()
    assert calls["args"][1]["messages"] == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "first answer"},
        {"role": "user", "content": "second"},
    ]


def test_new_chat_clears_the_conversation(calls):
    at = _app()
    at.chat_input[0].set_value("hello").run()
    assert _texts(at)
    next(b for b in at.button if b.label == "New chat").click().run()
    assert _texts(at) == []
    at.chat_input[0].set_value("again").run()
    assert calls["args"][-1]["messages"] == [{"role": "user", "content": "again"}]


@pytest.mark.parametrize("code", ["rate_limit", "provider_error", "step_limit"])
def test_agent_errors_show_the_fixed_message(calls, code):
    calls["replies"] = [_result(error=code, detail="HTTP 429: secret details")]
    at = _app()
    at.chat_input[0].set_value("q").run()
    assert not at.exception
    shown = [e.value for e in at.error]
    assert agent.ERROR_MESSAGES[code] in shown
    assert not any("secret details" in s for s in shown)


def test_missing_key_shows_which_variable_to_set(calls):
    detail = "API key for X is not configured. Set GROQ_API_KEY in .env (local) or Secrets."
    calls["replies"] = [_result(error="config_error", detail=detail)]
    at = _app()
    at.chat_input[0].set_value("q").run()
    assert any("GROQ_API_KEY" in e.value for e in at.error)


def test_unexpected_exception_shows_a_friendly_message_not_a_traceback(calls):
    calls["replies"] = [RuntimeError("boom at line 42")]
    at = _app()
    at.chat_input[0].set_value("q").run()
    assert not at.exception
    shown = " ".join(e.value for e in at.error)
    assert "Something went wrong" in shown
    assert "boom" not in shown and "Traceback" not in shown


def test_failed_turn_is_not_added_to_the_history(calls):
    calls["replies"] = [_result(error="rate_limit"), _result(answer="fine")]
    at = _app()
    at.chat_input[0].set_value("first").run()
    at.chat_input[0].set_value("second").run()
    assert calls["args"][1]["messages"] == [{"role": "user", "content": "second"}]


# --- T8.2: agent steps expander and tables (U3, U4) ---

STEPS = [
    {
        "tool": "inventory_policy",
        "arguments": {"service_level": 0.95},
        "result": {
            "reorder_items": [
                {"sku": "SKU-003", "recommended_qty": 161},
                {"sku": "SKU-008", "recommended_qty": 90},
            ],
            "count": 2,
        },
    },
    {
        "tool": "get_demand_stats",
        "arguments": {"sku": "SKU-020", "days": 90},
        "result": {"sku": "SKU-020", "mean_daily_demand": 4.21},
    },
]


def _step_tables(at):
    """Tables under answers only; the "To order today" table (T8.5) is always on the page."""
    return [d for d in at.dataframe if "Recommended qty" not in d.value.columns]


def _with_steps(answer, steps):
    result = _result(answer=answer)
    result["steps"] = steps
    return result


def test_each_answer_has_an_agent_steps_expander_with_tool_args_and_result(calls):
    calls["replies"] = [_with_steps("Order SKU-003.", STEPS)]
    at = _app()
    at.chat_input[0].set_value("What to order?").run()
    assert not at.exception
    expanders = [e for e in at.expander if e.label.startswith("Agent steps")]
    assert len(expanders) == 1
    assert "2" in expanders[0].label
    codes = [c.value for c in expanders[0].code]
    assert len(codes) == 4  # arguments + result for each of the 2 steps
    assert '"service_level": 0.95' in codes[0]
    assert "SKU-003" in codes[1]
    assert '"days": 90' in codes[2]
    shown = " ".join(m.value for m in expanders[0].markdown)
    assert "inventory_policy" in shown and "get_demand_stats" in shown


def test_list_result_is_also_shown_as_a_table(calls):
    calls["replies"] = [_with_steps("Order SKU-003.", STEPS)]
    at = _app()
    at.chat_input[0].set_value("What to order?").run()
    assert len(_step_tables(at)) == 1
    frame = _step_tables(at)[0].value
    assert list(frame["sku"]) == ["SKU-003", "SKU-008"]


def test_answer_without_steps_has_no_expander_or_table(calls):
    calls["replies"] = [_result(answer="Hello.")]
    at = _app()
    at.chat_input[0].set_value("hi").run()
    assert not [e for e in at.expander if e.label.startswith("Agent steps")]
    assert len(_step_tables(at)) == 0


def test_steps_stay_with_their_answer_and_are_not_sent_to_the_model(calls):
    calls["replies"] = [_with_steps("first", STEPS), _result(answer="second")]
    at = _app()
    at.chat_input[0].set_value("q1").run()
    at.chat_input[0].set_value("q2").run()
    assert calls["args"][1]["messages"][1] == {"role": "assistant", "content": "first"}
    assert len([e for e in at.expander if e.label.startswith("Agent steps")]) == 1
    assert len(_step_tables(at)) == 1


def _main_order(at):
    """Element types of the main area in the order they are drawn, containers opened."""
    found = []

    def walk(node):
        for child in node.children.values():
            found.append((child.type, getattr(child, "value", None)))
            if hasattr(child, "children"):
                walk(child)

    walk(at.main)
    return found


def test_question_box_is_part_of_the_page_not_pinned_to_the_bottom(calls):
    """A pinned chat_input makes Streamlit open the page scrolled to the bottom."""
    at = _app()
    assert len(at.main.chat_input) == 1


def test_answer_is_drawn_right_above_the_question_box(calls):
    calls["replies"] = [_result(answer="Order SKU-003.")]
    at = _app()
    at.chat_input[0].set_value("What to order?").run()
    order = _main_order(at)
    answer = order.index(("markdown", "Order SKU-003."))
    box = [kind for kind, _ in order].index("chat_input")
    table = next(i for i, (_, v) in enumerate(order) if "To order today" in str(v))
    assert answer < box < table


def _scrolls(at):
    return [i for i, (kind, _) in enumerate(_main_order(at)) if kind == "html"]


def test_page_scrolls_to_the_new_turn_once(calls):
    at = _app()
    assert not _scrolls(at)  # the page opens at the top
    at.chat_input[0].set_value("first question").run()
    at.chat_input[0].set_value("second question").run()
    order = _main_order(at)
    assert len(_scrolls(at)) == 1
    assert order.index(("markdown", "ok")) < _scrolls(at)[0]  # below the first answer
    assert _scrolls(at)[0] < order.index(("markdown", "second question"))
    at.run()  # another rerun, such as a checked row, must not move the page
    assert not _scrolls(at)


def test_page_scrolls_to_the_error_of_a_failed_turn(calls):
    calls["replies"] = [_result(error="rate_limit")]
    at = _app()
    at.chat_input[0].set_value("q").run()
    assert len(_scrolls(at)) == 1


def test_while_thinking_the_history_and_the_new_question_are_above_the_spinner(calls, monkeypatch):
    """The spinner is drawn where _ask is called, so everything before it must be drawn first."""
    at = _app()
    at.chat_input[0].set_value("first question").run()
    monkeypatch.setattr(agent, "run_agent", lambda *args, **kwargs: st.stop())  # freeze mid-turn
    at.chat_input[0].set_value("second question").run()
    order = _main_order(at)
    answer = order.index(("markdown", "ok"))
    question = order.index(("markdown", "second question"))
    box = [kind for kind, _ in order].index("chat_input")
    assert answer < question < box
    assert answer < _scrolls(at)[0] < question  # and the page scrolls to it


def test_card_keeps_its_place_on_the_next_rerun(calls):
    """If the blocks before the card shift, Streamlit shows a faded old copy of the card."""
    pending = {"tool_call_id": "c1", "tool": "draft_purchase_request", "arguments": {"sku": "S"}}
    result = _result(pending=pending)
    result["state"] = {"pending": pending}
    calls["replies"] = [result]
    at = _app()
    at.chat_input[0].set_value("Create a draft").run()

    def top_level_blocks():
        blocks = [getattr(c, "children", {}).values() for c in at.main.children.values()]
        kinds = [[child.type for child in block] for block in blocks]
        return next(k for k in kinds if "chat_message" in k)

    first = top_level_blocks()
    at.run()
    assert top_level_blocks() == first
