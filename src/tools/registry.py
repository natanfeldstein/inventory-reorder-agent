"""Tool registry: the 4 tools, their JSON schemas for the model, and the write gate.

Only names in TOOLS can be called. call_tool never raises and never runs a tool in
WRITE_TOOLS unless approved=True (architecture §7: enforcement in code, not in the prompt).
"""

from __future__ import annotations

from pathlib import Path

from src.tools.demand import get_demand_stats
from src.tools.policy import inventory_policy
from src.tools.purchase import draft_purchase_request
from src.tools.stock import get_stock

TOOLS = {
    "get_stock": get_stock,
    "get_demand_stats": get_demand_stats,
    "inventory_policy": inventory_policy,
    "draft_purchase_request": draft_purchase_request,
}
WRITE_TOOLS = frozenset({"draft_purchase_request"})

_SKU = {"type": "string", "description": "Item id such as 'SKU-017' (case does not matter)."}


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        },
    }


TOOL_SCHEMAS = [
    _fn(
        "get_stock",
        "Current stock: on hand, on order, unit cost and annual holding cost. "
        "With sku: one item. With skus: only those items and their total holding cost. "
        "With neither: all items (max 50) and the total holding cost. "
        "Use it to find an item's sku by name.",
        {
            "sku": _SKU,
            "skus": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "description": "Several item ids, e.g. ['SKU-003', 'SKU-008']. "
                "Returns those items and the sum of their annual holding cost.",
            },
        },
        [],
    ),
    _fn(
        "get_demand_stats",
        "Mean and sample standard deviation of daily demand for one item over the last "
        "`days` days, ending on the last date in the data. low_confidence is true when "
        "there are fewer than 30 days of history.",
        {
            "sku": _SKU,
            "days": {
                "type": "integer",
                "minimum": 7,
                "maximum": 180,
                "description": "Window length in days (7-180). Default 90.",
            },
        },
        ["sku"],
    ),
    _fn(
        "inventory_policy",
        "Safety stock, reorder point (ROP), EOQ and the reorder decision, with a short reason. "
        "With sku: one item. Without sku: only the items that need a reorder now, plus "
        "low-confidence items. Always use this for 'what should I order' questions.",
        {
            "sku": _SKU,
            "service_level": {
                "type": "number",
                "enum": [0.9, 0.95, 0.99],
                "description": "Service level for safety stock. Default 0.95.",
            },
        },
        [],
    ),
    _fn(
        "draft_purchase_request",
        "Create a DRAFT purchase request in a local file (nothing is sent). The user must "
        "approve it in the app before it runs. Call it only when the user asks to create "
        "drafts, with the qty from inventory_policy.",
        {
            "sku": _SKU,
            "qty": {
                "type": "integer",
                "minimum": 1,
                "maximum": 100000,
                "description": "Units to order (whole number).",
            },
            "reason": {
                "type": "string",
                "maxLength": 300,
                "description": "Short reason, e.g. 'Position 98 <= ROP 98.96'.",
            },
        },
        ["sku", "qty", "reason"],
    ),
]
_ALLOWED = {
    s["function"]["name"]: set(s["function"]["parameters"]["properties"]) for s in TOOL_SCHEMAS
}
_REQUIRED = {s["function"]["name"]: s["function"]["parameters"]["required"] for s in TOOL_SCHEMAS}


def call_tool(
    name: str,
    arguments: object,
    *,
    approved: bool = False,
    data_dir: str | Path | None = None,
    code_args: dict | None = None,
) -> dict:
    """Run a tool by name with model-supplied arguments. Errors come back as {"error"}.

    code_args are added by our code after the model's arguments are checked (e.g. the
    sidebar service level for draft_purchase_request), so the model cannot set them.
    """
    if name not in TOOLS:
        return {"error": f"Unknown tool '{name}'. Available tools: {', '.join(TOOLS)}."}
    if not isinstance(arguments, dict):
        return {"error": "Tool arguments must be a JSON object."}
    unexpected = sorted(set(arguments) - _ALLOWED[name])
    if unexpected:
        return {"error": f"Unexpected argument(s) for {name}: {', '.join(unexpected)}."}
    if name in WRITE_TOOLS and not approved:
        return {"error": f"{name} needs the user's approval before it runs."}
    try:
        return TOOLS[name](**arguments, **(code_args or {}), data_dir=data_dir)
    except TypeError:
        required = ", ".join(_REQUIRED[name])
        return {"error": f"Missing argument(s) for {name}. Required: {required}."}
