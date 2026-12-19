"""Oracle tests for src/tools/formulas.py (spec §4, project-definition §12).

Expected values are computed by hand from the formulas, not from the code.
Fixture: mean=10, std=3, L=9, unit_cost=4, holding_rate=0.25, S=50.
"""

import math

import pytest

from src.tools import formulas as f


# --- z table (D1) ---------------------------------------------------------
@pytest.mark.parametrize(("level", "z"), [(0.90, 1.28), (0.95, 1.65), (0.99, 2.33)])
def test_z_for_known_levels(level, z):
    assert f.z_for(level) == z


@pytest.mark.parametrize("bad", [0.97, 1.0, 0, -0.95, "high", None, True])
def test_z_for_invalid_level_raises(bad):
    with pytest.raises(ValueError):
        f.z_for(bad)


# --- safety stock and reorder point --------------------------------------
def test_safety_stock_95():
    assert f.safety_stock(1.65, 3, 9) == pytest.approx(14.85)


@pytest.mark.parametrize(("level", "rop"), [(0.90, 101.52), (0.95, 104.85), (0.99, 110.97)])
def test_reorder_point_by_service_level(level, rop):
    ss = f.safety_stock(f.z_for(level), 3, 9)
    assert f.reorder_point(10, 9, ss) == pytest.approx(rop)


def test_zero_std_gives_zero_safety_stock():
    assert f.safety_stock(1.65, 0, 9) == 0


# --- EOQ -------------------------------------------------------------------
def test_eoq_oracle_fixture():
    annual = f.annual_demand(10)
    holding = f.holding_cost_per_unit(4, 0.25)
    assert annual == 3650
    assert holding == 1
    assert f.eoq(annual, 50, holding) == pytest.approx(604.15, abs=0.01)


def test_eoq_session8_example():
    assert f.eoq(1200, 50, 2) == pytest.approx(244.949, abs=0.001)


def test_eoq_zero_demand_is_zero():
    assert f.eoq(0, 50, 1) == 0


@pytest.mark.parametrize("bad_holding", [0, -1])
def test_eoq_non_positive_holding_cost_raises(bad_holding):
    with pytest.raises(ValueError):
        f.eoq(3650, 50, bad_holding)


def test_recommended_qty_rounds_up():
    assert f.recommended_qty(604.15) == 605
    assert f.recommended_qty(605.0) == 605


# --- reorder rule (PG + D7) -----------------------------------------------
def test_needs_reorder_boundary():
    rop = 104.85
    assert f.needs_reorder(104, rop, mean_daily_demand=10) is True
    assert f.needs_reorder(105, rop, mean_daily_demand=10) is False


def test_open_order_counts_in_position():
    # on_hand 50 + on_order 100 = 150 > ROP
    assert f.needs_reorder(50 + 100, 104.85, mean_daily_demand=10) is False


def test_no_demand_never_reorders():
    assert f.needs_reorder(0, 0, mean_daily_demand=0) is False


# --- daily demand statistics (D5) ----------------------------------------
def test_daily_stats_sample_std():
    mean, std = f.daily_stats([8, 10, 12, 10, 10])
    assert mean == 10
    assert std == pytest.approx(math.sqrt(2), abs=0.005)  # 1.41, ddof=1


def test_daily_stats_single_value_has_zero_std():
    assert f.daily_stats([7]) == (7, 0.0)


def test_daily_stats_empty():
    assert f.daily_stats([]) == (0.0, 0.0)
