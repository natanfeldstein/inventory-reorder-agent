"""Oracle tests for get_stock (spec §2). Expected values are computed by hand."""

import hashlib

import pytest

from src.tools.stock import get_stock
from tests.conftest import write_items_and_stock


# --- regular -------------------------------------------------------------------
def test_single_item_holding_cost(small_data):
    result = get_stock("SKU-A", data_dir=small_data)
    assert result == {
        "sku": "SKU-A",
        "name": "Item A",
        "on_hand": 200,
        "on_order": 0,
        "unit_cost": 4.0,
        "holding_rate": 0.25,
        "annual_holding_cost": 200.0,  # 200 * 4 * 0.25
    }


# --- boundary ------------------------------------------------------------------
def test_zero_on_hand_costs_nothing(small_data):
    result = get_stock("SKU-B", data_dir=small_data)
    assert result["annual_holding_cost"] == 0.0
    assert result["on_order"] == 30


def test_list_is_capped_at_50_rows_but_total_uses_all(tmp_path):
    rows = [(f"SKU-{i:03d}", f"Item {i}", 1.0, 0.5, 10, 0) for i in range(1, 56)]
    path = write_items_and_stock(tmp_path / "big", rows)
    result = get_stock(data_dir=path)
    assert result["count"] == 55
    assert len(result["items"]) == 50
    assert result["truncated"] is True
    assert result["total_annual_holding_cost"] == 275.0  # 55 * 10 * 1.0 * 0.5


# --- empty / missing -----------------------------------------------------------
def test_no_sku_returns_all_items_sorted_with_total(small_data):
    result = get_stock(data_dir=small_data)
    assert [i["sku"] for i in result["items"]] == ["SKU-A", "SKU-B", "SKU-C"]
    assert result["count"] == 3
    assert result["truncated"] is False
    # 200.0 + 0.0 + 40 * 2.5 * 0.30 = 230.0
    assert result["total_annual_holding_cost"] == 230.0


# --- invalid -------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["SKU-999", "", "   "])
def test_unknown_or_empty_sku_returns_error(small_data, bad):
    result = get_stock(bad, data_dir=small_data)
    assert set(result) == {"error"}
    assert "get_stock()" in result["error"]


@pytest.mark.parametrize("bad", [17, 3.5, ["SKU-A"], True])
def test_non_string_sku_returns_error_without_raising(small_data, bad):
    result = get_stock(bad, data_dir=small_data)
    assert set(result) == {"error"}


# --- business rules --------------------------------------------------------------
@pytest.mark.parametrize("raw", [" sku-a ", "sku-a", "SKU-A\n"])
def test_sku_is_normalized(small_data, raw):
    assert get_stock(raw, data_dir=small_data) == get_stock("SKU-A", data_dir=small_data)


def test_read_only(small_data):
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in small_data.iterdir()}
    get_stock(data_dir=small_data)
    get_stock("SKU-A", data_dir=small_data)
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in small_data.iterdir()}
    assert before == after


def test_result_is_json_serializable(small_data):
    import json

    json.dumps(get_stock(data_dir=small_data))
    json.dumps(get_stock("SKU-A", data_dir=small_data))


def test_missing_data_files_return_error(tmp_path):
    result = get_stock(data_dir=tmp_path / "nothing-here")
    assert set(result) == {"error"}


# --- skus list (spec §2, added 2026-12-08 for Q3: sum over chosen items in the tool) ---
def test_skus_list_returns_only_those_items_and_their_total(small_data):
    result = get_stock(skus=["SKU-C", "SKU-B"], data_dir=small_data)
    assert [i["sku"] for i in result["items"]] == ["SKU-B", "SKU-C"]
    assert result["count"] == 2
    assert result["truncated"] is False
    assert result["total_annual_holding_cost"] == 30.0  # 0.0 + 40 * 2.5 * 0.30


def test_skus_list_single_item(small_data):
    result = get_stock(skus=["SKU-A"], data_dir=small_data)
    assert result["count"] == 1
    assert result["total_annual_holding_cost"] == 200.0


def test_skus_list_is_normalized_and_deduplicated(small_data):
    result = get_stock(skus=[" sku-c ", "SKU-C", "sku-a"], data_dir=small_data)
    assert [i["sku"] for i in result["items"]] == ["SKU-A", "SKU-C"]
    assert result["total_annual_holding_cost"] == 230.0  # 200.0 + 30.0


def test_skus_list_total_uses_all_even_when_capped(tmp_path):
    rows = [(f"SKU-{i:03d}", f"Item {i}", 1.0, 0.5, 10, 0) for i in range(1, 56)]
    path = write_items_and_stock(tmp_path / "big", rows)
    result = get_stock(skus=[r[0] for r in rows], data_dir=path)
    assert result["count"] == 55
    assert len(result["items"]) == 50
    assert result["truncated"] is True
    assert result["total_annual_holding_cost"] == 275.0


def test_empty_skus_list_returns_error(small_data):
    result = get_stock(skus=[], data_dir=small_data)
    assert set(result) == {"error"}


def test_unknown_sku_in_list_returns_error_naming_it(small_data):
    result = get_stock(skus=["SKU-A", "SKU-999"], data_dir=small_data)
    assert set(result) == {"error"}
    assert "SKU-999" in result["error"]


@pytest.mark.parametrize("bad", ["SKU-A", 17, [17], ["SKU-A", None], {"SKU-A": 1}])
def test_skus_must_be_a_list_of_text(small_data, bad):
    result = get_stock(skus=bad, data_dir=small_data)
    assert set(result) == {"error"}


def test_sku_and_skus_together_is_an_error(small_data):
    result = get_stock("SKU-A", skus=["SKU-B"], data_dir=small_data)
    assert set(result) == {"error"}


def test_skus_list_is_read_only_and_json_serializable(small_data):
    import json

    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in small_data.iterdir()}
    json.dumps(get_stock(skus=["SKU-A", "SKU-B"], data_dir=small_data))
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in small_data.iterdir()}
    assert before == after
