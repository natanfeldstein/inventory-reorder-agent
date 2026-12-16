"""T8.4 UI tests: sidebar with the model and the service level (spec §7 U6, U11).

run_agent is replaced by a fake that records its arguments, so no provider is called.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src import agent
from src.config import ModelConfig, load_models
from src.prompts import SERVICE_LEVELS
from src.ui import DEFAULT_SERVICE_LEVEL, level_label, model_caption

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _result(answer="ok", pending=None):
    return {
        "answer": answer,
        "steps": [],
        "pending_action": pending,
        "error": None,
        "error_detail": None,
        "llm_requests": 1,
        "state": {"pending": pending},
    }


@pytest.fixture
def calls(monkeypatch):
    recorded = {"args": [], "replies": []}

    def fake_run_agent(messages, model_key, service_level, llm_client=None, **kwargs):
        recorded["args"].append({"model_key": model_key, "level": service_level})
        return recorded["replies"].pop(0) if recorded["replies"] else _result()

    monkeypatch.setattr(agent, "run_agent", fake_run_agent)
    return recorded


def _app():
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


def _model_box(at):
    return next(s for s in at.sidebar.selectbox if s.label == "Model")


def _level_radio(at):
    return next(r for r in at.sidebar.radio if r.label == "Service level")


# --- helpers in src/ui.py ---


def test_level_labels_are_percent():
    assert [level_label(level) for level in SERVICE_LEVELS] == ["90%", "95%", "99%"]
    assert DEFAULT_SERVICE_LEVEL == 0.95


def test_model_caption_shows_provider_and_limits_but_no_key():
    model = ModelConfig(
        key="m",
        label="M",
        base_url="https://x",
        model="m-1",
        api_key_env="M_API_KEY",
        provider="Prov",
        free_tier_limits="30 RPM",
        limits_checked="2026-12-07",
    )
    text = model_caption(model)
    assert "Prov" in text and "30 RPM" in text and "2026-12-07" in text
    assert "M_API_KEY" not in text


# --- the sidebar in app.py ---


def test_sidebar_lists_every_model_and_starts_with_the_first(calls):
    at = _app()
    box = _model_box(at)
    models = load_models()
    assert list(box.options) == [m.label for m in models]  # shown by label
    assert box.value == models[0].key  # chosen by key, so two equal labels cannot hide a model


def test_sidebar_levels_are_90_95_99_with_95_by_default(calls):
    at = _app()
    radio = _level_radio(at)
    assert list(radio.options) == ["90%", "95%", "99%"]
    assert radio.value == "95%"


def test_chosen_model_and_level_reach_the_agent(calls):
    at = _app()
    second = load_models()[1]
    _model_box(at).set_value(second.key).run()
    _level_radio(at).set_value("99%").run()
    at.chat_input[0].set_value("What should I order?").run()
    assert not at.exception
    assert calls["args"][-1] == {"model_key": second.key, "level": 0.99}


def test_default_question_uses_first_model_and_95(calls):
    at = _app()
    at.chat_input[0].set_value("q").run()
    assert calls["args"][-1] == {"model_key": load_models()[0].key, "level": 0.95}


def test_sidebar_is_locked_while_a_draft_waits_for_approval(calls):
    pending = {"tool_call_id": "c1", "tool": "draft_purchase_request", "arguments": {"sku": "S"}}
    calls["replies"] = [_result(answer=None, pending=pending)]
    at = _app()
    at.chat_input[0].set_value("Create a draft").run()
    assert not at.exception
    assert _model_box(at).disabled and _level_radio(at).disabled
