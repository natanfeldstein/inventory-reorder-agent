"""T8.5 UI tests: "To order today" table and "Create draft orders" (spec §7 U9, U11, U12).

The app reads and writes a temporary copy of the generated data, never the repo's data/.
"""

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src import data
from src.tools.registry import call_tool

APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def temp_data(tmp_path, monkeypatch):
    folder = data.ensure_data(tmp_path / "data")
    monkeypatch.setattr(data, "DATA_DIR", folder)
    return folder


def _app():
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


def _editor_key(at):
    """The app keeps the current editor key here; it changes after drafts are created."""
    return at.session_state["order_editor_key"]


def _check(at, *rows):
    at.session_state[_editor_key(at)] = {
        "edited_rows": {row: {"Create": True} for row in rows},
        "added_rows": [],
        "deleted_rows": [],
    }
    return at.run()


def _create_button(at):
    return next(b for b in at.button if b.label == "Create draft orders")


def _drafts(folder):
    path = folder / "purchase_requests.csv"
    return pd.read_csv(path, dtype={"reason": str}) if path.exists() else pd.DataFrame()


def _policy(level):
    return call_tool("inventory_policy", {"service_level": level}, data_dir=None)


def test_table_lists_the_items_inventory_policy_says_to_order(temp_data):
    at = _app()
    frames = [d.value for d in at.dataframe if "Recommended qty" in d.value.columns]
    assert len(frames) == 1
    expected = [r["sku"] for r in _policy(0.95)["reorder_items"]]
    assert list(frames[0]["SKU"]) == expected
    assert "⚠" in list(frames[0]["⚠"])  # SKU-038 has only 10 days of history


def test_table_follows_the_sidebar_service_level(temp_data):
    at = _app()
    next(r for r in at.sidebar.radio if r.label == "Service level").set_value("99%").run()
    frame = next(d.value for d in at.dataframe if "Recommended qty" in d.value.columns)
    assert list(frame["SKU"]) == [r["sku"] for r in _policy(0.99)["reorder_items"]]


def test_create_button_is_disabled_until_a_row_is_checked(temp_data):
    at = _app()
    assert _create_button(at).disabled
    _check(at, 0)
    assert not _create_button(at).disabled


def test_create_draft_orders_writes_only_the_checked_rows(temp_data):
    before = _drafts(temp_data)
    at = _app()
    _check(at, 0, 2)
    _create_button(at).click().run()
    assert not at.exception
    items = _policy(0.95)["reorder_items"]
    new = _drafts(temp_data).iloc[len(before) :]
    assert list(new["sku"]) == [items[0]["sku"], items[2]["sku"]]
    assert list(new["qty"].astype(int)) == [
        items[0]["recommended_qty"],
        items[2]["recommended_qty"],
    ]
    shown = " ".join(s.value for s in at.success)
    assert "PR-" in shown and items[0]["sku"] in shown


def test_after_creating_the_checks_are_cleared_so_a_rerun_does_not_create_again(temp_data):
    at = _app()
    _check(at, 0)
    _create_button(at).click().run()
    count = len(_drafts(temp_data))
    at.run()
    assert len(_drafts(temp_data)) == count
    assert _create_button(at).disabled
