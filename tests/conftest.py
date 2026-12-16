"""Shared fixtures: tiny, hand-written CSV files so expected values are known exactly."""

import copy
import json
from types import SimpleNamespace

import httpx2
import openai
import pandas as pd
import pytest
from openai.types.chat import (
    ChatCompletion,
    ChatCompletionMessage,
    ChatCompletionMessageToolCall,
)
from openai.types.chat.chat_completion_message_function_tool_call import Function

ITEM_COLUMNS = ["sku", "name", "unit_cost", "order_cost", "holding_rate", "lead_time_days"]


def write_items_and_stock(path, rows):
    """rows: (sku, name, unit_cost, holding_rate, on_hand, on_order)."""
    path.mkdir(parents=True, exist_ok=True)
    items = pd.DataFrame(
        [(sku, name, cost, 50.0, rate, 9) for sku, name, cost, rate, _, _ in rows],
        columns=ITEM_COLUMNS,
    )
    stock = pd.DataFrame(
        [(sku, on_hand, on_order) for sku, _, _, _, on_hand, on_order in rows],
        columns=["sku", "on_hand", "on_order"],
    )
    items.to_csv(path / "items.csv", index=False)
    stock.to_csv(path / "stock.csv", index=False)
    return path


@pytest.fixture
def small_data(tmp_path):
    """Three items with values from spec §2: SKU-A on_hand 200, unit_cost 4, rate 0.25."""
    return write_items_and_stock(
        tmp_path / "data",
        [
            ("SKU-A", "Item A", 4.0, 0.25, 200, 0),
            ("SKU-B", "Item B", 10.0, 0.20, 0, 30),
            ("SKU-C", "Item C", 2.5, 0.30, 40, 0),
        ],
    )


def write_demand(path, rows):
    """rows: (date 'YYYY-MM-DD', sku, qty)."""
    path.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=["date", "sku", "qty"]).to_csv(path / "demand.csv", index=False)
    return path


def days_ending(end, n):
    """The n consecutive ISO dates that end on `end`."""
    return [d.strftime("%Y-%m-%d") for d in pd.date_range(end=end, periods=n, freq="D")]


@pytest.fixture
def demand_data(tmp_path):
    """Demand fixture for spec §3; every series ends on 2026-11-30 unless stated.

    SKU-A: 5 days, qty 8, 10, 12, 10, 10      -> mean 10.0, std 1.41 (ddof=1)
    SKU-B: 30 days of qty 4                    -> boundary: not low confidence
    SKU-C: 29 days of qty 4                    -> boundary: low confidence
    SKU-D: 3 days, 100 days before the end     -> nothing inside a 90-day window
    """
    path = write_items_and_stock(
        tmp_path / "data",
        [
            ("SKU-A", "Item A", 4.0, 0.25, 200, 0),
            ("SKU-B", "Item B", 10.0, 0.20, 0, 30),
            ("SKU-C", "Item C", 2.5, 0.30, 40, 0),
            ("SKU-D", "Item D", 1.0, 0.20, 5, 0),
        ],
    )
    a_qty = [8, 10, 12, 10, 10]
    rows = [(d, "SKU-A", q) for d, q in zip(days_ending("2026-11-30", 5), a_qty, strict=True)]
    rows += [(d, "SKU-B", 4) for d in days_ending("2026-11-30", 30)]
    rows += [(d, "SKU-C", 4) for d in days_ending("2026-11-30", 29)]
    rows += [(d, "SKU-D", 7) for d in days_ending("2026-08-22", 3)]
    return write_demand(path, rows)


# ---------- stub LLM client for agent-loop tests (spec §6; no real provider) ----------


class StubLLM:
    """Plays a fixed script of replies. Each entry is a ChatCompletion or an exception to raise.

    Records a deep copy of every request's kwargs in .requests (spy), so tests can check
    exactly what was sent. Mimics client.chat.completions.create of the openai SDK.
    """

    def __init__(self, script, repeat_last=False):
        self.script = list(script)
        self.repeat_last = repeat_last
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        if not self.script:
            raise AssertionError("StubLLM script is exhausted")
        item = (
            self.script[0] if (self.repeat_last and len(self.script) == 1) else self.script.pop(0)
        )
        if isinstance(item, BaseException):
            raise item
        return item


def reply_text(text):
    """A model reply with a final answer and no tool calls."""
    return _completion(ChatCompletionMessage(role="assistant", content=text))


def reply_tools(*calls):
    """A model reply that asks for tools. calls: (id, name, arguments as dict or raw str)."""
    tool_calls = [
        ChatCompletionMessageToolCall(
            id=call_id,
            type="function",
            function=Function(
                name=name, arguments=args if isinstance(args, str) else json.dumps(args)
            ),
        )
        for call_id, name, args in calls
    ]
    return _completion(ChatCompletionMessage(role="assistant", content=None, tool_calls=tool_calls))


def _completion(message):
    return ChatCompletion(
        id="stub",
        choices=[{"index": 0, "finish_reason": "stop", "message": message}],
        created=0,
        model="stub-model",
        object="chat.completion",
    )


_REQUEST = httpx2.Request("POST", "https://stub.invalid/v1/chat/completions")


def rate_limit_error():
    return openai.RateLimitError(
        "429 Too Many Requests", response=httpx2.Response(429, request=_REQUEST), body=None
    )


def server_error():
    return openai.InternalServerError(
        "500 Internal error", response=httpx2.Response(500, request=_REQUEST), body=None
    )


def timeout_error():
    return openai.APITimeoutError(request=_REQUEST)
