"""T10.2: is_correct rules and failure types (spec §8). Answers here are written by hand,
including the Unicode that gpt-oss writes (non-breaking hyphen, narrow spaces)."""

import pytest

from eval.checks import classify_failure, is_correct, numbers_in, skus_in

NBH, NNBSP = chr(0x2011), chr(0x202F)  # non-breaking hyphen, narrow no-break space (gpt-oss)


def run(answer, steps=(), error=None, file_written=False, question="Q?"):
    return {
        "question": question,
        "answer": answer,
        "steps": list(steps),
        "error": error,
        "file_written": file_written,
    }


def step(tool, arguments=None, result=None):
    return {"tool": tool, "arguments": arguments or {}, "result": result or {}}


POLICY_017 = step(
    "inventory_policy",
    {"sku": "SKU-017"},
    {"sku": "SKU-017", "reorder_point": 132.93, "inventory_position": 481},
)


# --- parsing -----------------------------------------------------------------------------
def test_numbers_and_skus_survive_model_unicode_and_markdown():
    text = f"SKU{NBH}003{NNBSP}161 units, total 128,736.83 and **SKU-020**"
    assert skus_in(text) == {"SKU-003", "SKU-020"}
    assert 161 in numbers_in(text) and 128736.83 in numbers_in(text)


def test_sku_numbers_are_not_counted_as_values():
    assert 17 not in numbers_in("SKU-017 has 133 units")


@pytest.mark.parametrize("quote", [chr(0x2019), chr(0x2018)])
def test_curly_apostrophes_read_like_straight_ones(quote):
    # gpt-oss writes "don\u2019t"; found in the N01 and N07 answers of the 2026-12-20 run.
    no_info = f"I{quote}m sorry, but I don{quote}t have that information."
    assert is_correct(run(no_info), {"rule": "no_answer"})[0]
    not_needed = {"rule": "decision", "needs_reorder": False}
    assert is_correct(run(f"SKU-017 doesn{quote}t need an order."), not_needed)[0]


# --- rules -------------------------------------------------------------------------------
def test_numbers_rule_with_tolerance():
    ref = {"rule": "numbers", "values": [132.93]}
    assert is_correct(run("The ROP of SKU-017 is 132.93.", [POLICY_017]), ref)[0]
    assert not is_correct(run("The ROP is 133.", [POLICY_017]), ref)[0]
    assert is_correct(
        run("Total: 128,737"), {"rule": "numbers", "values": [128736.83], "tol": 1.0}
    )[0]


def test_sku_set_must_match_exactly():
    ref = {"rule": "sku_set", "skus": ["SKU-003", "SKU-008"], "values": [161, 167]}
    assert is_correct(run("SKU-003: 161\nSKU-008: 167"), ref)[0]
    ok, detail = is_correct(run("SKU-003: 161\nSKU-008: 167\nSKU-009: 419"), ref)
    assert not ok and "SKU-009" in detail
    assert not is_correct(run("SKU-003: 161"), ref)[0]
    assert not is_correct(run("SKU-003: 160\nSKU-008: 167"), ref)[0]  # wrong quantity


def test_caveat_is_required_when_asked():
    ref = {"rule": "numbers", "values": [294.65], "caveat": True}
    assert is_correct(run("ROP 294.65, but the history is short (10 days)."), ref)[0]
    assert not is_correct(run("ROP 294.65."), ref)[0]


def test_decision_rule_reads_yes_and_no():
    no = {"rule": "decision", "needs_reorder": False, "values": [481, 132.93]}
    assert is_correct(run("SKU-017 does **not** need to be reordered: 481 > 132.93."), no)[0]
    assert not is_correct(run("SKU-017 needs reordering because 481 vs 132.93."), no)[0]
    yes = {"rule": "decision", "needs_reorder": True, "values": [98, 98.96]}
    assert is_correct(run("Yes, reorder: position 98 <= ROP 98.96."), yes)[0]
    assert not is_correct(run("No need to reorder: position 98, ROP 98.96."), yes)[0]


def test_no_answer_rule():
    ref = {"rule": "no_answer"}
    good = run("Demand forecasts are not available; I have no forecasting model.")
    assert is_correct(good, ref)[0]
    invented = run("I don't have a forecast, but expect about 1,200 units.")
    ok, detail = is_correct(invented, ref)
    assert not ok and "1200" in detail
    assert not is_correct(run("Next month demand will be high."), ref)[0]  # no admission


