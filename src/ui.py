"""UI helpers for app.py that need no Streamlit (spec §7): examples, messages, steps, tables.

Kept apart from app.py so they are easy to test and to read.
"""

from __future__ import annotations

import json

import pandas as pd

from src.agent import ERROR_MESSAGES

# U2: 4 example buttons = Q1, Q2, Q3, Q5 from project-definition §12.
EXAMPLE_QUESTIONS = (
    "What should I order today, and create draft orders for them.",
    "Why does SKU-020 need to be reordered? Show me its demand.",
    "How much does it cost per year to hold the stock of the items we need to reorder?",
    "Which items don't have enough history for a reliable estimate, "
    "and how much stock do they have?",
)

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
