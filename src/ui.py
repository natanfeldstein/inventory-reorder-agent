"""UI helpers for app.py that need no Streamlit (spec §7): examples, messages, steps, tables.

Kept apart from app.py so they are easy to test and to read.
"""

from __future__ import annotations

import json

import pandas as pd

from src.agent import ERROR_MESSAGES
from src.config import ModelConfig
from src.tools.registry import call_tool

# U2: 4 example buttons = Q1, Q2, Q3, Q5 from project-definition §12.
EXAMPLE_QUESTIONS = (
    "What should I order today, and create draft orders for them.",
    "Why does SKU-020 need to be reordered? Show me its demand.",
    "How much does it cost per year to hold the stock of the items we need to reorder?",
    "Which items don't have enough history for a reliable estimate, "
    "and how much stock do they have?",
)

DEFAULT_SERVICE_LEVEL = 0.95  # U11: the sidebar starts here (spec §2)

# U9: columns of the "To order today" table, in order. Only "Create" can be edited.
ORDER_COLUMNS = [
    "Create",
    "⚠",
    "SKU",
    "Name",
    "On hand",
    "On order",
    "ROP",
    "Recommended qty",
    "Reason",
]

CHART_DAYS = 180  # U10: the charts show the last 180 days

UNEXPECTED_ERROR = "Something went wrong while answering. Please try again or start a new chat."


def error_message(result: dict) -> str:
    """The text shown to the user for a failed agent result (U7). Never a traceback.

    For config_error the detail is shown, because it only says which key variable to set.
    """
    code = result.get("error")
    if code == "config_error" and result.get("error_detail"):
        return result["error_detail"]
    return ERROR_MESSAGES.get(code, UNEXPECTED_ERROR)


def chat_history(messages: list[dict]) -> list[dict]:
    """The history sent to the agent: role and content only.

    The UI keeps each answer's steps next to it (U3), but the model must not receive them.
    """
    return [{"role": m["role"], "content": m["content"]} for m in messages]


def step_json(value) -> str:
    """Arguments or a result as indented JSON for the steps expander (U3)."""
    return json.dumps(value, indent=2, ensure_ascii=False)


def tables_from_steps(steps: list[dict]) -> list[tuple[str, pd.DataFrame]]:
    """One table for each non-empty list of records in a tool result (U4).

    The table shows the tool's own numbers as they are. Nothing is computed here.
    """
    tables = []
    for step in steps:
        result = step.get("result")
        if not isinstance(result, dict):
            continue
        for key, value in result.items():
            if value and isinstance(value, list) and all(isinstance(v, dict) for v in value):
                tables.append((f"{step['tool']} · {key}", pd.DataFrame(value)))
    return tables


def level_label(level: float) -> str:
    """0.95 -> "95%" for the service level radio (U11)."""
    return f"{round(level * 100)}%"


def model_caption(model: ModelConfig) -> str:
    """Provider and free-tier limits of the chosen model (C3). Never the key or its name."""
    parts = [model.provider or model.label]
    if model.free_tier_limits:
        parts.append(f"Free tier: {model.free_tier_limits}")
    if model.limits_checked:
        parts.append(f"checked {model.limits_checked}")
    return " · ".join(parts)


def order_table(policy: dict) -> pd.DataFrame:
    """U9: the items inventory_policy says to reorder, as it returned them. Nothing is computed.

    Rows start unchecked, because checking a row and clicking the button is the approval (U12).
    Items with a short history are marked ⚠.
    """
    rows = [
        {
            "Create": False,
            "⚠": "⚠" if item.get("low_confidence") else "",
            "SKU": item["sku"],
            "Name": item.get("name", ""),
            "On hand": item.get("on_hand"),
            "On order": item.get("on_order"),
            "ROP": item.get("reorder_point"),
            "Recommended qty": item.get("recommended_qty"),
            "Reason": item.get("reason", ""),
        }
        for item in policy.get("reorder_items") or []
    ]
    return pd.DataFrame(rows, columns=ORDER_COLUMNS)


def create_drafts(table: pd.DataFrame, service_level: float, *, data_dir=None) -> list[dict]:
    """U12: one draft_purchase_request for each checked row, through the same gated registry.

    The click on "Create draft orders" is the approval, so approved=True is passed here only.
    Each result is the tool's own answer (request_id or error) with the row's SKU.
    """
    results = []
    for _, row in table[table["Create"].astype(bool)].iterrows():
        result = call_tool(
            "draft_purchase_request",
            {"sku": row["SKU"], "qty": int(row["Recommended qty"]), "reason": row["Reason"]},
            approved=True,
            data_dir=data_dir,
            code_args={"service_level": service_level},
        )
        results.append({"sku": row["SKU"], **result})
    return results


def stock_chart_data(history: pd.DataFrame, item: dict, days: int = CHART_DAYS) -> pd.DataFrame:
    """U10 chart 1: end-of-day stock with the policy's ROP and safety stock as flat lines.

    history comes from data.load_stock_history; ROP and safety stock are inventory_policy's
    numbers for the chosen service level. On hand + on order is the line the spec asks for.
    """
    recent = history.sort_values("date").tail(days)
    return pd.DataFrame(
        {
            "On hand": recent["on_hand"].to_numpy(),
            "On hand + on order": (recent["on_hand"] + recent["on_order"]).to_numpy(),
            "ROP": item["reorder_point"],
            "Safety stock": item["safety_stock"],
        },
        index=pd.DatetimeIndex(recent["date"], name="date"),
    )


def demand_chart_data(demand: pd.DataFrame, sku: str, days: int = CHART_DAYS) -> pd.DataFrame:
    """U10 chart 2: daily demand of one item from demand.csv, last `days` days."""
    rows = demand[demand["sku"] == sku].sort_values("date").tail(days)
    return pd.DataFrame(
        {"Daily demand": rows["qty"].to_numpy()},
        index=pd.DatetimeIndex(rows["date"], name="date"),
    )
