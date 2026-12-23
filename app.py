"""Streamlit UI for the Inventory Reorder Agent (spec §7).

T8.1: chat with history, New chat, 4 example questions, spinner and friendly errors (U1, U2, U7).
T8.2: an "Agent steps" expander for each answer and tables from list results (U3, U4).
T8.3: an Approve / Cancel card before every write; only Approve runs the write tool (U5).
T8.4: sidebar with the model (U6) and the service level 90/95/99% (U11).
T8.5: "To order today" table with checkboxes and "Create draft orders" (U9, U12).
T8.6: item select with a stock chart (ROP / safety stock lines) and a demand chart (U10).
Business numbers never come from this file: the agent and the tools compute them.
"""

from __future__ import annotations

import streamlit as st

from src import agent, data
from src.config import load_dotenv, load_models
from src.data import ensure_data
from src.prompts import SERVICE_LEVELS
from src.tools.registry import call_tool
from src.ui import (
    DEFAULT_SERVICE_LEVEL,
    EXAMPLE_QUESTIONS,
    UNEXPECTED_ERROR,
    chat_history,
    create_drafts,
    demand_chart_data,
    error_message,
    level_label,
    model_caption,
    order_table,
    step_json,
    stock_chart_data,
    tables_from_steps,
)

st.set_page_config(page_title="Inventory Reorder Agent", page_icon="📦", layout="wide")
load_dotenv()


@st.cache_resource(show_spinner="Preparing the warehouse data (first load only)...")
def _prepare_data() -> bool:
    ensure_data()
    return True


def _order_section(service_level: float) -> None:
    """U9, U11, U12: what to order today at the sidebar level, and drafts for checked rows."""
    st.subheader("📋 To order today")
    policy = call_tool("inventory_policy", {"service_level": service_level})
    if "error" in policy:
        st.error("The reorder list could not be computed. Check the data files.")
        return
    table = order_table(policy)
    st.caption(
        f"{len(table)} items at a {level_label(service_level)} service level, "
        "from inventory_policy. ⚠ = short demand history, estimate unreliable."
    )
    if policy.get("truncated"):
        st.caption("Only the first 50 items are shown.")
    round_ = st.session_state.setdefault("order_round", 0)
    key = f"order_table_{service_level}_{round_}"
    st.session_state.order_editor_key = key
    low_confidence_skus = table.loc[table["⚠"] == "⚠", "SKU"].tolist()
    if low_confidence_skus:
        st.info(f"⚠ Short demand history, estimate unreliable: {', '.join(low_confidence_skus)}")
    edited = st.data_editor(
        table,
        key=key,
        hide_index=True,
        disabled=[c for c in table.columns if c != "Create"],
        column_config={"Create": st.column_config.CheckboxColumn("Create", default=False)},
    )
    checked = int(edited["Create"].sum()) if not edited.empty else 0
    if st.button("Create draft orders", disabled=checked == 0, type="primary"):
        st.session_state.order_results = create_drafts(edited, service_level)
        st.session_state.order_round = round_ + 1  # a new key clears the checks
        st.rerun()
    for result in st.session_state.get("order_results") or []:
        if "request_id" in result:
            st.success(f"{result['request_id']}: draft for {result['sku']}, {result['qty']} units")
        else:
            st.error(f"{result['sku']}: {result['error']}")


def _item_section(service_level: float) -> None:
    """U10, U11: one item's stock against ROP and safety stock, and its daily demand."""
    st.subheader("📈 Item details")
    items = data.load_items()
    names = dict(zip(items["sku"], items["name"], strict=True))
    sku = st.selectbox("Item", list(names), format_func=lambda k: f"{k} · {names[k]}")
    item = call_tool("inventory_policy", {"sku": sku, "service_level": service_level})
    if "error" in item:
        st.error(f"{sku}: {item['error']}")
        return
    st.caption(
        f"At a {level_label(service_level)} service level: ROP {item['reorder_point']}, "
        f"safety stock {item['safety_stock']}, recommended order {item['recommended_qty']}. "
        "From inventory_policy."
    )
    if item.get("low_confidence"):
        st.warning(f"{sku}: {item['reason']}")
    st.write("**Stock over time**")
    st.line_chart(stock_chart_data(data.load_stock_history(sku), item))
    st.write("**Daily demand**")
    st.bar_chart(demand_chart_data(data.load_demand(), sku))


def _reset_chat() -> None:
    st.session_state.messages = []
    st.session_state.last_error = None
    st.session_state.pending = None


def _ask(question: str, model_key: str, service_level: float) -> None:
    """Send the question with the chat history. Only successful turns join the history."""
    history = st.session_state.messages + [{"role": "user", "content": question}]
    st.session_state.last_error = None
    try:
        with st.spinner("Thinking..."):
            result = agent.run_agent(chat_history(history), model_key, service_level)
    except Exception:  # noqa: BLE001 - U7: never show a traceback
        result = None
    _finish_turn(question, history, result)


def _decide(approved: bool) -> None:
    """U5: the user's click on the card. Only Approve lets the agent run the write tool."""
    question, history, state = st.session_state.pending
    st.session_state.pending = None
    try:
        with st.spinner("Creating the draft..." if approved else "Cancelling..."):
            result = agent.resume_after_decision(state, approved)
    except Exception:  # noqa: BLE001 - U7: never show a traceback
        result = None
    _finish_turn(question, history, result)


