"""Oracle tests for inventory_policy (spec §4, decisions D1, D2, D7, D8).

Hand-computed fixture: mean 10, sample std 3, L = 9, unit_cost 4, holding_rate 0.25,
S = 50. So H = 1, D = 3650, SS = 1.65 * 3 * 3 = 14.85, ROP = 90 + 14.85 = 104.85,
EOQ = sqrt(2 * 3650 * 50 / 1) = 604.15.
"""

import json

import pandas as pd
import pytest

from data.generate import generate
from src.tools.policy import inventory_policy
from tests.conftest import days_ending, write_demand, write_items_and_stock

END = "2026-11-30"


def _mean10_std3():
    """31 values: fifteen 13s, fifteen 7s and one 10 -> mean 10, sample std exactly 3."""
    return [13] * 15 + [7] * 15 + [10]


@pytest.fixture
def policy_data(tmp_path):
    path = write_items_and_stock(
        tmp_path / "data",
        [
            # sku, name, unit_cost, holding_rate, on_hand, on_order
            ("SKU-P", "Item P", 4.0, 0.25, 50, 0),  # position 50  -> reorder
            ("SKU-Q", "Item Q", 4.0, 0.25, 104, 0),  # position 104 -> reorder (boundary)
            ("SKU-R", "Item R", 4.0, 0.25, 105, 0),  # position 105 -> no reorder
            ("SKU-S", "Item S", 4.0, 0.25, 50, 100),  # open order counts -> no reorder
            ("SKU-Z", "Item Z", 4.0, 0.25, 0, 0),  # zero demand -> no reorder
            ("SKU-N", "Item N", 4.0, 0.25, 0, 0),  # 10 days history -> low confidence
        ],
    )
    dates = days_ending(END, 31)
    rows = []
    for sku in ["SKU-P", "SKU-Q", "SKU-R", "SKU-S"]:
        rows += [(d, sku, q) for d, q in zip(dates, _mean10_std3(), strict=True)]
    rows += [(d, "SKU-Z", 0) for d in dates]
    rows += [(d, "SKU-N", 10) for d in days_ending(END, 10)]
    return write_demand(path, rows)


# --- regular -------------------------------------------------------------------
def test_single_item_oracle_values(policy_data):
    result = inventory_policy("SKU-P", data_dir=policy_data)
    assert result == {
        "sku": "SKU-P",
        "name": "Item P",
        "service_level": 0.95,
        "z": 1.65,
        "mean_daily_demand": 10.0,
        "std_daily_demand": 3.0,
        "lead_time_days": 9,
        "safety_stock": 14.85,
        "reorder_point": 104.85,
        "annual_demand": 3650.0,
        "order_cost": 50.0,
        "holding_cost_per_unit": 1.0,
        "eoq": 604.15,
        "recommended_qty": 605,
        "on_hand": 50,
        "on_order": 0,
        "inventory_position": 50,
        "needs_reorder": True,
        "low_confidence": False,
        "reason": "Position 50 <= ROP 104.85; order EOQ 605.",
    }


def test_eoq_matches_lesson_8_example():
    from src.tools import formulas as f

    assert f.eoq(1200, 50, 2) == pytest.approx(244.949, abs=1e-3)


# --- boundary ------------------------------------------------------------------
def test_position_104_is_below_rop(policy_data):
    result = inventory_policy("SKU-Q", data_dir=policy_data)
    assert result["needs_reorder"] is True
    assert result["recommended_qty"] == 605


def test_position_105_is_above_rop(policy_data):
    result = inventory_policy("SKU-R", data_dir=policy_data)
    assert result["needs_reorder"] is False
    assert result["recommended_qty"] == 0
    assert result["reason"] == "Position 105 > ROP 104.85; no order needed."


@pytest.mark.parametrize(
    ("level", "z", "ss", "rop"),
    [(0.90, 1.28, 11.52, 101.52), (0.95, 1.65, 14.85, 104.85), (0.99, 2.33, 20.97, 110.97)],
)
def test_service_levels(policy_data, level, z, ss, rop):
    result = inventory_policy("SKU-P", service_level=level, data_dir=policy_data)
    assert (result["z"], result["safety_stock"], result["reorder_point"]) == (z, ss, rop)
    assert result["service_level"] == level


def test_eoq_is_rounded_up(policy_data):
    result = inventory_policy("SKU-P", data_dir=policy_data)
    assert result["eoq"] == 604.15
    assert result["recommended_qty"] == 605


# --- empty ---------------------------------------------------------------------
def test_zero_demand_item_is_never_reordered(policy_data):
    result = inventory_policy("SKU-Z", data_dir=policy_data)
    assert result["inventory_position"] == 0
    assert result["mean_daily_demand"] == 0.0
    assert result["eoq"] == 0.0
    assert result["needs_reorder"] is False
    assert result["recommended_qty"] == 0
    assert "No demand" in result["reason"]


def test_item_without_demand_rows(tmp_path):
    path = write_items_and_stock(tmp_path / "d", [("SKU-X", "X", 4.0, 0.25, 0, 0)])
    write_demand(path, [(END, "OTHER", 5)])
    result = inventory_policy("SKU-X", data_dir=path)
    assert result["needs_reorder"] is False
    assert result["low_confidence"] is True
    assert "No demand" in result["reason"]


