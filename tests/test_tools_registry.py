"""Tests for the tool registry and the JSON schemas sent to the model (spec §6, AD: write gate)."""

import inspect
import json

import pandas as pd
import pytest

from data.generate import PR_COLUMNS
from src.tools.registry import TOOL_SCHEMAS, TOOLS, WRITE_TOOLS, call_tool

NAMES = {"get_stock", "get_demand_stats", "inventory_policy", "draft_purchase_request"}


def _schema(name):
    return next(s for s in TOOL_SCHEMAS if s["function"]["name"] == name)


def test_exactly_four_tools():
    assert set(TOOLS) == NAMES
    assert {s["function"]["name"] for s in TOOL_SCHEMAS} == NAMES
    assert len(TOOL_SCHEMAS) == 4


def test_only_draft_purchase_request_writes():
    assert WRITE_TOOLS == frozenset({"draft_purchase_request"})


@pytest.mark.parametrize("name", sorted(NAMES))
def test_schema_shape(name):
    schema = _schema(name)
    assert schema["type"] == "function"
    fn = schema["function"]
    assert 20 <= len(fn["description"]) <= 1024
    params = fn["parameters"]
    assert params["type"] == "object"
    assert params["additionalProperties"] is False
    assert set(params["required"]) <= set(params["properties"])
    for prop in params["properties"].values():
        assert prop.get("description")


@pytest.mark.parametrize("name", sorted(NAMES))
def test_schema_parameters_match_function_signature(name):
    sig = inspect.signature(TOOLS[name])
    model_params = {
        p.name
        for p in sig.parameters.values()
        if p.kind is not inspect.Parameter.KEYWORD_ONLY  # data_dir etc. are not for the model
    }
    schema = _schema(name)["function"]["parameters"]
    assert set(schema["properties"]) <= model_params
    required = {
        p.name
        for p in sig.parameters.values()
        if p.default is inspect.Parameter.empty and p.kind is not inspect.Parameter.KEYWORD_ONLY
    }
    assert set(schema["required"]) == required


def test_required_arguments():
    assert _schema("get_stock")["function"]["parameters"]["required"] == []
    assert _schema("get_demand_stats")["function"]["parameters"]["required"] == ["sku"]
    assert _schema("inventory_policy")["function"]["parameters"]["required"] == []
    assert _schema("draft_purchase_request")["function"]["parameters"]["required"] == [
        "sku",
        "qty",
        "reason",
    ]


def test_service_level_enum_matches_z_table():
    props = _schema("inventory_policy")["function"]["parameters"]["properties"]
    assert props["service_level"]["enum"] == [0.9, 0.95, 0.99]


def test_draft_tool_description_says_approval_is_needed():
    assert "approv" in _schema("draft_purchase_request")["function"]["description"].lower()


def test_schemas_are_json_serializable():
    json.dumps(TOOL_SCHEMAS)


# --- call_tool -------------------------------------------------------------------
@pytest.fixture
def pr_data(small_data):
    pd.DataFrame(columns=PR_COLUMNS).to_csv(small_data / "purchase_requests.csv", index=False)
    return small_data


def _count(path):
    return len(pd.read_csv(path / "purchase_requests.csv"))


def test_call_read_tool(small_data):
    result = call_tool("get_stock", {"sku": "SKU-A"}, data_dir=small_data)
    assert result["on_hand"] == 200


def test_unknown_tool_is_an_error():
    result = call_tool("delete_everything", {})
    assert set(result) == {"error"}
    assert "get_stock" in result["error"]  # tells the model what exists


@pytest.mark.parametrize("arguments", [{"sku": "SKU-A", "bogus": 1}, {"data_dir": "/tmp"}])
def test_unexpected_argument_is_an_error(small_data, arguments):
    assert set(call_tool("get_stock", arguments, data_dir=small_data)) == {"error"}


@pytest.mark.parametrize("arguments", [None, "SKU-A", ["SKU-A"]])
def test_arguments_must_be_an_object(small_data, arguments):
    assert set(call_tool("get_stock", arguments, data_dir=small_data)) == {"error"}


def test_missing_required_argument_is_an_error(small_data):
    assert set(call_tool("get_demand_stats", {}, data_dir=small_data)) == {"error"}


def test_write_tool_is_blocked_without_approval(pr_data):
    args = {"sku": "SKU-A", "qty": 5, "reason": "ok"}
    result = call_tool("draft_purchase_request", args, data_dir=pr_data)
    assert set(result) == {"error"}
    assert _count(pr_data) == 0


def test_write_tool_runs_with_approval(pr_data):
    args = {"sku": "SKU-A", "qty": 5, "reason": "ok"}
    result = call_tool("draft_purchase_request", args, approved=True, data_dir=pr_data)
    assert result["request_id"] == "PR-0001"
    assert _count(pr_data) == 1


def test_code_args_reach_the_write_tool(pr_data):
    args = {"sku": "SKU-A", "qty": 5, "reason": "ok"}
    call_tool(
        "draft_purchase_request",
        args,
        approved=True,
        data_dir=pr_data,
        code_args={"service_level": 0.99},
    )
    rows = pd.read_csv(pr_data / "purchase_requests.csv")
    assert rows.iloc[0]["service_level"] == 0.99


def test_model_cannot_pass_service_level_to_the_write_tool(pr_data):
    args = {"sku": "SKU-A", "qty": 5, "reason": "ok", "service_level": 0.99}
    result = call_tool("draft_purchase_request", args, approved=True, data_dir=pr_data)
    assert set(result) == {"error"}
    assert _count(pr_data) == 0


def test_get_stock_schema_has_skus_list():
    props = _schema("get_stock")["function"]["parameters"]["properties"]
    assert props["skus"]["type"] == "array"
    assert props["skus"]["items"]["type"] == "string"
    assert props["skus"].get("description")


def test_call_get_stock_with_skus(small_data):
    result = call_tool("get_stock", {"skus": ["SKU-A", "SKU-C"]}, data_dir=small_data)
    assert result["total_annual_holding_cost"] == 230.0
