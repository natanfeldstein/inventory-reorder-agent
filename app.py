"""Streamlit UI for the Inventory Reorder Agent (spec §7).

T8.1: chat with history, New chat, 4 example questions, spinner and friendly errors (U1, U2, U7).
Business numbers never come from this file: the agent and the tools compute them.
"""

from __future__ import annotations

import streamlit as st

from src import agent
from src.config import load_dotenv, load_models
from src.data import ensure_data
from src.ui import EXAMPLE_QUESTIONS, UNEXPECTED_ERROR, error_message

DEFAULT_SERVICE_LEVEL = 0.95  # the sidebar choice comes in T8.4 (U11)

st.set_page_config(page_title="Inventory Reorder Agent", page_icon="📦")
load_dotenv()


@st.cache_resource(show_spinner="Preparing the warehouse data (first load only)...")
def _prepare_data() -> bool:
    ensure_data()
    return True


def _reset_chat() -> None:
    st.session_state.messages = []
    st.session_state.last_error = None
    st.session_state.pending = None


def _ask(question: str, model_key: str) -> None:
    """Send the question with the chat history. Only successful turns join the history."""
    history = st.session_state.messages + [{"role": "user", "content": question}]
    st.session_state.last_error = None
    try:
        with st.spinner("Thinking..."):
            result = agent.run_agent(history, model_key, DEFAULT_SERVICE_LEVEL)
    except Exception:  # noqa: BLE001 - U7: never show a traceback
        st.session_state.last_error = (question, UNEXPECTED_ERROR)
        return
    if result.get("error"):
        st.session_state.last_error = (question, error_message(result))
        return
    if result.get("pending_action"):
        st.session_state.messages = history
        st.session_state.pending = result
        return
    st.session_state.messages = history + [
        {"role": "assistant", "content": result.get("answer") or ""}
    ]


if "messages" not in st.session_state:
    _reset_chat()

try:
    _prepare_data()
    models = load_models()
except Exception:  # noqa: BLE001
    st.error("The app could not load its data or model list. Check the deployment files.")
    st.stop()
model_key = models[0].key

st.title("📦 Inventory Reorder Agent")
st.caption("Ask what to reorder today and how much. Numbers come from the tools, not the model.")

if st.button("New chat"):
    _reset_chat()

st.write("**Try an example:**")
example = None
for question in EXAMPLE_QUESTIONS:
    if st.button(question, width="stretch"):
        example = question

typed = st.chat_input("Ask about stock, demand or reorders")
question = typed or example
if question:
    _ask(question, model_key)

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if st.session_state.pending:
    st.info("The agent wants to create a draft purchase request. Approval is added in T8.3.")

if st.session_state.last_error:
    asked, text = st.session_state.last_error
    st.caption(f"Not answered: {asked}")
    st.error(text)