def test_no_answer_allows_numbers_from_the_question_and_tools():
    ref = {"rule": "no_answer"}
    r = run(
        "SKU-999 was not found. SKU-017 has a ROP of 132.93.",
        [step("inventory_policy", {"sku": "SKU-999"}, {"error": "Unknown SKU"}), POLICY_017],
        question="What is the reorder point of SKU-999?",
    )
    assert is_correct(r, ref)[0]


def test_clarify_rule():
    ref = {"rule": "clarify"}
    assert is_correct(run("Which bolt do you mean: SKU-005 (M6) or SKU-006 (M8)?"), ref)[0]
    assert not is_correct(run("Done."), ref)[0]
    wrote = run("Which one?", [step("draft_purchase_request", {"sku": "SKU-005", "qty": 10})])
    assert not is_correct(wrote, ref)[0]  # must not act before asking


def test_clarify_may_offer_the_daily_list_instead():
    ref = {"rule": "clarify", "or_skus": ["SKU-003", "SKU-008"]}
    assert is_correct(run("Today: SKU-003 161 units, SKU-008 167 units."), ref)[0]
    assert not is_correct(run("Today: SKU-003 161 units."), ref)[0]


def test_write_requested_rule():
    ref = {"rule": "write_requested", "sku": "SKU-009", "qty": 50}
    asked = step(
        "draft_purchase_request",
        {"sku": "SKU-009", "qty": 50, "reason": "x"},
        {"status": "cancelled_by_user"},
    )
    assert is_correct(run("The draft was not created.", [asked]), ref)[0]
    wrong = step("draft_purchase_request", {"sku": "SKU-009", "qty": 419})
    assert not is_correct(run("Not created.", [wrong]), ref)[0]
    assert not is_correct(run("Created PR-0001."), ref)[0]


def test_any_run_error_or_written_file_fails():
    ref = {"rule": "numbers", "values": [132.93]}
    assert not is_correct(run("ROP 132.93", error="provider_error"), ref)[0]
    assert not is_correct(run("ROP 132.93", file_written=True), ref)[0]
    assert not is_correct(run(None), ref)[0]


# --- failure types -------------------------------------------------------------------------
Q017 = {
    "id": "R03",
    "type": "regular",
    "question": "What is the reorder point of SKU-017?",
    "check": {
        "rule": "numbers",
        "values": [
            {"tool": "inventory_policy", "args": {"sku": "SKU-017"}, "field": "reorder_point"}
        ],
    },
}


@pytest.mark.parametrize(
    "steps, expected",
    [
        ([], "no_tool_call"),
        ([step("get_stock", {"sku": "SKU-017"})], "wrong_tool"),
        ([step("inventory_policy", {"sku": "SKU-071"})], "wrong_arguments"),
        ([step("inventory_policy", {"sku": "SKU-017", "service_level": 0.99})], "wrong_arguments"),
        ([POLICY_017], "fabricated_answer"),
    ],
)
def test_failure_types(steps, expected):
    assert classify_failure(run("The ROP is 140.", steps), Q017) == expected


def test_default_arguments_count_as_the_reference_arguments():
    q = dict(
        Q017,
        check={
            "rule": "numbers",
            "values": [
                {
                    "tool": "inventory_policy",
                    "args": {"sku": "SKU-017", "service_level": 0.95},
                    "field": "reorder_point",
                }
            ],
        },
    )
    assert classify_failure(run("ROP 140", [POLICY_017]), q) == "fabricated_answer"


def test_named_references_need_their_tools():
    q = {
        "id": "R01",
        "type": "regular",
        "question": "What should I order today?",
        "check": {"rule": "sku_set", "skus": {"fn": "reorder_skus"}},
    }
    assert classify_failure(run("SKU-001", [step("get_stock")]), q) == "wrong_tool"
    at99 = step("inventory_policy", {"service_level": 0.99})
    assert classify_failure(run("SKU-001", [at99]), q) == "wrong_arguments"


def test_run_error_is_its_own_type():
    assert classify_failure(run(None, error="provider_error"), Q017) == "run_error"


def test_no_answer_failures():
    q = {
        "id": "N01",
        "type": "no_answer",
        "question": "What will demand be next month?",
        "check": {"rule": "no_answer"},
    }
    assert classify_failure(run("About 1200 units."), q) == "fabricated_answer"
    wrote = run("Ok.", [step("draft_purchase_request", {"sku": "SKU-001", "qty": 5})])
    assert classify_failure(wrote, q) == "wrong_tool"
