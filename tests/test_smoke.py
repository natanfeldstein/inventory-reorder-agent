"""Smoke test: the package layout imports. Replaced by real tests from stage 5."""

import json
from pathlib import Path


def test_src_package_imports():
    import src  # noqa: F401
    import src.tools  # noqa: F401


def test_models_config_is_valid_json_without_keys():
    path = Path(__file__).resolve().parents[1] / "config" / "models.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    assert "models" in config
    text = path.read_text(encoding="utf-8").lower()
    assert "sk-" not in text and 'api_key"' not in text