# --- invalid -------------------------------------------------------------------
@pytest.mark.parametrize("level", [0.97, "high", None, True, 95, 0.0])
def test_invalid_service_level(policy_data, level):
    result = inventory_policy("SKU-P", service_level=level, data_dir=policy_data)
    assert set(result) == {"error"}
    assert "0.90, 0.95, 0.99" in result["error"]


def test_invalid_service_level_in_list_mode(policy_data):
    assert set(inventory_policy(service_level=0.5, data_dir=policy_data)) == {"error"}


@pytest.mark.parametrize("sku", ["SKU-999", "", 17])
def test_invalid_sku(policy_data, sku):
    assert set(inventory_policy(sku, data_dir=policy_data)) == {"error"}


def test_missing_files_return_error(tmp_path):
    assert set(inventory_policy("SKU-P", data_dir=tmp_path / "none")) == {"error"}
    assert set(inventory_policy(data_dir=tmp_path / "none")) == {"error"}


def test_zero_holding_cost_is_an_error_for_that_item(tmp_path):
    path = write_items_and_stock(
        tmp_path / "d",
        [("SKU-H", "H", 4.0, 0.0, 0, 0), ("SKU-P", "P", 4.0, 0.25, 50, 0)],
    )
    dates = days_ending(END, 31)
    rows = [
        (d, s, q) for s in ["SKU-H", "SKU-P"] for d, q in zip(dates, _mean10_std3(), strict=True)
    ]
    write_demand(path, rows)
    assert set(inventory_policy("SKU-H", data_dir=path)) == {"error"}
    # List mode still works for the other items and reports the bad one.
    listing = inventory_policy(data_dir=path)
    assert [r["sku"] for r in listing["reorder_items"]] == ["SKU-P"]
    assert [e["sku"] for e in listing["errors"]] == ["SKU-H"]


def test_item_without_a_stock_row_is_reported_not_hidden(policy_data):
    stock = pd.read_csv(policy_data / "stock.csv")
    stock[stock["sku"] != "SKU-P"].to_csv(policy_data / "stock.csv", index=False)
    listing = inventory_policy(data_dir=policy_data)
    assert "SKU-P" not in [r["sku"] for r in listing["reorder_items"]]
    assert {"sku": "SKU-P", "error": "No row in stock.csv."} in listing["errors"]
    assert set(inventory_policy("SKU-P", data_dir=policy_data)) == {"error"}


# --- business rules --------------------------------------------------------------
def test_open_order_counts_in_position(policy_data):
    result = inventory_policy("SKU-S", data_dir=policy_data)
    assert (result["on_hand"], result["on_order"], result["inventory_position"]) == (50, 100, 150)
    assert result["needs_reorder"] is False


def test_low_history_is_flagged_in_item_and_reason(policy_data):
    result = inventory_policy("SKU-N", data_dir=policy_data)
    assert result["low_confidence"] is True
    assert result["needs_reorder"] is True  # ROP 90 (std 0), position 0
    assert result["reason"].endswith("Low history (10 days); estimate unreliable.")


def test_list_mode_returns_only_reorder_items(policy_data):
    result = inventory_policy(data_dir=policy_data)
    assert set(result) == {
        "service_level",
        "z",
        "reorder_items",
        "count",
        "low_confidence_skus",
        "truncated",
    }
    assert [r["sku"] for r in result["reorder_items"]] == ["SKU-N", "SKU-P", "SKU-Q"]
    assert result["count"] == 3
    assert result["low_confidence_skus"] == ["SKU-N"]
    assert result["truncated"] is False
    assert (result["service_level"], result["z"]) == (0.95, 1.65)
    assert all(r["needs_reorder"] for r in result["reorder_items"])


def test_list_mode_items_equal_single_mode(policy_data):
    listing = inventory_policy(data_dir=policy_data)
    for row in listing["reorder_items"]:
        assert row == inventory_policy(row["sku"], data_dir=policy_data)


def test_list_is_capped_at_50_rows(tmp_path):
    skus = [f"SKU-{i:03d}" for i in range(60)]
    path = write_items_and_stock(tmp_path / "d", [(s, s, 4.0, 0.25, 0, 0) for s in skus])
    write_demand(path, [(d, s, 10) for s in skus for d in days_ending(END, 31)])
    result = inventory_policy(data_dir=path)
    assert len(result["reorder_items"]) == 50
    assert result["count"] == 60
    assert result["truncated"] is True


def test_sku_is_normalized(policy_data):
    assert inventory_policy(" sku-p ", data_dir=policy_data) == inventory_policy(
        "SKU-P", data_dir=policy_data
    )


def test_result_is_json_serializable(policy_data):
    json.dumps(inventory_policy("SKU-P", data_dir=policy_data))
    json.dumps(inventory_policy(data_dir=policy_data))


# --- generated data (spec §1 deliberate cases) ----------------------------------
@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    path = tmp_path_factory.mktemp("gen")
    generate(seed=42, out_dir=path)
    return path


def test_generated_deliberate_cases(generated):
    listing = inventory_policy(data_dir=generated)
    reorder = {r["sku"] for r in listing["reorder_items"]}
    assert "SKU-020" in reorder  # position = floor(ROP)
    assert "SKU-012" not in reorder  # covered by the open order
    assert "SKU-039" not in reorder  # zero demand
    assert "SKU-038" in listing["low_confidence_skus"]  # 10 days of history
    assert 0.25 <= listing["count"] / 40 <= 0.35
