"""Local chat with a persistent sidebar and actual tool execution traces."""
import sqlite3

import streamlit as st

from agent import make_agent, run_agent, tool_trace
from rag import settings
from sessions import ChatStore

st.set_page_config(page_title="Local Agent")
st.title("Local Agent")
st.caption("Local inference, local documents, two tools. Chats are saved on this computer.")

try:
    cfg = settings()
    store = ChatStore()
    chats = store.list_chats()
    if not chats:
        store.create_chat()
        chats = store.list_chats()
except (OSError, sqlite3.Error, ValueError, RuntimeError) as exc:
    st.error(f"Cannot open local chats: {exc}. Check configuration and the /sessions volume permissions.")
    st.stop()

try:
    with st.sidebar:
        st.header("Chats")
        if st.button("New chat", key="new_chat", width="stretch"):
            st.query_params["chat"] = store.create_chat()
            st.rerun()
        titles = {chat["id"]: chat["title"] for chat in chats}
        active = st.query_params.get("chat")
        if active not in titles:
            active = chats[0]["id"]
            st.query_params["chat"] = active
        st.caption("Saved chats")
        for chat in chats:
            if st.button(chat["title"], key=f"open_{chat['id']}", width="stretch",
                         type="primary" if chat["id"] == active else "secondary"):
                st.query_params["chat"] = chat["id"]
                st.rerun()
        with st.form(f"rename_{active}"):
            title = st.text_input("Chat title", value=titles[active], max_chars=80)
            if st.form_submit_button("Rename"):
                try:
                    store.rename_chat(active, title)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        if st.button("Delete chat", help="Permanently delete this chat and its saved messages."):
            store.delete_chat(active)
            del st.query_params["chat"]
            st.rerun()
        st.caption("Chats stay separate. The model uses recent history that fits its context.")
except (sqlite3.Error, LookupError) as exc:
    st.error(f"Chat storage failed: {exc}. Check the /sessions volume permissions and app logs.")
    st.stop()

thinking_label = "enabled" if cfg["THINKING"] else "disabled"
temperature_label = "model default" if cfg["TEMPERATURE"] is None else f"{cfg['TEMPERATURE']:g}"
st.caption(f"Model: {cfg['CHAT_MODEL']} · Thinking {thinking_label} · Temperature: {temperature_label}")
st.info("Try: I want to order three Tern-X17 robots for delivery to Germany. "
        "What is the total cost including shipping, and how long is the warranty?")


def display(turn):
    with st.chat_message("user"):
        st.write(turn["question"])
    with st.chat_message("assistant"):
        for event in turn["trace"]:
            with st.expander(f"Tool: {event['name']} ({event['status']})"):
                st.json(event["arguments"])
                st.text(event["result"])
                if event["sources"]:
                    st.caption("Retrieved sources: " + ", ".join(event["sources"]))
        if turn["error"]:
            st.error(turn["error"])
        else:
            st.write(turn["answer"])


try:
    turns = store.load_turns(active)
except (sqlite3.Error, ValueError) as exc:
    st.error(f"Saved conversation could not be loaded: {exc}. Check the chat database and app logs.")
    st.stop()
for turn in turns:
    display(turn)

try:
    @st.cache_resource
    def resources():
        return make_agent()

    runner, cfg = resources()
except Exception as exc:
    st.error(f"Agent unavailable: {exc}. Run ./setup.sh, then ./run.sh. Saved chats remain readable.")
    st.stop()

if question := st.chat_input("Ask a question", max_chars=1000):
    try:
        turn_id = store.start_turn(active, question)
    except (sqlite3.Error, LookupError, ValueError) as exc:
        st.error(f"Question could not be saved: {exc}")
        st.stop()
    with st.chat_message("user"):
        st.write(question)
    with st.spinner("Running the local agent… CPU thinking can take minutes."):
        result = run_agent(runner, cfg, question, turns)
    trace = tool_trace(result["messages"])
    try:
        store.finish_turn(turn_id, result["answer"], trace, result["error"])
    except (sqlite3.Error, LookupError) as exc:
        display({"question": question, **result, "trace": trace})
        st.error(f"Reply could not be saved: {exc}")
        st.stop()
    st.rerun()
