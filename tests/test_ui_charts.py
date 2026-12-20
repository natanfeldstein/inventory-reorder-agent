"""T8.6 helper tests: data for the two item charts (spec §7 U10, U11)."""

import pandas as pd

from src.ui import CHART_DAYS, demand_chart_data, stock_chart_data

ITEM = {"sku": "SKU-A", "reorder_point": 59.57, "safety_stock": 11.78}


def _history(days):
    dates = pd.date_range(end="2026-11-30", periods=days, freq="D")
    return pd.DataFrame(
        {
            "date": dates,
            "sku": "SKU-A",
            "on_hand": range(days),
            "on_order": [10] * days,
            "received": [0] * days,
        }
    )


def test_stock_chart_has_stock_position_and_the_policy_lines():
    data = stock_chart_data(_history(5), ITEM)
    assert list(data.columns) == ["On hand", "On hand + on order", "ROP", "Safety stock"]
    assert list(data["On hand"]) == [0, 1, 2, 3, 4]
    assert list(data["On hand + on order"]) == [10, 11, 12, 13, 14]
    assert set(data["ROP"]) == {59.57}  # the tool's number, a flat line
    assert set(data["Safety stock"]) == {11.78}
    assert data.index[-1] == pd.Timestamp("2026-11-30")


def test_stock_chart_keeps_the_last_180_days():
    assert CHART_DAYS == 180
    data = stock_chart_data(_history(200), ITEM)
    assert len(data) == 180
    assert data.index[0] == pd.Timestamp("2026-11-30") - pd.Timedelta(days=179)


def test_demand_chart_is_one_item_over_the_last_180_days():
    dates = pd.date_range(end="2026-11-30", periods=200, freq="D")
    demand = pd.concat(
        [
            pd.DataFrame({"date": dates, "sku": "SKU-A", "qty": 3}),
            pd.DataFrame({"date": dates, "sku": "SKU-B", "qty": 9}),
        ]
    )
    data = demand_chart_data(demand, "SKU-A")
    assert list(data.columns) == ["Daily demand"]
    assert len(data) == 180 and set(data["Daily demand"]) == {3}


def test_short_history_gives_only_the_days_that_exist():
    data = stock_chart_data(_history(10), ITEM)
    assert len(data) == 10  # the new item SKU-038 has 10 days
