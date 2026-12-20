"""T8.6 UI tests: item select and two charts (spec §7 U10, U11)."""

from pathlib import Path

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


def _item_box(at):
    return next(s for s in at.selectbox if s.label == "Item")


def _charts(at):
    return at.get("vega_lite_chart")


def _captions(at):
    return " ".join(c.value for c in at.caption)


def test_item_select_lists_every_sku(temp_data):
    at = _app()
    skus = list(data.load_items()["sku"])
    assert [o.split(" ")[0] for o in _item_box(at).options] == skus  # shown as "SKU · name"
    assert _item_box(at).value == skus[0]


def test_two_charts_for_the_chosen_item(temp_data):
    at = _app()
    _item_box(at).set_value("SKU-038").run()
    assert not at.exception
    assert len(_charts(at)) == 2


def test_rop_and_safety_stock_follow_the_sidebar_level(temp_data):
    at = _app()
    _item_box(at).set_value("SKU-038").run()
    next(r for r in at.sidebar.radio if r.label == "Service level").set_value("99%").run()
    item = call_tool("inventory_policy", {"sku": "SKU-038", "service_level": 0.99})
    text = _captions(at)
    assert f"ROP {item['reorder_point']}" in text
    assert f"safety stock {item['safety_stock']}" in text
    assert "99%" in text


def test_short_history_item_shows_a_warning(temp_data):
    at = _app()
    _item_box(at).set_value("SKU-038").run()
    assert any("10 days" in w.value or "history" in w.value for w in at.warning)
