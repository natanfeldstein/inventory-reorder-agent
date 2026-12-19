"""Tool: get_stock (spec §2). Current stock and annual holding cost (D9)."""

from __future__ import annotations

from pathlib import Path

from src import data
from src.tools import formulas as f

MAX_ROWS = 50  # spec R0.7


def _row(item, stock_row) -> dict:
    on_hand = int(stock_row["on_hand"])
    holding = f.holding_cost_per_unit(float(item["unit_cost"]), float(item["holding_rate"]))
    return {
        "sku": str(item["sku"]),
        "name": str(item["name"]),
        "on_hand": on_hand,
        "on_order": int(stock_row["on_order"]),
        "unit_cost": round(float(item["unit_cost"]), 2),
        "holding_rate": float(item["holding_rate"]),
        "annual_holding_cost": on_hand * holding,  # rounded by the caller
    }


def get_stock(
    sku: str | None = None,
    skus: list[str] | None = None,
    *,
    data_dir: str | Path | None = None,
) -> dict:
    """Stock on hand and on order, with annual holding cost.

    With sku: one item. With skus: only those items (max 50 rows) and their total
    holding cost. With neither: all items and the total over all items.
    Errors are returned as {"error": ...}.
    """
    if sku is not None and skus is not None:
        return {"error": "Give either sku (one item) or skus (a list), not both."}
    try:
        items = data.load_items(data_dir).set_index("sku", drop=False)
        stock = data.load_stock(data_dir).set_index("sku", drop=False)
    except (FileNotFoundError, KeyError, ValueError):
        return {"error": "Stock data is not available. Run `python data/generate.py`."}

    if sku is not None:
        try:
            key = data.normalize_sku(sku)
        except ValueError:
            return {"error": "sku must be text like 'SKU-017'. Use get_stock() to list SKUs."}
        if key not in items.index or key not in stock.index:
            return {"error": f"Unknown sku '{key}'. Use get_stock() without sku to list SKUs."}
        row = _row(items.loc[key], stock.loc[key])
        row["annual_holding_cost"] = round(row["annual_holding_cost"], 2)
        return row

    selected = sorted(s for s in items.index if s in stock.index)
    if skus is not None:
        if not isinstance(skus, list) or not skus:
            return {"error": "skus must be a non-empty list like ['SKU-003', 'SKU-008']."}
        try:
            wanted = {data.normalize_sku(s) for s in skus}
        except ValueError:
            return {"error": "Every sku in skus must be text like 'SKU-017'."}
        unknown = sorted(wanted - set(selected))
        if unknown:
            return {"error": f"Unknown sku(s) {unknown}. Use get_stock() without sku to list SKUs."}
        selected = sorted(wanted)

    rows = [_row(items.loc[s], stock.loc[s]) for s in selected]
    total = sum(r["annual_holding_cost"] for r in rows)
    for r in rows:
        r["annual_holding_cost"] = round(r["annual_holding_cost"], 2)
    return {
        "items": rows[:MAX_ROWS],
        "count": len(rows),
        "total_annual_holding_cost": round(total, 2),
        "truncated": len(rows) > MAX_ROWS,
    }
