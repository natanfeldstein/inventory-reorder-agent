"""T8.2 helper tests: steps for the expander and tables from tool results (spec §7 U3, U4)."""

import json

import pandas as pd

from src.ui import chat_history, step_json, tables_from_steps

POLICY_STEP = {
    "tool": "inventory_policy",
    "arguments": {"service_level": 0.95},
    "result": {
        "service_level": 0.95,
        "reorder_items": [
            {"sku": "SKU-003", "recommended_qty": 161},
            {"sku": "SKU-008", "recommended_qty": 90},
        ],
        "count": 2,
    },
}
DEMAND_STEP = {
    "tool": "get_demand_stats",
    "arguments": {"sku": "SKU-020", "days": 90},
    "result": {"sku": "SKU-020", "mean_daily_demand": 4.21},
}


def test_list_of_records_becomes_a_table():
    tables = tables_from_steps([POLICY_STEP])
    assert len(tables) == 1
    title, frame = tables[0]
    assert "inventory_policy" in title and "reorder_items" in title
    assert isinstance(frame, pd.DataFrame)
    assert list(frame["sku"]) == ["SKU-003", "SKU-008"]
    assert list(frame["recommended_qty"]) == [161, 90]


def test_result_without_a_list_gives_no_table():
    assert tables_from_steps([DEMAND_STEP]) == []


def test_empty_list_and_error_results_give_no_table():
    steps = [
        {"tool": "get_stock", "arguments": {}, "result": {"items": [], "count": 0}},
        {"tool": "get_stock", "arguments": {}, "result": {"error": "unknown sku"}},
    ]
    assert tables_from_steps(steps) == []


def test_one_table_per_list_in_order():
    stock = {
        "tool": "get_stock",
        "arguments": {"skus": ["SKU-001"]},
        "result": {"items": [{"sku": "SKU-001", "on_hand": 465}], "count": 1},
    }
    titles = [t for t, _ in tables_from_steps([POLICY_STEP, DEMAND_STEP, stock])]
    assert len(titles) == 2
    assert "inventory_policy" in titles[0] and "get_stock" in titles[1]


def test_step_json_is_readable_and_exact():
    text = step_json(POLICY_STEP["arguments"])
    assert json.loads(text) == {"service_level": 0.95}
    assert "\n" in step_json(POLICY_STEP["result"])  # indented for reading


def test_chat_history_sends_only_role_and_content():
    messages = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "a", "steps": [POLICY_STEP]},
    ]
    assert chat_history(messages) == [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": "a"},
    ]
    assert messages[1]["steps"] == [POLICY_STEP]  # the original is not changed
