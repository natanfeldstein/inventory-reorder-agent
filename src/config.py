"""Model list and API key lookup (architecture §6; requirements C5, C7).

Provider, model name and key variable come from config/models.json, so switching
model is a config change, not a code change. Keys are never stored in the repo:
they come from the environment (.env locally) or Streamlit Secrets in the cloud.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "models.json"
ENV_PATH = ROOT / ".env"

REQUIRED = ("key", "label", "base_url", "model", "api_key_env")
_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
_SECRET_FIELDS = re.compile(r"(?i)(api_key$|secret|token|password|key_value)")


@dataclass(frozen=True)
class ModelConfig:
    key: str
    label: str
    base_url: str
    model: str
    api_key_env: str
    provider: str = ""
    free_tier_limits: str = ""
    limits_checked: str = ""


_ALLOWED = {f.name for f in fields(ModelConfig)}


def _parse_entry(entry: object, index: int) -> ModelConfig:
    where = f"models.json entry {index}"
    if not isinstance(entry, dict):
        raise ValueError(f"{where} must be an object")
    secret = sorted(k for k in entry if k != "api_key_env" and _SECRET_FIELDS.search(k))
    if secret:
        raise ValueError(f"{where}: field {secret} looks like a secret; keys go in .env only")
    unknown = sorted(set(entry) - _ALLOWED)
    if unknown:
        raise ValueError(f"{where}: unknown field(s) {unknown}")
    for name in REQUIRED:
        value = entry.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{where}: '{name}' must be non-empty text")
    for name in set(entry) - set(REQUIRED):
        if not isinstance(entry[name], str):
            raise ValueError(f"{where}: '{name}' must be text")
    if not entry["base_url"].startswith("https://"):
        raise ValueError(f"{where}: base_url must start with https://")
    if not _ENV_NAME.match(entry["api_key_env"]):
        raise ValueError(f"{where}: api_key_env must be an env var name like GROQ_API_KEY")
    return ModelConfig(**{k: v.strip() for k, v in entry.items()})


def load_models(path: str | Path | None = None) -> list[ModelConfig]:
    """Read and validate the model list. Raises ValueError with a clear message."""
    file = Path(path) if path is not None else CONFIG_PATH
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"models.json not found at {file}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"models.json is not valid JSON: {exc.msg} (line {exc.lineno})") from exc
    entries = raw.get("models") if isinstance(raw, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError("models.json must contain a non-empty 'models' list")
    models = [_parse_entry(entry, i) for i, entry in enumerate(entries)]
    keys = [m.key for m in models]
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    if duplicates:
        raise ValueError(f"models.json has duplicate key(s) {duplicates}")
    return models


def get_model(key: str, models: list[ModelConfig] | None = None) -> ModelConfig:
    models = models if models is not None else load_models()
    for m in models:
        if m.key == key:
            return m
    raise ValueError(f"Unknown model '{key}'. Available: {', '.join(m.key for m in models)}")


def _streamlit_secrets() -> Mapping | None:
    try:
        import streamlit as st

        return st.secrets
    except Exception:  # noqa: BLE001 – no streamlit or no secrets: treat as empty
        return None


def get_api_key(model: ModelConfig, *, secrets: Mapping | None = None) -> str | None:
    """Key from the environment first, then Streamlit Secrets. None if not set. Never raises."""
    value = os.environ.get(model.api_key_env, "").strip()
    if value:
        return value
    store = secrets if secrets is not None else _streamlit_secrets()
    if store is None:
        return None
    try:
        value = store.get(model.api_key_env)
    except Exception:  # noqa: BLE001 – a missing secrets.toml raises in Streamlit
        return None
    return value.strip() if isinstance(value, str) and value.strip() else None


def missing_key_message(model: ModelConfig) -> str:
    return (
        f"API key for {model.label} is not configured. "
        f"Set {model.api_key_env} in .env (local) or in Streamlit Secrets (cloud)."
    )


def load_dotenv(path: str | Path | None = None) -> list[str]:
    """Load KEY=VALUE lines into os.environ without overriding existing values.

    Returns the names that were set (never the values). A missing file is not an error.
    """
    file = Path(path) if path is not None else ENV_PATH
    if not file.exists():
        return []
    loaded = []
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name, value = name.strip(), value.strip().strip('"').strip("'")
        if not _ENV_NAME.match(name) or name in os.environ:
            continue
        os.environ[name] = value
        loaded.append(name)
    return loaded