def _finish_turn(question: str, history: list[dict], result: dict | None) -> None:
    """Show an error, wait for a decision, or add the answer. A failed turn is dropped."""
    _request_scroll()
    if result is None:
        st.session_state.last_error = (question, UNEXPECTED_ERROR)
        return
    if result.get("error"):
        st.session_state.last_error = (question, error_message(result))
        return
    if result.get("pending_action"):
        st.session_state.pending = (question, history, result["state"])
        return
    st.session_state.messages = history + [
        {
            "role": "assistant",
            "content": result.get("answer") or "",
            "steps": result.get("steps") or [],
        }
    ]


def _request_scroll() -> None:
    st.session_state.turns = st.session_state.get("turns", 0) + 1
    st.session_state.scroll_turn = st.session_state.turns


def _scroll_here() -> None:
    """After a new turn, bring this point of the page into view (once per turn).

    The container is always drawn, so the blocks after it keep their place on the next rerun.
    Otherwise Streamlit shows a faded old copy of them while the agent works.
    """
    slot = st.container()
    turn = st.session_state.pop("scroll_turn", None)
    if turn:
        slot.html(
            f'<div id="turn-{turn}" style="scroll-margin-top: 5rem"></div>'
            f"<script>document.getElementById('turn-{turn}')?.scrollIntoView()</script>",
            unsafe_allow_javascript=True,
        )


def _show_card() -> None:
    """U5: the write the agent asks for, with Approve and Cancel. Nothing is written before."""
    question, _, state = st.session_state.pending
    action = state["pending"]
    arguments = action["arguments"] if isinstance(action["arguments"], dict) else {}
    with st.container(border=True):
        st.markdown(":orange[**✋ Approval needed**]")
        st.markdown(f"**The agent wants to run `{action['tool']}`**")
        st.markdown(
            f"- **SKU:** {arguments.get('sku', '?')}\n"
            f"- **Quantity:** {arguments.get('qty', '?')}\n"
            f"- **Reason:** {arguments.get('reason', '')}"
        )
        st.caption("A draft is only a row in purchase_requests.csv. Nothing is sent anywhere.")
        approve, cancel = st.columns(2)
        if approve.button("Approve", type="primary", width="stretch"):
            _decide(True)
            st.rerun()
        if cancel.button("Cancel", width="stretch"):
            _decide(False)
            st.rerun()


def _show_steps(steps: list[dict]) -> None:
    """U3: every tool call with its arguments and result. U4: lists also as tables."""
    with st.expander(f"Agent steps ({len(steps)})"):
        for number, step in enumerate(steps, start=1):
            st.markdown(f"**{number}. `{step['tool']}`**")
            st.caption("Arguments")
            st.code(step_json(step["arguments"]), language="json")
            st.caption("Result")
            st.code(step_json(step["result"]), language="json")
    for title, table in tables_from_steps(steps):
        st.caption(title)
        st.dataframe(table, hide_index=True)


if "messages" not in st.session_state:
    _reset_chat()

try:
    _prepare_data()
    models = load_models()
except Exception:  # noqa: BLE001
    st.error("The app could not load its data or model list. Check the deployment files.")
    st.stop()
waiting = st.session_state.pending is not None

with st.sidebar:
    st.header("Settings")
    by_key = {m.key: m for m in models}  # keys are unique (load_models checks); labels may not be
    chosen = st.selectbox(
        "Model", list(by_key), index=0, format_func=lambda k: by_key[k].label, disabled=waiting
    )
    model = by_key[chosen]
    st.caption(model_caption(model))
    level_names = [level_label(level) for level in SERVICE_LEVELS]
    picked = st.radio(
        "Service level",
        level_names,
        index=SERVICE_LEVELS.index(DEFAULT_SERVICE_LEVEL),
        disabled=waiting,
        help="Chance of not running out during the lead time. Applies to the next question.",
    )
    service_level = SERVICE_LEVELS[level_names.index(picked)]
    if waiting:
        st.caption("Approve or cancel the draft first.")

st.title("📦 Inventory Reorder Agent")
st.caption("Ask what to reorder today and how much. Numbers come from the tools, not the model.")

if st.button("New chat"):
    _reset_chat()
    st.rerun()  # draw the page again without the old card or locks

st.write("**Try an example:**")
example = None
for question in EXAMPLE_QUESTIONS:
    if st.button(question, width="stretch", disabled=waiting):
        example = question

chat_area = st.container()
# Inside a container the box is drawn under the chat. At the top level Streamlit pins it to
# the bottom of the window and opens the page scrolled down, past the answer and the card.
typed = st.container().chat_input("Ask about stock, demand or reorders", disabled=waiting)
question = typed or example

with chat_area:
    messages = st.session_state.messages
    settled = not question and not st.session_state.pending and not st.session_state.last_error
    for number, message in enumerate(messages):
        if settled and number == len(messages) - 2:  # the last question
            _scroll_here()
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message.get("steps"):
                _show_steps(message["steps"])

    if question:
        _request_scroll()
        _scroll_here()
        with st.chat_message("user"):
            st.markdown(question)
        _ask(question, model.key, service_level)  # the spinner is drawn here, under the question
        st.rerun()  # draw the page again with the answer, the error or the locked card

    if st.session_state.pending:
        _scroll_here()
        with st.chat_message("user"):
            st.markdown(st.session_state.pending[0])
        _show_card()

    if st.session_state.last_error:
        _scroll_here()
        asked, text = st.session_state.last_error
        st.caption(f"Not answered: {asked}")
        st.error(text)

st.divider()
_order_section(service_level)
st.divider()
_item_section(service_level)
