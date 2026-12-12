"""Local chat with a persistent sidebar and actual tool execution traces."""
import sqlite3

import streamlit as st

from agent import answer_body, make_agent, provenance, run_agent, tool_trace
from rag import settings
from sessions import ChatStore

st.set_page_config(page_title="Local Agent", page_icon="◈")
st.caption("◈ LOCAL AGENT")
st.title("Big ideas. Local roots.")
st.markdown("A place to think, with your documents close and your conversations on your machine.")

try:
    cfg = settings()
    store = ChatStore()
    chats = store.list_chats()
except (OSError, sqlite3.Error, ValueError, RuntimeError) as exc:
    st.error(f"Cannot open local chats: {exc}. Check configuration and the /sessions volume permissions.")
    st.stop()

try:
    with st.sidebar:
        st.header("◈ Local Agent")
        st.caption("Your chats. Your machine.")
        titles = {chat["id"]: chat["title"] for chat in chats}
        active = st.query_params.get("chat")
        if active not in titles:
            active = None
            st.query_params.pop("chat", None)
        if st.button("New chat", key="new_chat", icon=":material/add:", width="stretch",
                     type="primary" if active is None else "secondary"):
            st.query_params.pop("chat", None)
            st.rerun()
        st.divider()
        st.caption("SAVED CONVERSATIONS")
        if not chats:
            st.caption("Your first message starts a saved chat.")
        for chat in chats:
            if st.button(chat["title"], key=f"open_{chat['id']}", width="stretch",
                         type="primary" if chat["id"] == active else "secondary"):
                st.query_params["chat"] = chat["id"]
                st.rerun()
        if active is not None:
            with st.expander("Chat settings"):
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
        st.divider()
        st.caption("Saved here, ready when you return. Each chat has its own recent context.")
except (sqlite3.Error, LookupError) as exc:
    st.error(f"Chat storage failed: {exc}. Check the /sessions volume permissions and app logs.")
    st.stop()

with st.sidebar:
    st.caption(f"{cfg['CHAT_MODEL']} · Thinking {'on' if cfg['THINKING'] else 'off'}")


def display(turn):
    with st.chat_message("user"):
        st.write(turn["question"])
    with st.chat_message("assistant"):
        for event in turn["trace"]:
            with st.expander(f"Tool: {event['name']} ({event['status']})"):
                st.json(event["arguments"])
                st.text(event["result"])
                if event["sources"] and event["status"] == "success":
                    st.caption("Retrieved sources: " + ", ".join(event["sources"]))
        if turn["error"]:
            st.error(turn["error"])
        else:
            st.write(answer_body(turn["answer"]))
            st.caption(provenance(turn["trace"]))


try:
    turns = store.load_turns(active) if active is not None else []
except (sqlite3.Error, ValueError) as exc:
    st.error(f"Saved conversation could not be loaded: {exc}. Check the chat database and app logs.")
    st.stop()
for turn in turns:
    display(turn)
if not turns:
    with st.expander("Try the document + calculator demo"):
        st.write("I want to order three Tern-X17 robots for delivery to Germany. "
                 "What is the total cost including shipping, and how long is the warranty?")

try:
    @st.cache_resource
    def resources():
        return make_agent()

    runner, cfg = resources()
except Exception as exc:
    st.error(f"Agent unavailable: {exc}. Run ./setup.sh, then ./run.sh. Saved chats remain readable.")
    st.stop()

if question := st.chat_input("Ask a question", max_chars=1000):
    if not question.strip():
        st.warning("Enter a question to start chatting.")
        st.stop()
    try:
        if active is None:
            active = store.create_chat()
        turn_id = store.start_turn(active, question)
        st.query_params["chat"] = active
    except (sqlite3.Error, LookupError, ValueError) as exc:
        st.error(f"Question could not be saved: {exc}")
        st.stop()
    with st.chat_message("user"):
        st.write(question)
    with st.spinner("Working locally… CPU replies can take a little time."):
        result = run_agent(runner, cfg, question, turns)
    trace = tool_trace(result["messages"])
    try:
        store.finish_turn(turn_id, result["answer"], trace, result["error"])
    except (sqlite3.Error, LookupError) as exc:
        display({"question": question, **result, "trace": trace})
        st.error(f"Reply could not be saved: {exc}")
        st.stop()
    st.rerun()
