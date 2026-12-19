"""Tool: get_demand_stats (spec §3; decisions D3, D4, D5, D6)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src import data
from src.tools import formulas as f

DEFAULT_DAYS = 90
MIN_DAYS, MAX_DAYS = 7, 180
LOW_CONFIDENCE_DAYS = 30  # D6


def validate_days(days: object) -> int:
    """Whole number of days in 7..180 (a float like 90.0 is accepted). Else ValueError."""
    if isinstance(days, bool) or not isinstance(days, int | float):
        raise ValueError(f"days must be a whole number between {MIN_DAYS} and {MAX_DAYS}")
    if isinstance(days, float) and not days.is_integer():
        raise ValueError(f"days must be a whole number between {MIN_DAYS} and {MAX_DAYS}")
    if not MIN_DAYS <= days <= MAX_DAYS:
        raise ValueError(f"days must be between {MIN_DAYS} and {MAX_DAYS}")
    return int(days)


def demand_stats(sku: str, days: int, demand: pd.DataFrame) -> dict:
    """Unrounded stats for one normalized sku over the last `days` days (shared logic)."""
    ref = demand["date"].max()  # D3: reference date = last date in the data
    start = ref - pd.Timedelta(days=days - 1)
    qty = demand.loc[(demand["sku"] == sku) & (demand["date"] >= start), "qty"].tolist()
    mean, std = f.daily_stats(qty)
    return {
        "sku": sku,
        "days_requested": days,
        "window_start": start.strftime("%Y-%m-%d"),
        "reference_date": ref.strftime("%Y-%m-%d"),
        "history_days": len(qty),
        "mean_daily_demand": mean,
        "std_daily_demand": std,
        "total_demand": int(sum(qty)),
        "low_confidence": len(qty) < LOW_CONFIDENCE_DAYS,
    }


def get_demand_stats(
    sku: str, days: int = DEFAULT_DAYS, *, data_dir: str | Path | None = None
) -> dict:
    """Mean and sample std of daily demand for one sku over the last `days` days."""
    try:
        key = data.normalize_sku(sku)
    except ValueError:
        return {"error": "sku must be text like 'SKU-017'. Use get_stock() to list SKUs."}
    try:
        window = validate_days(days)
    except ValueError as exc:
        return {"error": f"{exc}. Default is {DEFAULT_DAYS}."}
    try:
        items = data.load_items(data_dir)
        demand = data.load_demand(data_dir)
    except (FileNotFoundError, KeyError, ValueError):
        return {"error": "Demand data is not available. Run `python data/generate.py`."}
    if key not in set(items["sku"]):
        return {"error": f"Unknown sku '{key}'. Use get_stock() without sku to list SKUs."}

    result = demand_stats(key, window, demand)
    result["mean_daily_demand"] = round(result["mean_daily_demand"], 2)
    result["std_daily_demand"] = round(result["std_daily_demand"], 2)
    return result
