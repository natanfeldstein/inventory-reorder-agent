"""T8.3 UI tests: the Approve / Cancel card before any write (spec §7 U5, architecture §5).

The real agent loop runs with a stub LLM and a temporary data folder, so these tests check
the whole path from the click to purchase_requests.csv. No provider is called.
"""

import json
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from data.generate import PR_COLUMNS
from src import agent
from tests.conftest import StubLLM, reply_text, reply_tools, server_error

APP = str(Path(__file__).resolve().parents[1] / "app.py")
DRAFT = {"sku": "SKU-A", "qty": 5, "reason": "Position 200 <= ROP 210"}
DRAFT_B = {"sku": "SKU-C", "qty": 7, "reason": "Position 40 <= ROP 55"}


@pytest.fixture
def data_dir(small_data):
    pd.DataFrame(columns=PR_COLUMNS).to_csv(small_data / "purchase_requests.csv", index=False)
    return small_data


@pytest.fixture
def wired(monkeypatch, data_dir):
    """app.py calls the real run_agent / resume_after_decision with a stub LLM and data_dir."""
    real_run, real_resume = agent.run_agent, agent.resume_after_decision
    box = {"stub": StubLLM([]), "decisions": []}

    def run(messages, model_key, service_level, llm_client=None, **kwargs):
        return real_run(
            messages, model_key, service_level, llm_client=box["stub"], data_dir=data_dir
        )

    def resume(state, approved, llm_client=None):
        box["decisions"].append(approved)
        return real_resume(state, approved, llm_client=box["stub"])

    monkeypatch.setattr(agent, "run_agent", run)
    monkeypatch.setattr(agent, "resume_after_decision", resume)
    return box


def _app():
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


def _ask(at, text="Create a draft for SKU-A"):
    at.chat_input[0].set_value(text).run()
    assert not at.exception
    return at


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def _labels(at):
    return [b.label for b in at.button]


def _file_bytes(data_dir):
    return (data_dir / "purchase_requests.csv").read_bytes()


def _rows(data_dir):
    return pd.read_csv(data_dir / "purchase_requests.csv", dtype={"reason": str})


def _texts(at):
    return [m.markdown[0].value for m in at.chat_message if m.markdown]


def test_write_request_shows_a_card_with_the_action_and_two_buttons(wired, data_dir):
    wired["stub"].script = [reply_tools(("c1", "draft_purchase_request", DRAFT))]
    before = _file_bytes(data_dir)
    at = _ask(_app())
    assert "Approve" in _labels(at) and "Cancel" in _labels(at)
    card = " ".join(m.value for m in at.markdown)
    assert "SKU-A" in card and "5" in card and "Position 200 <= ROP 210" in card
    assert _file_bytes(data_dir) == before  # nothing written while waiting
    assert at.chat_input[0].disabled  # no new question until the user decides


def test_cancel_writes_nothing_and_tells_the_model(wired, data_dir):
    wired["stub"].script = [
        reply_tools(("c1", "draft_purchase_request", DRAFT)),
        reply_text("The draft was not created."),
    ]
    before = _file_bytes(data_dir)
    at = _ask(_app())
    _button(at, "Cancel").click().run()
    assert not at.exception
    assert wired["decisions"] == [False]
    assert _file_bytes(data_dir) == before
    tool_messages = [m for m in wired["stub"].requests[-1]["messages"] if m["role"] == "tool"]
    assert json.loads(tool_messages[-1]["content"]) == {"status": "cancelled_by_user"}
    assert _texts(at)[-1] == "The draft was not created."
    assert "Approve" not in _labels(at)


def test_approve_writes_exactly_one_draft(wired, data_dir):
    wired["stub"].script = [
        reply_tools(("c1", "draft_purchase_request", DRAFT)),
        reply_text("Draft PR-0001 created."),
    ]
    at = _ask(_app())
    _button(at, "Approve").click().run()
    assert not at.exception
    assert wired["decisions"] == [True]
    rows = _rows(data_dir)
    assert len(rows) == 1
    assert rows.loc[0, "sku"] == "SKU-A" and int(rows.loc[0, "qty"]) == 5
    assert _texts(at)[-1] == "Draft PR-0001 created."
    steps = [e for e in at.expander if e.label.startswith("Agent steps")]
    assert steps and "draft_purchase_request" in " ".join(m.value for m in steps[-1].markdown)


def test_each_draft_gets_its_own_card(wired, data_dir):
    wired["stub"].script = [
        reply_tools(
            ("c1", "draft_purchase_request", DRAFT), ("c2", "draft_purchase_request", DRAFT_B)
        ),
        reply_text("One draft created, one cancelled."),
    ]
    at = _ask(_app())
    _button(at, "Approve").click().run()
    card = " ".join(m.value for m in at.markdown)
    assert "SKU-C" in card and "Approve" in _labels(at)
    _button(at, "Cancel").click().run()
    assert wired["decisions"] == [True, False]
    assert list(_rows(data_dir)["sku"]) == ["SKU-A"]
    assert _texts(at)[-1] == "One draft created, one cancelled."


def test_error_after_the_decision_is_friendly_and_clears_the_card(wired, data_dir):
    wired["stub"].script = [
        reply_tools(("c1", "draft_purchase_request", DRAFT)),
        server_error(),
    ]
    at = _ask(_app())
    _button(at, "Cancel").click().run()
    assert not at.exception
    assert agent.ERROR_MESSAGES["provider_error"] in [e.value for e in at.error]
    assert "Approve" not in _labels(at)
    assert not at.chat_input[0].disabled


def test_history_after_a_decision_has_the_question_and_the_answer(wired, data_dir):
    wired["stub"].script = [
        reply_tools(("c1", "draft_purchase_request", DRAFT)),
        reply_text("Cancelled, nothing created."),
        reply_text("Hello again."),
    ]
    at = _ask(_app(), "Create a draft for SKU-A")
    _button(at, "Cancel").click().run()
    _ask(at, "next question")
    sent = [m for m in wired["stub"].requests[-1]["messages"] if m["role"] in ("user", "assistant")]
    assert sent == [
        {"role": "user", "content": "Create a draft for SKU-A"},
        {"role": "assistant", "content": "Cancelled, nothing created."},
        {"role": "user", "content": "next question"},
    ]
