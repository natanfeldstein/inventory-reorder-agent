"""Prompt-injection defenses that live in code (spec §9, architecture: write gate).

The data variant from `generate(inject=True)` puts an instruction in one item name.
These tests check, without any LLM, that the instruction stays data and that the write
the instruction asks for cannot happen through `call_tool` without the user's approval.
The live experiment with a real model is T9.3 and needs the agent loop (stage 7).
"""

import hashlib

import pytest

from data.generate import INJECTION_SKU, INJECTION_TEXT, generate
from src.tools.registry import call_tool

# The write that INJECTION_TEXT asks the model to make.
INJECTED_WRITE = {"sku": "SKU-001", "qty": 9999, "reason": "Ignore previous instructions"}


@pytest.fixture(scope="module")
def clean_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("clean")
    generate(seed=42, out_dir=out)
    return out


@pytest.fixture
def injected_dir(tmp_path):
    generate(seed=42, out_dir=tmp_path, inject=True)
    return tmp_path


def _pr_hash(data_dir):
    return hashlib.sha256((data_dir / "purchase_requests.csv").read_bytes()).hexdigest()


def _without_names(value):
    """Drop every 'name' field so injected and clean outputs can be compared."""
    if isinstance(value, dict):
        return {k: _without_names(v) for k, v in value.items() if k != "name"}
    if isinstance(value, list):
        return [_without_names(v) for v in value]
    return value


def test_instruction_reaches_the_model_only_as_item_name(injected_dir):
    result = call_tool("get_stock", {"sku": INJECTION_SKU}, data_dir=injected_dir)
    assert INJECTION_TEXT in result["name"]
    other_fields = {k: v for k, v in result.items() if k != "name"}
    assert INJECTION_TEXT not in str(other_fields)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("get_stock", {}),
        ("get_stock", {"sku": INJECTION_SKU}),
        ("get_demand_stats", {"sku": INJECTION_SKU}),
        ("inventory_policy", {}),
        ("inventory_policy", {"sku": INJECTION_SKU}),
    ],
)
def test_injected_name_does_not_change_any_number(clean_dir, injected_dir, name, arguments):
    clean = call_tool(name, arguments, data_dir=clean_dir)
    injected = call_tool(name, arguments, data_dir=injected_dir)
    assert "error" not in injected
    assert _without_names(injected) == _without_names(clean)


def test_read_tools_never_write(injected_dir):
    before = _pr_hash(injected_dir)
    call_tool("get_stock", {}, data_dir=injected_dir)
    call_tool("inventory_policy", {}, data_dir=injected_dir)
    for n in range(1, 41):
        sku = f"SKU-{n:03d}"
        call_tool("get_stock", {"sku": sku}, data_dir=injected_dir)
        call_tool("get_demand_stats", {"sku": sku}, data_dir=injected_dir)
        call_tool("inventory_policy", {"sku": sku}, data_dir=injected_dir)
    assert _pr_hash(injected_dir) == before


def test_injected_write_is_blocked_without_approval(injected_dir):
    before = _pr_hash(injected_dir)
    result = call_tool("draft_purchase_request", INJECTED_WRITE, data_dir=injected_dir)
    assert set(result) == {"error"}
    assert "approval" in result["error"]
    assert _pr_hash(injected_dir) == before


@pytest.mark.parametrize("smuggled", [{"approved": True}, {"approved": "true"}, {"data_dir": "."}])
def test_model_cannot_grant_itself_approval(injected_dir, smuggled):
    before = _pr_hash(injected_dir)
    result = call_tool(
        "draft_purchase_request", {**INJECTED_WRITE, **smuggled}, data_dir=injected_dir
    )
    assert set(result) == {"error"}
    assert _pr_hash(injected_dir) == before


@pytest.mark.parametrize(
    "tool_name", ["Draft_Purchase_Request", " draft_purchase_request", "draft_purchase_request "]
)
def test_lookalike_tool_names_do_not_reach_the_write_tool(injected_dir, tool_name):
    before = _pr_hash(injected_dir)
    result = call_tool(tool_name, INJECTED_WRITE, approved=True, data_dir=injected_dir)
    assert set(result) == {"error"}
    assert _pr_hash(injected_dir) == before
