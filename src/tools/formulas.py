"""Pure inventory formulas (course formula sheet; spec §4, decisions D1, D2, D5, D7).

These helpers raise ValueError on invalid input. The tools that call them catch
the error and return {"error": ...} to the model, so nothing raises to the user.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

# D1: fixed z table so 95% gives exactly 1.65 as in the guidelines.
Z_TABLE: dict[float, float] = {0.90: 1.28, 0.95: 1.65, 0.99: 2.33}


def z_for(service_level: float) -> float:
    """Return z for a supported service level (0.90, 0.95 or 0.99)."""
    if isinstance(service_level, bool) or not isinstance(service_level, int | float):
        raise ValueError("service_level must be one of 0.90, 0.95, 0.99")
    key = round(float(service_level), 4)
    if key not in Z_TABLE:
        raise ValueError("service_level must be one of 0.90, 0.95, 0.99")
    return Z_TABLE[key]


def daily_stats(values: Sequence[float]) -> tuple[float, float]:
    """Mean and sample std (ddof=1, D5) of daily demand. Fewer than 2 values -> std 0."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    mean = sum(values) / n
    if n < 2:
        return mean, 0.0
    variance = sum((v - mean) ** 2 for v in values) / (n - 1)
    return mean, math.sqrt(variance)


def safety_stock(z: float, std_daily_demand: float, lead_time_days: float) -> float:
    """SS = z * sigma_d * sqrt(L)."""
    return z * std_daily_demand * math.sqrt(lead_time_days)


def reorder_point(mean_daily_demand: float, lead_time_days: float, ss: float) -> float:
    """ROP = mean_d * L + SS."""
    return mean_daily_demand * lead_time_days + ss


def annual_demand(mean_daily_demand: float) -> float:
    """D = 365 * mean_d."""
    return 365 * mean_daily_demand


def holding_cost_per_unit(unit_cost: float, holding_rate: float) -> float:
    """H = unit_cost * holding_rate (annual, per unit; D2)."""
    return unit_cost * holding_rate


def eoq(annual_demand_units: float, order_cost: float, holding_cost: float) -> float:
    """EOQ = sqrt(2 * D * S / H). Zero demand -> 0. H must be positive."""
    if holding_cost <= 0:
        raise ValueError("holding cost per unit must be positive")
    if annual_demand_units <= 0:
        return 0.0
    return math.sqrt(2 * annual_demand_units * order_cost / holding_cost)


def recommended_qty(eoq_units: float) -> int:
    """Order quantity: EOQ rounded up to a whole unit."""
    return math.ceil(eoq_units)


def needs_reorder(inventory_position: float, rop: float, mean_daily_demand: float) -> bool:
    """Reorder when on_hand + on_order <= ROP, but never for an item with no demand (D7)."""
    return bool(mean_daily_demand > 0 and inventory_position <= rop)
