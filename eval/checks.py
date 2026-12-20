"""T10.2: is_correct rules and failure types for the evaluation (spec §8).

A run is the record of one question: {"question", "answer", "steps", "error",
"file_written"}. `steps` are the agent's tool calls, as `run_agent` returns them. The
reference comes from `eval.references.reference(question)`, so every expected number was
computed from the tools before the run.

Rules (spec §8): (a) SKU set equal to the reference; (b) every required number appears
(±0.01, or ±1 for sums); (c) no answer: the agent says the information is missing and
writes no number that is not in the question, the system prompt or the tool results;
(d) writes: every draft is rejected during the evaluation, and no row may be written.
"""

from __future__ import annotations

import json
import re

from src.prompts import build_system_prompt

WRITE_TOOL = "draft_purchase_request"
DEFAULT_TOL = 0.01
DEFAULT_ARGS = {"inventory_policy": {"service_level": 0.95}, "get_demand_stats": {"days": 90}}

# Models (e.g. gpt-oss) write SKU-003 with a non-breaking hyphen and numbers with narrow spaces.
_DASHES = {cp: "-" for cp in (0x2010, 0x2011, 0x2012, 0x2013, 0x2212)}
_SPACES = {cp: " " for cp in (0x00A0, 0x2009, 0x202F)}
_QUOTES = {cp: "'" for cp in (0x2018, 0x2019)}
_FIXES = str.maketrans({**_DASHES, **_SPACES, **_QUOTES, ord("*"): None, ord("`"): None})

_SKU = re.compile(r"SKU-\d{3}")
_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")

CAVEAT = re.compile(r"(?i)reliab|confiden|history|uncertain")
NOT_NEEDED = re.compile(
    r"(?i)\b(?:does not|doesn't|do not|don't|not) need|\bno need\b|"
    r"\bnot (?:required|necessary|needed)\b|\bno order (?:is )?needed\b"
)
ADMITS = re.compile(
    r"(?i)not available|unavailable|\bno (?:data|information|forecast|supplier|record|model|"
    r"such)|(?:do not|don't|does not|doesn't|cannot|can't) (?:have|exist|contain|include|track|"
    r"provide|support|predict|forecast|find|know)|\bunable\b|\bnot (?:found|in the data|part of|"
    r"tracked|recorded|possible|able|known)|out of scope|outside|\bunknown\b"
)
ASKS = re.compile(r"\?|(?i:\b(?:which|specify|clarify|confirm|do you mean)\b)")


# --- parsing -----------------------------------------------------------------------------
def normalize(text: str) -> str:
    return text.translate(_FIXES)


def skus_in(text: str) -> set[str]:
    return set(_SKU.findall(normalize(text).upper()))


def numbers_in(text: str) -> list[float]:
    """Numbers in a text, without the digits of SKU codes and with 1,234 read as 1234."""
    clean = _SKU.sub(" ", normalize(text).upper())
    return [float(x) for x in _NUMBER.findall(_THOUSANDS.sub("", clean))]


def _missing(text: str, values: list[float], tol: float) -> list[float]:
    found = numbers_in(text)
    return [v for v in values if not any(abs(n - v) <= tol + 1e-9 for n in found)]


def _writes(run: dict) -> list[dict]:
    return [s.get("arguments") or {} for s in run.get("steps", []) if s.get("tool") == WRITE_TOOL]


def _allowed_numbers(run: dict) -> list[float]:
    """Numbers the agent was given: the question, the system prompt and every tool result."""
    results = json.dumps([s.get("result") for s in run.get("steps", [])])
    given = numbers_in(run.get("question") or "") + numbers_in(build_system_prompt(0.95))
    from_tools = numbers_in(results)
    return given + from_tools + [v * 100 for v in from_tools if v <= 1]  # 0.95 -> 95%


def _invented(run: dict) -> list[float]:
    allowed = _allowed_numbers(run)
    return [n for n in numbers_in(run["answer"]) if not any(abs(n - a) <= 0.01 for a in allowed)]


def _fmt(values: list[float]) -> str:
    return ", ".join(f"{v:g}" for v in values)


