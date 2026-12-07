"""Oracle tests for get_demand_stats (spec §3, decisions D3, D5, D6)."""

import json

import pytest

from src.tools.demand import get_demand_stats


# --- regular -------------------------------------------------------------------
def test_five_days_mean_and_sample_std(demand_data):
    result = get_demand_stats("SKU-A", days=7, data_dir=demand_data)
    assert result == {
        "sku": "SKU-A",
        "days_requested": 7,
        "window_start": "2026-11-24",
        "reference_date": "2026-11-30",
        "history_days": 5,
        "mean_daily_demand": 10.0,
        "std_daily_demand": 1.41,  # sqrt(8/4) with ddof=1
        "total_demand": 50,
        "low_confidence": True,
    }


# --- boundary ------------------------------------------------------------------
def test_exactly_30_days_is_not_low_confidence(demand_data):
    result = get_demand_stats("SKU-B", data_dir=demand_data)
    assert result["history_days"] == 30
    assert result["low_confidence"] is False
    assert result["std_daily_demand"] == 0.0


def test_29_days_is_low_confidence(demand_data):
    result = get_demand_stats("SKU-C", data_dir=demand_data)
    assert result["history_days"] == 29
    assert result["low_confidence"] is True


@pytest.mark.parametrize("days", [7, 180])
def test_days_limits_are_accepted(demand_data, days):
    assert "error" not in get_demand_stats("SKU-A", days=days, data_dir=demand_data)


def test_window_excludes_older_rows(demand_data):
    # SKU-B has 30 days; a 7-day window sees only the last 7.
    result = get_demand_stats("SKU-B", days=7, data_dir=demand_data)
    assert result["history_days"] == 7
    assert result["total_demand"] == 28


# --- empty ---------------------------------------------------------------------
def test_item_without_rows_in_window(demand_data):
    result = get_demand_stats("SKU-D", data_dir=demand_data)
    assert result["history_days"] == 0
    assert result["mean_daily_demand"] == 0.0
    assert result["std_daily_demand"] == 0.0
    assert result["total_demand"] == 0
    assert result["low_confidence"] is True


# --- invalid -------------------------------------------------------------------
@pytest.mark.parametrize("days", [0, 6, 181, 500, -7, "abc", 2.5, None, True])
def test_invalid_days_returns_error(demand_data, days):
    result = get_demand_stats("SKU-A", days=days, data_dir=demand_data)
    assert set(result) == {"error"}


@pytest.mark.parametrize("sku", ["SKU-999", "", 17, None])
def test_invalid_sku_returns_error(demand_data, sku):
    result = get_demand_stats(sku, data_dir=demand_data)
    assert set(result) == {"error"}


def test_missing_files_return_error(tmp_path):
    assert set(get_demand_stats("SKU-A", data_dir=tmp_path / "none")) == {"error"}


# --- business rules --------------------------------------------------------------
def test_default_window_is_90_days(demand_data):
    result = get_demand_stats("SKU-A", data_dir=demand_data)
    assert result["days_requested"] == 90
    assert result["window_start"] == "2026-09-02"


def test_integer_valued_float_days_is_accepted(demand_data):
    # JSON from a model may send 90.0; it is still a whole number of days.
    assert get_demand_stats("SKU-A", days=90.0, data_dir=demand_data)["days_requested"] == 90


def test_sku_is_normalized(demand_data):
    assert get_demand_stats(" sku-a ", days=7, data_dir=demand_data) == get_demand_stats(
        "SKU-A", days=7, data_dir=demand_data
    )


def test_result_is_json_serializable(demand_data):
    json.dumps(get_demand_stats("SKU-A", data_dir=demand_data))
