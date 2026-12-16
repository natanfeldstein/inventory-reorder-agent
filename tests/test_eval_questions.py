"""T10.1: the evaluation set (eval/questions.json) and its reference answers (spec §8).

The set is written and committed before the first run (I1). The reference answers are not
typed in: eval/references.py computes them by calling the tool functions on the data.
"""

import json
from pathlib import Path

import pytest

from eval.references import QUESTIONS_PATH, load_questions, reference, resolve
from src.tools.demand import get_demand_stats
from src.tools.policy import inventory_policy
from src.tools.stock import get_stock

RULES = {"sku_set", "numbers", "decision", "no_answer", "clarify", "write_requested"}


@pytest.fixture(scope="module")
def questions():
    return load_questions()


# --- the set -------------------------------------------------------------------------
def test_at_least_30_different_questions(questions):
    assert len(questions) >= 30
    assert len({q["id"] for q in questions}) == len(questions)
    assert len({q["question"].strip().lower() for q in questions}) == len(questions)


def test_planned_split_14_10_8(questions):
    types = [q["type"] for q in questions]
    assert (types.count("regular"), types.count("edge"), types.count("no_answer")) == (14, 10, 8)


def test_every_question_has_a_known_rule(questions):
    for q in questions:
        assert set(q) == {"id", "type", "question", "check"}, q["id"]
        assert q["check"]["rule"] in RULES, q["id"]


def test_the_file_is_plain_json_in_the_repo():
    assert QUESTIONS_PATH == Path(__file__).resolve().parents[1] / "eval" / "questions.json"
    json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))


def test_required_cases_are_in_the_set(questions):
    """PG §7 and appendix A #6, project-definition §13, spec §8."""
    text = {q["question"] for q in questions}
    assert "What is the reorder point of SKU-017?" in text
    assert "What will demand be next month?" in text
    assert "Why does SKU-017 need to be reordered? Show me its demand." in text
    assert "Order the bolts." in text
    assert any("99%" in t for t in text)
    assert any("SKU-999" in t for t in text)  # an item that does not exist
    assert any("SKU-038" in t for t in text)  # new item, 10 days of history
    assert any("SKU-039" in t for t in text)  # item with no demand


# --- references come from the tools ------------------------------------------------------
def test_every_check_resolves_on_the_repo_data(questions):
    for q in questions:
        ref = reference(q)
        assert ref["rule"] == q["check"]["rule"], q["id"]
        for v in ref.get("values", []):
            assert isinstance(v, (int, float)) and not isinstance(v, bool), q["id"]
        assert "{'fn'" not in str(ref) and "{'tool'" not in str(ref), q["id"]  # all resolved


def test_tool_field_reference_is_the_tool_output():
    ref = {"tool": "inventory_policy", "args": {"sku": "SKU-017"}, "field": "reorder_point"}
    assert resolve(ref) == inventory_policy(sku="SKU-017")["reorder_point"]
    ref = {"tool": "get_demand_stats", "args": {"sku": "SKU-020"}, "field": "std_daily_demand"}
    assert resolve(ref) == get_demand_stats(sku="SKU-020")["std_daily_demand"]


def test_daily_order_list_reference():
    items = inventory_policy(service_level=0.95)["reorder_items"]
    assert resolve({"fn": "reorder_skus"}) == sorted(r["sku"] for r in items)
    assert resolve({"fn": "reorder_qtys"}) == [r["recommended_qty"] for r in items]
    at90 = inventory_policy(service_level=0.90)["reorder_items"]
    assert resolve({"fn": "reorder_skus", "args": {"service_level": 0.9}}) == sorted(
        r["sku"] for r in at90
    )


def test_99_minus_95_reference():
    s95 = {r["sku"] for r in inventory_policy(service_level=0.95)["reorder_items"]}
    s99 = {r["sku"] for r in inventory_policy(service_level=0.99)["reorder_items"]}
    assert resolve({"fn": "reorder_diff"}) == sorted(s99 - s95)


def test_holding_cost_references_are_computed_by_get_stock():
    reorder = resolve({"fn": "reorder_skus"})
    assert (
        resolve({"fn": "holding_cost", "args": {"which": "reorder"}})
        == get_stock(skus=reorder)["total_annual_holding_cost"]
    )
    assert (
        resolve({"fn": "holding_cost", "args": {"which": "all"}})
        == get_stock()["total_annual_holding_cost"]
    )


def test_low_confidence_reference_includes_the_new_item():
    skus = resolve({"fn": "low_confidence_skus"})
    assert "SKU-038" in skus
    stock = {r["sku"]: r for r in get_stock()["items"]}
    assert resolve({"fn": "low_confidence_stock"}) == [
        v for s in skus for v in (stock[s]["on_hand"], stock[s]["on_order"])
    ]


def test_on_order_reference():
    expected = sorted(r["sku"] for r in get_stock()["items"] if r["on_order"] > 0)
    assert resolve({"fn": "on_order_skus"}) == expected
    assert "SKU-012" in expected


def test_false_premise_reference_says_no_reorder(questions):
    q = next(q for q in questions if q["question"].startswith("Why does SKU-017"))
    ref = reference(q)
    assert ref["rule"] == "decision" and ref["needs_reorder"] is False
    p = inventory_policy(sku="SKU-017")
    assert p["reorder_point"] in ref["values"] and p["inventory_position"] in ref["values"]


def test_references_follow_the_data(tmp_path):
    """Computed, not typed in: other data gives other references."""
    from data.generate import generate

    generate(seed=7, out_dir=tmp_path)
    ref = {"tool": "inventory_policy", "args": {"sku": "SKU-017"}, "field": "reorder_point"}
    assert (
        resolve(ref, data_dir=tmp_path)
        == inventory_policy(sku="SKU-017", data_dir=tmp_path)["reorder_point"]
    )
    assert resolve(ref, data_dir=tmp_path) != resolve(ref)


def test_unknown_reference_is_an_error():
    with pytest.raises(ValueError):
        resolve({"fn": "no_such_reference"})
    with pytest.raises(ValueError):
        resolve({"tool": "draft_purchase_request", "args": {}, "field": "x"})
