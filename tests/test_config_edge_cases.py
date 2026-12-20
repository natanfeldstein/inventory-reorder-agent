"""Extra tests for src/config.py: edge cases the main config tests did not cover.

Covers a models.json entry that is not an object, optional fields that are not
text, a file whose top level is not an object, trimming of spaces, and the
Streamlit Secrets fallback when Streamlit is missing or a secret is not text.
"""

import json
import sys

import pytest

from src import config
from src.config import ModelConfig, get_api_key, load_models

GOOD = {
    "key": "m1",
    "label": "Model One",
    "base_url": "https://example.com/v1",
    "model": "vendor/model-1",
    "api_key_env": "M1_API_KEY",
}


def write_json(tmp_path, data):
    path = tmp_path / "models.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


# --- load_models ----------------------------------------------------------------
@pytest.mark.parametrize("entry", ["m1", 5, None, ["m1"]])
def test_entry_that_is_not_an_object(tmp_path, entry):
    with pytest.raises(ValueError, match="must be an object"):
        load_models(write_json(tmp_path, {"models": [entry]}))


@pytest.mark.parametrize("field", ["provider", "free_tier_limits", "limits_checked"])
def test_optional_field_must_be_text(tmp_path, field):
    with pytest.raises(ValueError, match=f"'{field}' must be text"):
        load_models(write_json(tmp_path, {"models": [{**GOOD, field: 30}]}))


@pytest.mark.parametrize("data", [[GOOD], {"models": GOOD}, {"other": [GOOD]}])
def test_file_without_a_models_list(tmp_path, data):
    with pytest.raises(ValueError, match="'models' list"):
        load_models(write_json(tmp_path, data))


def test_spaces_around_values_are_removed(tmp_path):
    entry = {**GOOD, "label": "  Model One  ", "provider": " Example "}
    model = load_models(write_json(tmp_path, {"models": [entry]}))[0]
    assert (model.label, model.provider) == ("Model One", "Example")


# --- get_api_key ------------------------------------------------------------------
@pytest.fixture
def model():
    return ModelConfig(**GOOD)


@pytest.mark.parametrize("value", [123, None, "", "   "])
def test_secret_that_is_not_usable_text_returns_none(monkeypatch, model, value):
    monkeypatch.delenv("M1_API_KEY", raising=False)
    assert get_api_key(model, secrets={"M1_API_KEY": value}) is None


def test_spaces_around_secret_are_removed(monkeypatch, model):
    monkeypatch.delenv("M1_API_KEY", raising=False)
    assert get_api_key(model, secrets={"M1_API_KEY": "  abc  "}) == "abc"


def test_no_streamlit_and_no_env_returns_none(monkeypatch, model):
    monkeypatch.delenv("M1_API_KEY", raising=False)
    monkeypatch.setitem(sys.modules, "streamlit", None)  # makes "import streamlit" fail
    assert config._streamlit_secrets() is None
    assert get_api_key(model) is None


def test_key_from_streamlit_secrets_when_env_is_missing(monkeypatch, model):
    fake_streamlit = type(sys)("streamlit")
    fake_streamlit.secrets = {"M1_API_KEY": "from-streamlit"}
    monkeypatch.delenv("M1_API_KEY", raising=False)
    monkeypatch.setitem(sys.modules, "streamlit", fake_streamlit)
    assert get_api_key(model) == "from-streamlit"
