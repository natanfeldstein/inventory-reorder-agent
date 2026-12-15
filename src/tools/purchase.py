"""Tool: draft_purchase_request, the only write tool (spec §5).

Appends one draft row to data/purchase_requests.csv. It sends nothing anywhere.
The approval gate is enforced by the caller (call_tool / the agent loop), not here.
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from data.generate import PR_COLUMNS
from src import data
from src.tools import formulas as f

FILE_NAME = "purchase_requests.csv"
MAX_QTY = 100_000
MAX_REASON = 300


def _validate_qty(qty: object) -> int:
    if isinstance(qty, bool) or not isinstance(qty, int | float):
        raise ValueError
    if isinstance(qty, float) and not qty.is_integer():
        raise ValueError
    if not 1 <= qty <= MAX_QTY:
        raise ValueError
    return int(qty)


def _next_id(path: Path) -> str:
    if not path.exists() or path.stat().st_size == 0:
        return "PR-0001"
    existing = pd.read_csv(path, dtype=str)
    if list(existing.columns) != PR_COLUMNS:
        raise ValueError("unexpected columns")
    ids = existing["request_id"].dropna()
    if not ids.str.fullmatch(r"PR-\d{4,}").all():
        raise ValueError("unexpected request_id")
    numbers = [int(i.split("-")[1]) for i in ids]
    return f"PR-{max(numbers, default=0) + 1:04d}"


def draft_purchase_request(
    sku: str,
    qty: int,
    reason: str,
    service_level: float | None = None,
    *,
    data_dir: str | Path | None = None,
) -> dict:
    """Write one draft purchase request. Invalid input -> {"error"} and nothing is written."""
    try:
        key = data.normalize_sku(sku)
    except ValueError:
        return {"error": "sku must be text like 'SKU-017'. Use get_stock() to list SKUs."}
    try:
        units = _validate_qty(qty)
    except ValueError:
        return {"error": f"qty must be a whole number between 1 and {MAX_QTY:,}."}
    if not isinstance(reason, str) or not reason.strip():
        return {"error": "reason must not be empty. Say why the order is needed."}
    if len(reason) > MAX_REASON:
        return {"error": f"reason is too long ({len(reason)} chars); keep it to {MAX_REASON}."}
    level = ""
    if service_level is not None:
        try:
            f.z_for(service_level)
        except ValueError:
            return {"error": "service_level must be one of 0.90, 0.95, 0.99."}
        level = round(float(service_level), 2)
    try:
        items = data.load_items(data_dir)
    except (FileNotFoundError, KeyError, ValueError):
        return {"error": "Item data is not available. Run `python data/generate.py`."}
    if key not in set(items["sku"]):
        return {"error": f"Unknown sku '{key}'. Use get_stock() without sku to list SKUs."}

    path = data.resolve_dir(data_dir) / FILE_NAME
    try:
        request_id = _next_id(path)
    except (KeyError, ValueError, IndexError):
        return {"error": f"{FILE_NAME} is damaged; it could not be read."}
    created_at = datetime.now(UTC).isoformat(timespec="seconds")
    row = {
        "request_id": request_id,
        "created_at": created_at,
        "sku": key,
        "qty": units,
        "reason": reason.strip(),
        "service_level": level,
        "status": "draft",
    }
    new_file = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=PR_COLUMNS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)  # one append per request
    return {
        "request_id": request_id,
        "sku": key,
        "qty": units,
        "status": "draft",
        "created_at": created_at,
    }
