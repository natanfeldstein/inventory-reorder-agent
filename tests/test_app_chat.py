"""T8.1 UI tests: chat, New chat, examples and friendly errors (spec §7 U1, U2, U7).

Streamlit's AppTest runs app.py in this process. run_agent is replaced by a fake, so no
provider is called.
"""

from pathlib import Path

import pytest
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
