"""Tool: inventory_policy (spec §4; decisions D1, D2, D7, D8).

Safety stock, reorder point and EOQ per item, and the reorder decision.
Demand statistics come from src.tools.demand.demand_stats (same logic as
get_demand_stats, 90-day window), so nothing is computed twice.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src import data
from src.tools import formulas as f
from src.tools.demand import DEFAULT_DAYS, demand_stats

MAX_ROWS = 50  # spec R0.7
LEVEL_ERROR = "service_level must be one of 0.90, 0.95, 0.99. Default is 0.95."


def _reason(stats: dict, position: int, rop: float, qty: int, reorder: bool) -> str:
    if stats["mean_daily_demand"] <= 0:
        text = f"No demand in last {stats['days_requested']} days."
    elif reorder:
        text = f"Position {position} <= ROP {rop:.2f}; order EOQ {qty}."
    else:
        text = f"Position {position} > ROP {rop:.2f}; no order needed."
    if stats["low_confidence"]:
        text += f" Low history ({stats['history_days']} days); estimate unreliable."
    return text


def _item_policy(item, stock_row, demand: pd.DataFrame, level: float, z: float) -> dict:
    """Policy for one item. Raises ValueError when holding cost per unit is not positive."""
    sku = str(item["sku"])
    stats = demand_stats(sku, DEFAULT_DAYS, demand)
    mean, std = stats["mean_daily_demand"], stats["std_daily_demand"]
    lead = int(item["lead_time_days"])
    order_cost = float(item["order_cost"])
    holding = f.holding_cost_per_unit(float(item["unit_cost"]), float(item["holding_rate"]))
    if holding <= 0:
        raise ValueError(f"Holding cost per unit for '{sku}' is not positive; check items.csv.")

    ss = f.safety_stock(z, std, lead)
    rop = f.reorder_point(mean, lead, ss)
    annual = f.annual_demand(mean)
    eoq = f.eoq(annual, order_cost, holding)
    on_hand, on_order = int(stock_row["on_hand"]), int(stock_row["on_order"])
    position = on_hand + on_order
    reorder = f.needs_reorder(position, rop, mean)  # decided on unrounded values (R0.5)
    qty = f.recommended_qty(eoq) if reorder else 0
    return {
        "sku": sku,
        "name": str(item["name"]),
        "service_level": level,
        "z": z,
        "mean_daily_demand": round(mean, 2),
        "std_daily_demand": round(std, 2),
        "lead_time_days": lead,
        "safety_stock": round(ss, 2),
        "reorder_point": round(rop, 2),
        "annual_demand": round(annual, 2),
        "order_cost": round(order_cost, 2),
        "holding_cost_per_unit": round(holding, 2),
        "eoq": round(eoq, 2),
        "recommended_qty": qty,
        "on_hand": on_hand,
        "on_order": on_order,
        "inventory_position": position,
        "needs_reorder": reorder,
        "low_confidence": stats["low_confidence"],
        "reason": _reason(stats, position, rop, qty, reorder),
    }


def inventory_policy(
    sku: str | None = None,
    service_level: float = 0.95,
    *,
    data_dir: str | Path | None = None,
) -> dict:
    """SS, ROP and EOQ for one sku, or the list of items that need a reorder now."""
    try:
        z = f.z_for(service_level)
    except ValueError:
        return {"error": LEVEL_ERROR}
    level = round(float(service_level), 2)

    key = None
    if sku is not None:
        try:
            key = data.normalize_sku(sku)
        except ValueError:
            return {"error": "sku must be text like 'SKU-017'. Use get_stock() to list SKUs."}

    try:
        items = data.load_items(data_dir).set_index("sku", drop=False)
        stock = data.load_stock(data_dir).set_index("sku", drop=False)
        demand = data.load_demand(data_dir)
    except (FileNotFoundError, KeyError, ValueError):
        return {"error": "Inventory data is not available. Run `python data/generate.py`."}

    if key is not None:
        if key not in items.index or key not in stock.index:
            return {"error": f"Unknown sku '{key}'. Use get_stock() without sku to list SKUs."}
        try:
            return _item_policy(items.loc[key], stock.loc[key], demand, level, z)
        except ValueError as exc:
            return {"error": str(exc)}

    reorder_items, low_confidence, errors = [], [], []
    for s in sorted(items.index):
        if s not in stock.index:
            errors.append({"sku": s, "error": "No row in stock.csv."})
            continue
        try:
            row = _item_policy(items.loc[s], stock.loc[s], demand, level, z)
        except ValueError as exc:
            errors.append({"sku": s, "error": str(exc)})
            continue
        if row["low_confidence"]:
            low_confidence.append(s)
        if row["needs_reorder"]:
            reorder_items.append(row)

    result = {
        "service_level": level,
        "z": z,
        "reorder_items": reorder_items[:MAX_ROWS],
        "count": len(reorder_items),
        "low_confidence_skus": low_confidence[:MAX_ROWS],
        "truncated": len(reorder_items) > MAX_ROWS or len(low_confidence) > MAX_ROWS,
    }
    if errors:  # only when an item has bad data (e.g. holding cost <= 0)
        result["errors"] = errors[:MAX_ROWS]
    return result
