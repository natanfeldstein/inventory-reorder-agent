"""T8.5 helper tests: the "To order today" table and the drafts it creates (spec §7 U9, U12)."""

import pandas as pd
import pytest

from data.generate import PR_COLUMNS
from src.ui import ORDER_COLUMNS, create_drafts, order_table

POLICY = {
    "service_level": 0.95,
    "reorder_items": [
        {
            "sku": "SKU-A",
            "name": "Item A",
            "on_hand": 20,
            "on_order": 0,
            "reorder_point": 59.57,
            "recommended_qty": 161,
            "low_confidence": False,
            "reason": "Position 20 <= ROP 59.57; order EOQ 161.",
        },
        {
            "sku": "SKU-C",
            "name": "Item C",
            "on_hand": 5,
            "on_order": 0,
            "reorder_point": 30.0,
            "recommended_qty": 40,
            "low_confidence": True,
            "reason": "Position 5 <= ROP 30.0; order EOQ 40. Low history (10 days).",
        },
    ],
    "count": 2,
    "truncated": False,
}


@pytest.fixture
def data_dir(small_data):
    pd.DataFrame(columns=PR_COLUMNS).to_csv(small_data / "purchase_requests.csv", index=False)
    return small_data


def _rows(data_dir):
    return pd.read_csv(data_dir / "purchase_requests.csv", dtype={"reason": str})


def test_table_has_the_spec_columns_and_the_tool_numbers():
    table = order_table(POLICY)
    assert list(table.columns) == ORDER_COLUMNS
    assert list(table["SKU"]) == ["SKU-A", "SKU-C"]
    assert list(table["On hand"]) == [20, 5]
    assert list(table["ROP"]) == [59.57, 30.0]
    assert list(table["Recommended qty"]) == [161, 40]
    assert table.loc[0, "Reason"] == POLICY["reorder_items"][0]["reason"]


def test_rows_start_unchecked_and_low_history_is_marked():
    table = order_table(POLICY)
    assert list(table["Create"]) == [False, False]  # the click is the approval (U12)
    assert list(table["⚠"]) == ["", "⚠"]


def test_empty_policy_gives_an_empty_table_with_the_columns():
    table = order_table({"reorder_items": [], "count": 0})
    assert table.empty and list(table.columns) == ORDER_COLUMNS


def test_create_drafts_writes_one_row_per_checked_item_only(data_dir):
    table = order_table(POLICY)
    table.loc[1, "Create"] = True
    results = create_drafts(table, 0.99, data_dir=data_dir)
    assert len(results) == 1 and results[0]["request_id"] == "PR-0001"
    rows = _rows(data_dir)
    assert list(rows["sku"]) == ["SKU-C"]
    assert int(rows.loc[0, "qty"]) == 40
    assert rows.loc[0, "reason"] == POLICY["reorder_items"][1]["reason"]
    assert float(rows.loc[0, "service_level"]) == 0.99  # the sidebar level is recorded


def test_create_drafts_with_nothing_checked_writes_nothing(data_dir):
    before = (data_dir / "purchase_requests.csv").read_bytes()
    assert create_drafts(order_table(POLICY), 0.95, data_dir=data_dir) == []
    assert (data_dir / "purchase_requests.csv").read_bytes() == before


def test_a_failed_row_returns_its_error_and_the_others_still_run(data_dir):
    table = order_table(POLICY)
    table["Create"] = True
    table.loc[0, "SKU"] = "SKU-ZZZ"  # not in items.csv
    results = create_drafts(table, 0.95, data_dir=data_dir)
    assert "error" in results[0] and results[0]["sku"] == "SKU-ZZZ"
    assert results[1]["request_id"] == "PR-0001"
    assert list(_rows(data_dir)["sku"]) == ["SKU-C"]
