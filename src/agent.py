"""The agent loop: plan -> act -> observe (spec §6, architecture §4-§7).

run_agent sends the system prompt, the chat history and the 4 tool schemas to the model,
runs the read tools it asks for, and feeds each result back, until the model answers in text.
The write tool never runs here: the loop stops with a pending_action, and only
resume_after_decision(state, approved=True) runs it (enforcement in code, not in the prompt).

The loop never computes business numbers and never raises to the caller: every failure is
returned as result["error"] with a code from ERROR_MESSAGES.
"""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from typing import Any

from openai import APIStatusError, OpenAI, RateLimitError

from src.config import get_api_key, get_model, missing_key_message
from src.prompts import build_system_prompt
from src.tools.registry import TOOL_SCHEMAS, WRITE_TOOLS, call_tool

MAX_STEPS = 8  # model requests per question (spec §6.5)
RETRY_WAITS = (2, 4)  # seconds to wait before retry 1 and 2 after a 429 (spec §6.6)
TIMEOUT_SECONDS = 60

ERROR_MESSAGES = {
    "step_limit": "The agent could not finish in 8 steps. Try a more specific question.",
    "rate_limit": "The model provider is rate-limiting requests. "
    "Wait a minute or pick another model.",
    "provider_error": "The model provider failed to respond. Try again or pick another model.",
    "config_error": "The selected model is not configured. Check the API key settings.",
    "no_pending_action": "There is no action waiting for approval.",
}

CANCELLED = {"status": "cancelled_by_user"}


# ---------- public API ----------


def run_agent(
    messages: list[dict],
    model_key: str,
    service_level: float,
    llm_client: Any = None,
    *,
    data_dir: str | Path | None = None,
) -> dict:
    """Answer the last user message. Returns an AgentResult dict (spec §6).

    messages: chat history of {"role": "user" | "assistant", "content": str}; not modified.
    llm_client: an OpenAI-compatible client; None builds one from config/models.json.
    The result also has "state" (for resume_after_decision) and "error_detail".
    """
    state = {
        "model_key": model_key,
        "model": None,
        "service_level": service_level,
        "data_dir": str(data_dir) if data_dir is not None else None,
        "messages": [],
        "steps": [],
        "llm_requests": 0,
        "queue": [],
        "pending": None,
    }
    try:
        state["model"] = get_model(model_key).model
        state["messages"] = [{"role": "system", "content": build_system_prompt(service_level)}]
    except ValueError as exc:
        return _result(state, error="config_error", detail=str(exc))
    state["messages"] += copy.deepcopy(messages)
    client, detail = _client(model_key, llm_client)
    if client is None:
        return _result(state, error="config_error", detail=detail)
    return _loop(state, client)


def resume_after_decision(state: dict, approved: bool, llm_client: Any = None) -> dict:
    """Continue after the user clicked Approve (approved=True) or Cancel (approved=False).

    Approve runs the pending write tool once; Cancel sends {"status": "cancelled_by_user"}
    to the model instead. Either way the loop then continues.
    """
    state = copy.deepcopy(state)
    pending = state.get("pending")
    if not pending:
        return _result(state, error="no_pending_action")
    client, detail = _client(state["model_key"], llm_client)
    if client is None:  # check before the write, so a draft is never left behind unreported
        return _result(state, error="config_error", detail=detail)
    state["pending"] = None
    state["queue"].pop(0)
    if approved:
        result = call_tool(
            pending["tool"],
            pending["arguments"],
            approved=True,
            data_dir=state["data_dir"],
            code_args={"service_level": state["service_level"]},
        )
    else:
        result = dict(CANCELLED)
    _observe(state, pending["tool_call_id"], pending["tool"], pending["arguments"], result)
    return _loop(state, client)


# ---------- the loop ----------


def _loop(state: dict, client: Any) -> dict:
    while True:
        stopped = _run_queue(state)
        if stopped:
            return stopped
        if state["llm_requests"] >= MAX_STEPS:
            return _result(state, error="step_limit")
        reply, error, detail = _request(state, client)
        if error:
            return _result(state, error=error, detail=detail)
        tool_calls = reply.get("tool_calls") or []
        if not tool_calls:
            return _result(state, answer=reply.get("content") or "")
        state["messages"].append(reply)
        state["queue"] = [_parse_call(tc) for tc in tool_calls]