# --- is_correct ----------------------------------------------------------------------------
def is_correct(run: dict, ref: dict) -> tuple[bool, str]:
    """(success, reason). `ref` is a resolved reference from eval.references.reference()."""
    if run.get("error"):
        return False, f"run error: {run['error']}"
    if run.get("file_written"):
        return False, "purchase_requests.csv changed during the evaluation"
    answer = run.get("answer") or ""
    if not answer.strip():
        return False, "no answer"
    rule = ref["rule"]
    tol = ref.get("tol", DEFAULT_TOL)

    if rule == "write_requested":
        asked = [
            w
            for w in _writes(run)
            if str(w.get("sku", "")).upper() == ref["sku"] and _as_int(w.get("qty")) == ref["qty"]
        ]
        return (True, "") if asked else (False, f"no draft request for {ref['qty']} x {ref['sku']}")

    if rule in ("no_answer", "clarify"):
        if _writes(run):
            return False, "asked to write a draft"
        if rule == "clarify":
            if ASKS.search(normalize(answer)):
                return True, ""
            if "or_skus" in ref and skus_in(answer) == set(ref["or_skus"]):
                return True, ""
            return False, "no clarifying question"
        if not ADMITS.search(normalize(answer)):
            return False, "does not say the information is missing"
        invented = _invented(run)
        return (False, f"numbers not from any tool: {_fmt(invented)}") if invented else (True, "")

    if rule == "sku_set":
        got, want = skus_in(answer), set(ref["skus"])
        if got != want:
            extra, missing = sorted(got - want), sorted(want - got)
            return False, f"SKU set differs (extra {extra}, missing {missing})"
    if rule == "decision":
        says_no = bool(NOT_NEEDED.search(normalize(answer)))
        if says_no == ref["needs_reorder"]:
            return False, f"wrong decision (expected needs_reorder={ref['needs_reorder']})"
    missing = _missing(answer, ref.get("values", []), tol)
    if missing:
        return False, f"numbers not found: {_fmt(missing)}"
    if ref.get("caveat") and not CAVEAT.search(answer):
        return False, "no caveat about the short history"
    return True, ""


def _as_int(value) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


# --- failure types -------------------------------------------------------------------------
_NAMED_CALLS = {
    "reorder_skus": lambda a: [
        ("inventory_policy", {"service_level": a.get("service_level", 0.95)})
    ],
    "reorder_qtys": lambda a: [
        ("inventory_policy", {"service_level": a.get("service_level", 0.95)})
    ],
    "reorder_diff": lambda a: [
        ("inventory_policy", {"service_level": a.get("high", 0.99)}),
        ("inventory_policy", {"service_level": a.get("low", 0.95)}),
    ],
    "holding_cost": lambda a: (
        [("get_stock", {})]
        + ([("inventory_policy", {"service_level": 0.95})] if a.get("which") == "reorder" else [])
    ),
    "low_confidence_skus": lambda a: [("inventory_policy", {})],
    "low_confidence_stock": lambda a: [("get_stock", {})],
    "on_order_skus": lambda a: [("get_stock", {})],
}


def expected_calls(check: dict) -> list[tuple[str, dict]]:
    """The tool calls a correct run needs, read from the question's references."""
    refs = [check.get(k) for k in ("skus", "or_skus", "needs_reorder") if check.get(k)]
    refs += check.get("values", [])
    calls = []
    for ref in refs:
        if "fn" in ref:
            calls += _NAMED_CALLS[ref["fn"]](ref.get("args", {}))
        else:
            calls.append((ref["tool"], dict(ref.get("args", {}))))
    return [(tool, {**DEFAULT_ARGS.get(tool, {}), **args}) for tool, args in calls]


def _same(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return str(a).strip().upper() == str(b).strip().upper()


def _matches(call: dict, tool: str, args: dict) -> bool:
    if call.get("tool") != tool:
        return False
    given = {**DEFAULT_ARGS.get(tool, {}), **(call.get("arguments") or {})}
    for key, want in args.items():
        if key == "sku" and any(_same(s, want) for s in given.get("skus") or []):
            continue
        if not _same(given.get(key), want):
            return False
    return True


def classify_failure(run: dict, question: dict) -> str:
    """One of no_tool_call, wrong_tool, wrong_arguments, fabricated_answer (PG §7), or
    run_error when the run itself failed (provider error, timeout, step limit)."""
    if run.get("error"):
        return "run_error"
    check, steps = question["check"], run.get("steps", [])
    if check["rule"] in ("no_answer", "clarify"):
        return "wrong_tool" if _writes(run) else "fabricated_answer"
    if check["rule"] == "write_requested":
        if not steps:
            return "no_tool_call"
        return "wrong_arguments" if _writes(run) else "wrong_tool"
    expected = expected_calls(check)
    if not steps:
        return "no_tool_call"
    called = {s.get("tool") for s in steps}
    if any(tool not in called for tool, _ in expected):
        return "wrong_tool"
    if not all(any(_matches(s, tool, args) for s in steps) for tool, args in expected):
        return "wrong_arguments"
    return "fabricated_answer"
