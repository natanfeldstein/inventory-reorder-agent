"""Tests for src/config.py: model list and API key lookup (architecture §6, C5, C7)."""

import json
import re
from pathlib import Path

import pytest

from src import config
from src.config import (
    ModelConfig,
    get_api_key,
    get_model,
    load_dotenv,
    load_models,
    missing_key_message,
)

ROOT = Path(__file__).resolve().parents[1]

GOOD = {
    "key": "m1",
    "label": "Model One",
    "base_url": "https://example.com/v1",
    "model": "vendor/model-1",
    "api_key_env": "M1_API_KEY",
}


def write_models(tmp_path, models):
    path = tmp_path / "models.json"
    path.write_text(json.dumps({"models": models}), encoding="utf-8")
    return path


# --- load_models: regular ------------------------------------------------------
def test_loads_one_model(tmp_path):
    models = load_models(write_models(tmp_path, [GOOD]))
    assert models == [ModelConfig(**GOOD)]


def test_optional_fields_are_kept(tmp_path):
    entry = {
        **GOOD,
        "provider": "Example",
        "free_tier_limits": "10 RPM",
        "limits_checked": "2026-12-07",
    }
    model = load_models(write_models(tmp_path, [entry]))[0]
    assert (model.provider, model.free_tier_limits, model.limits_checked) == (
        "Example",
        "10 RPM",
        "2026-12-07",
    )


def test_get_model_by_key(tmp_path):
    second = {**GOOD, "key": "m2", "api_key_env": "M2_API_KEY"}
    models = load_models(write_models(tmp_path, [GOOD, second]))
    assert get_model("m2", models).api_key_env == "M2_API_KEY"


# --- load_models: invalid -----------------------------------------------------
@pytest.mark.parametrize("field", ["key", "label", "base_url", "model", "api_key_env"])
def test_missing_required_field(tmp_path, field):
    entry = {k: v for k, v in GOOD.items() if k != field}
    with pytest.raises(ValueError, match=field):
        load_models(write_models(tmp_path, [entry]))


@pytest.mark.parametrize("value", ["", "   ", 5, None])
def test_empty_or_non_text_field(tmp_path, value):
    with pytest.raises(ValueError):
        load_models(write_models(tmp_path, [{**GOOD, "model": value}]))


def test_duplicate_keys(tmp_path):
    with pytest.raises(ValueError, match="duplicate"):
        load_models(write_models(tmp_path, [GOOD, GOOD]))


def test_empty_model_list(tmp_path):
    with pytest.raises(ValueError):
        load_models(write_models(tmp_path, []))


def test_base_url_must_be_https(tmp_path):
    with pytest.raises(ValueError, match="https"):
        load_models(write_models(tmp_path, [{**GOOD, "base_url": "http://example.com/v1"}]))


@pytest.mark.parametrize("name", ["m1_api_key", "1KEY", "MY-KEY", "MY KEY"])
def test_api_key_env_must_be_an_env_var_name(tmp_path, name):
    with pytest.raises(ValueError, match="api_key_env"):
        load_models(write_models(tmp_path, [{**GOOD, "api_key_env": name}]))


@pytest.mark.parametrize("field", ["api_key", "key_value", "token"])
def test_a_key_value_field_is_rejected(tmp_path, field):
    with pytest.raises(ValueError, match="secret"):
        load_models(write_models(tmp_path, [{**GOOD, field: "abc"}]))


def test_unknown_field_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown"):
        load_models(write_models(tmp_path, [{**GOOD, "temprature": 0}]))


def test_broken_json(tmp_path):
    path = tmp_path / "models.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="models.json"):
        load_models(path)


def test_missing_file(tmp_path):
    with pytest.raises(ValueError, match="models.json"):
        load_models(tmp_path / "nope.json")


def test_unknown_model_key(tmp_path):
    models = load_models(write_models(tmp_path, [GOOD]))
    with pytest.raises(ValueError, match="m1"):  # lists the available keys
        get_model("other", models)


# --- the real config/models.json (stage 6 decision) -----------------------------
def test_project_models_file():
    models = load_models()
    assert [m.key for m in models] == ["gemini-flash-lite", "groq-gpt-oss-120b"]
    assert len(models) >= 2  # C6: at least two models to compare
    for m in models:
        assert m.limits_checked  # C2: rate limits carry the date they were checked


def test_every_key_name_is_listed_in_env_example():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    names = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", example, flags=re.MULTILINE))
    assert {m.api_key_env for m in load_models()} <= names


def test_no_secret_values_in_committed_config():
    text = (ROOT / "config" / "models.json").read_text(encoding="utf-8")
    text += (ROOT / ".env.example").read_text(encoding="utf-8")
    assert not re.search(r"(sk-|gsk_|AIza|nvapi-)[A-Za-z0-9_\-]{8,}", text)
    assert re.findall(r"^[A-Z][A-Z0-9_]*=(.+)$", text, flags=re.MULTILINE) == []


# --- API keys -----------------------------------------------------------------
@pytest.fixture
def model():
    return ModelConfig(**GOOD)


def test_key_from_environment(monkeypatch, model):
    monkeypatch.setenv("M1_API_KEY", "from-env")
    assert get_api_key(model, secrets={"M1_API_KEY": "from-secrets"}) == "from-env"


def test_key_from_secrets_when_env_is_missing(monkeypatch, model):
    monkeypatch.delenv("M1_API_KEY", raising=False)
    assert get_api_key(model, secrets={"M1_API_KEY": "from-secrets"}) == "from-secrets"


def test_empty_env_value_falls_back_to_secrets(monkeypatch, model):
    monkeypatch.setenv("M1_API_KEY", "  ")
    assert get_api_key(model, secrets={"M1_API_KEY": "from-secrets"}) == "from-secrets"


def test_no_key_anywhere_returns_none(monkeypatch, model):
    monkeypatch.delenv("M1_API_KEY", raising=False)
    assert get_api_key(model, secrets={}) is None


def test_secrets_that_raise_are_treated_as_missing(monkeypatch, model):
    class Broken:
        def get(self, name):
            raise FileNotFoundError("no secrets.toml")

    monkeypatch.delenv("M1_API_KEY", raising=False)
    assert get_api_key(model, secrets=Broken()) is None


def test_missing_key_message_names_label_and_variable_but_no_value(model):
    message = missing_key_message(model)
    assert "Model One" in message
    assert "M1_API_KEY" in message


# --- .env loading -------------------------------------------------------------
def test_load_dotenv_sets_missing_variables(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# comment\n\nM1_API_KEY="abc"\nOTHER=x=y\nBAD LINE\n', encoding="utf-8")
    monkeypatch.delenv("M1_API_KEY", raising=False)
    monkeypatch.delenv("OTHER", raising=False)
    loaded = load_dotenv(env)
    assert sorted(loaded) == ["M1_API_KEY", "OTHER"]  # names only, never values
    assert config.os.environ["M1_API_KEY"] == "abc"
    assert config.os.environ["OTHER"] == "x=y"


def test_load_dotenv_does_not_override_existing(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("M1_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("M1_API_KEY", "already-set")
    assert load_dotenv(env) == []
    assert config.os.environ["M1_API_KEY"] == "already-set"


def test_load_dotenv_missing_file(tmp_path):
    assert load_dotenv(tmp_path / ".env") == []