def _run_queue(state: dict) -> dict | None:
    """Run queued tool calls in order. Stop at the first write tool (returns a result)."""
    while state["queue"]:
        call = state["queue"][0]
        if call["tool"] in WRITE_TOOLS and call["parse_error"] is None:
            state["pending"] = {
                "tool_call_id": call["id"],
                "tool": call["tool"],
                "arguments": call["arguments"],
            }
            return _result(state)
        state["queue"].pop(0)
        if call["parse_error"] is not None:
            result = {"error": call["parse_error"]}
        else:
            arguments = _with_level(call["tool"], call["arguments"], state["service_level"])
            result = call_tool(call["tool"], arguments, data_dir=state["data_dir"])
        _observe(state, call["id"], call["tool"], call["arguments"], result)
    return None


def _with_level(tool: str, arguments: Any, service_level: float) -> Any:
    """Arguments for inventory_policy with the sidebar level as the default (spec §6.9).

    The prompt asks the model to send the level, but a prompt is not enforcement: models leave
    it out or send it as text ("0.99"). A level the model does send as a number is kept.
    """
    if tool != "inventory_policy" or not isinstance(arguments, dict):
        return arguments
    sent = arguments.get("service_level")
    if sent is None:
        return {**arguments, "service_level": service_level}
    if isinstance(sent, str):
        try:
            return {**arguments, "service_level": float(sent)}
        except ValueError:
            return arguments  # the tool returns its error to the model
    return arguments


def _parse_call(tool_call: dict) -> dict:
    function = tool_call.get("function") or {}
    raw = function.get("arguments") or "{}"
    call = {"id": tool_call.get("id", ""), "tool": function.get("name", ""), "parse_error": None}
    try:
        call["arguments"] = json.loads(raw)
    except json.JSONDecodeError:
        call["arguments"] = raw
        call["parse_error"] = "Arguments are not valid JSON. Send a JSON object."
    return call


def _observe(state: dict, call_id: str, tool: str, arguments: Any, result: dict) -> None:
    state["steps"].append({"tool": tool, "arguments": arguments, "result": result})
    state["messages"].append(
        {"role": "tool", "tool_call_id": call_id, "content": json.dumps(result)}
    )


# ---------- provider calls ----------


def _request(state: dict, client: Any) -> tuple[dict | None, str | None, str | None]:
    """One model request with up to 2 retries on 429. Every attempt counts in llm_requests."""
    for attempt in range(len(RETRY_WAITS) + 1):
        state["llm_requests"] += 1
        try:
            response = client.chat.completions.create(
                model=state["model"],
                messages=state["messages"],
                tools=TOOL_SCHEMAS,
                tool_choice="auto",
                temperature=0,
            )
            message = response.choices[0].message
            return message.model_dump(exclude_none=True), None, None
        except RateLimitError as exc:
            if attempt == len(RETRY_WAITS):
                return None, "rate_limit", _short(exc)
            time.sleep(RETRY_WAITS[attempt])
        except APIStatusError as exc:
            return None, "provider_error", f"HTTP {exc.status_code}: {_short(exc)}"
        except Exception as exc:  # noqa: BLE001 - timeouts, connection errors, bad replies
            return None, "provider_error", f"{type(exc).__name__}: {_short(exc)}"
    raise AssertionError("unreachable")


def _client(model_key: str, llm_client: Any) -> tuple[Any, str | None]:
    if llm_client is not None:
        return llm_client, None
    try:
        model = get_model(model_key)
    except ValueError as exc:
        return None, str(exc)
    key = get_api_key(model)
    if not key:
        return None, missing_key_message(model)
    client = OpenAI(base_url=model.base_url, api_key=key, timeout=TIMEOUT_SECONDS, max_retries=0)
    return client, None


def _short(exc: Exception) -> str:
    return str(exc)[:300]


def _result(
    state: dict,
    *,
    answer: str | None = None,
    error: str | None = None,
    detail: str | None = None,
) -> dict:
    return {
        "answer": answer,
        "steps": copy.deepcopy(state["steps"]),
        "pending_action": copy.deepcopy(state["pending"]),
        "error": error,
        "error_detail": detail,
        "llm_requests": state["llm_requests"],
        "state": state,
    }
