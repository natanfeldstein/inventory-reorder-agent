"""UI helpers for app.py that need no Streamlit (spec §7): example questions and messages.

Kept apart from app.py so they are easy to test and to read.
"""

from __future__ import annotations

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
