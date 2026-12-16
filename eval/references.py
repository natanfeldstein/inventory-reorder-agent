"""T10.1: reference answers for the evaluation set (spec §8).

Each question in eval/questions.json names a rule and the references it needs. A reference
is never a typed-in number: it is either a field of a tool's output, {"tool", "args",
"field"}, or one of the named functions below, {"fn", "args"}. Both call the tool functions
directly on the data, not the agent, so the answers are computed before any run.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.data import load_items
from src.tools.demand import get_demand_stats
from src.tools.policy import inventory_policy
from src.tools.stock import get_stock

QUESTIONS_PATH = Path(__file__).resolve().parent / "questions.json"

READ_TOOLS = {
    "get_stock": get_stock,
    "get_demand_stats": get_demand_stats,
    "inventory_policy": inventory_policy,
}


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# --- named references ----------------------------------------------------------------
def _reorder_items(service_level: float, data_dir) -> list[dict]:
    return inventory_policy(service_level=service_level, data_dir=data_dir)["reorder_items"]


def reorder_skus(service_level: float = 0.95, *, data_dir=None) -> list[str]:
    return sorted(r["sku"] for r in _reorder_items(service_level, data_dir))


def reorder_qtys(service_level: float = 0.95, *, data_dir=None) -> list[int]:
    return [r["recommended_qty"] for r in _reorder_items(service_level, data_dir)]


def reorder_diff(high: float = 0.99, low: float = 0.95, *, data_dir=None) -> list[str]:
    return sorted(
        set(reorder_skus(high, data_dir=data_dir)) - set(reorder_skus(low, data_dir=data_dir))
    )


def holding_cost(which: str = "all", *, data_dir=None) -> float:
    skus = reorder_skus(data_dir=data_dir) if which == "reorder" else None
    return get_stock(skus=skus, data_dir=data_dir)["total_annual_holding_cost"]


def low_confidence_skus(*, data_dir=None) -> list[str]:
    skus = load_items(data_dir)["sku"]
    return [s for s in skus if inventory_policy(sku=s, data_dir=data_dir).get("low_confidence")]


def low_confidence_stock(*, data_dir=None) -> list[int]:
    stock = {r["sku"]: r for r in get_stock(data_dir=data_dir)["items"]}
    return [
        v
        for s in low_confidence_skus(data_dir=data_dir)
        for v in (stock[s]["on_hand"], stock[s]["on_order"])
    ]


def on_order_skus(*, data_dir=None) -> list[str]:
    return sorted(r["sku"] for r in get_stock(data_dir=data_dir)["items"] if r["on_order"] > 0)


NAMED = {
    f.__name__: f
    for f in (
        reorder_skus,
        reorder_qtys,
        reorder_diff,
        holding_cost,
        low_confidence_skus,
        low_confidence_stock,
        on_order_skus,
    )
}


def resolve(ref: dict, data_dir=None):
    """The value of one reference, computed from the data."""
    args = ref.get("args", {})
    if "fn" in ref:
        if ref["fn"] not in NAMED:
            raise ValueError(f"unknown reference function: {ref['fn']}")
        return NAMED[ref["fn"]](**args, data_dir=data_dir)
    if ref.get("tool") not in READ_TOOLS:
        raise ValueError(f"references may only use read tools, not {ref.get('tool')}")
    result = READ_TOOLS[ref["tool"]](**args, data_dir=data_dir)
    if "error" in result:
        raise ValueError(f"reference {ref} failed: {result['error']}")
    return result[ref["field"]]


def _numbers(refs: list[dict], data_dir) -> list[float]:
    values = []
    for ref in refs:
        v = resolve(ref, data_dir)
        values.extend(v if isinstance(v, list) else [v])
    return values


def reference(question: dict, data_dir=None) -> dict:
    """The question's check with every reference replaced by its computed value."""
    check = dict(question["check"])
    for key in ("skus", "or_skus"):
        if key in check:
            check[key] = resolve(check[key], data_dir)
    if "values" in check:
        check["values"] = _numbers(check["values"], data_dir)
    if "needs_reorder" in check:
        check["needs_reorder"] = resolve(check["needs_reorder"], data_dir)
    return check
