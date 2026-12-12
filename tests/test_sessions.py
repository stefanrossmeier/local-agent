"""SQLite/UI regression checks and a disposable real-model restart check."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from langchain_core.messages import AIMessage, HumanMessage
import streamlit as st
from streamlit.testing.v1 import AppTest

from agent import context_tokens, make_agent, recent_history, run_agent, tool_trace
from rag import settings
from sessions import ChatStore, UNFINISHED

EXAMPLE_TRACE = [{"name": "search_documents", "arguments": {"query": "example"},
                  "result": "An example passage.", "sources": ["example.md"], "status": "success"}]


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "chats.sqlite3"
        self.store = ChatStore(self.path)

    def tearDown(self):
        self.directory.cleanup()

    def test_reopen_rename_and_separate_chats(self):
        first, second = self.store.create_chat(), self.store.create_chat()
        turn = self.store.start_turn(first, "Remember my session code MAPLE-37.")
        self.store.finish_turn(turn, "Noted.", EXAMPLE_TRACE)
        reopened = ChatStore(self.path)
        self.assertEqual(reopened.load_turns(first)[0]["trace"], EXAMPLE_TRACE)
        self.assertEqual(reopened.load_turns(first)[0]["answer"], "Noted.")
        self.assertEqual(reopened.load_turns(second), [])
        self.assertEqual(reopened.get_chat(first)["title"], "Remember my session code MAPLE-37.")
        reopened.rename_chat(first, "  A named   chat  ")
        self.assertEqual(reopened.list_chats()[0]["title"], "A named chat")
        reopened.start_turn(first, "A follow-up")
        self.assertEqual(reopened.get_chat(first)["title"], "A named chat")

    def test_unfinished_and_failed_turns_remain_readable(self):
        chat = self.store.create_chat()
        turn = self.store.start_turn(chat, "An interrupted question")
        self.assertEqual(ChatStore(self.path).load_turns(chat)[0]["error"], UNFINISHED)
        self.store.finish_turn(turn, "", EXAMPLE_TRACE, "Model unavailable")
        saved = self.store.load_turns(chat)[0]
        self.assertEqual(saved["error"], "Model unavailable")
        self.assertEqual(saved["trace"], EXAMPLE_TRACE)
        self.assertEqual(recent_history([saved], settings(), "Follow-up"), [])

    def test_deleted_chat_cannot_receive_an_old_inflight_reply(self):
        old = self.store.create_chat()
        old_turn = self.store.start_turn(old, "Question before deletion")
        self.store.delete_chat(old)
        new = self.store.create_chat()
        new_turn = self.store.start_turn(new, "A different chat")
        self.assertNotEqual(old_turn, new_turn)
        with self.assertRaises(LookupError):
            self.store.finish_turn(old_turn, "Late reply", [])
        self.assertEqual(self.store.load_turns(old), [])
        self.assertEqual(self.store.load_turns(new)[0]["answer"], "")
        self.assertIsNone(self.store.get_chat(old))

    def test_titles_and_ids_are_data(self):
        chat = self.store.create_chat()
        self.store.rename_chat(chat, "O'Brien; SELECT 'title'")
        self.assertEqual(self.store.get_chat(chat)["title"], "O'Brien; SELECT 'title'")
        self.assertIsNone(self.store.get_chat("' OR 1=1 --"))
        for title in ("", " " * 3, "x" * 81):
            with self.assertRaises(ValueError):
                self.store.rename_chat(chat, title)
        self.assertEqual(len(self.store.list_chats()), 1)


class HistoryTests(unittest.TestCase):
    def test_older_turns_are_restored_without_replaying_trace_or_reasoning(self):
        history = [{"question": "My code is MAPLE-37.", "answer": "Noted.", "trace": EXAMPLE_TRACE},
                   {"question": "Another question", "answer": "Another answer"},
                   {"question": "A third question", "answer": "A third answer"}]
        messages = recent_history(history, settings(), "What is my code?")
        self.assertEqual(len(messages), 6)
        self.assertEqual(messages[0].content, "My code is MAPLE-37.")
        self.assertTrue(all(isinstance(m, (HumanMessage, AIMessage)) for m in messages))
        self.assertTrue(all(not m.additional_kwargs for m in messages))
        self.assertTrue(all(not m.tool_calls for m in messages if isinstance(m, AIMessage)))

    def test_trim_preserves_whole_recent_pairs_and_skips_failures(self):
        cfg = dict(settings(), CONTEXT_LENGTH=2048, MAX_OUTPUT_TOKENS=256)
        history = [{"question": "Old", "answer": "large " * 5000},
                   {"question": "Recent", "answer": "Recent answer"},
                   {"question": "Failed", "answer": "", "error": "Interrupted"}]
        messages = recent_history(history, cfg, "Follow-up")
        self.assertEqual([m.content for m in messages], ["Recent", "Recent answer"])
        self.assertLess(context_tokens(messages), cfg["CONTEXT_LENGTH"] - cfg["MAX_OUTPUT_TOKENS"] - 800)


class FakeRunner:
    """Only UI tests use this stand-in; --seed-real/--resume-real use make_agent."""
    def __init__(self):
        self.inputs = []

    def stream(self, state, config, stream_mode):
        self.inputs.append(state["messages"])
        yield {"messages": state["messages"] + [AIMessage(content="A deterministic UI test reply.")]}


class SidebarTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "chats.sqlite3"
        self.store = ChatStore(self.path)
        self.fake = FakeRunner()
        st.cache_resource.clear()
        self.path_patch = patch("sessions.DB_PATH", self.path)
        self.agent_patch = patch("agent.make_agent", return_value=(self.fake, settings()))
        self.path_patch.start()
        self.agent_patch.start()

    def tearDown(self):
        st.cache_resource.clear()
        self.agent_patch.stop()
        self.path_patch.stop()
        self.directory.cleanup()

    def app(self, chat=None):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15)
        if chat:
            app.query_params["chat"] = chat
        app.run()
        self.assertFalse(app.exception, app.exception)
        return app

    @staticmethod
    def button(app, label):
        return next(button for button in app.sidebar.button if button.label == label)

    @staticmethod
    def selected(app):
        value = app.query_params["chat"]
        return value[0] if isinstance(value, list) else value

    @staticmethod
    def open_chat(app, chat):
        return next(button for button in app.sidebar.button if button.key == f"open_{chat}")

    def test_duplicate_titles_still_select_the_correct_chat(self):
        first, second = self.store.create_chat(), self.store.create_chat()
        app = self.app(first)
        self.open_chat(app, second).click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(self.selected(app), second)
        self.button(app, "New chat").click().run()
        new_chat = self.selected(app)
        self.assertNotIn(new_chat, (first, second))
        app.sidebar.text_input[0].set_value("Distinct title")
        self.button(app, "Rename").click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(self.selected(app), new_chat)
        self.assertEqual(self.store.get_chat(new_chat)["title"], "Distinct title")
        self.assertEqual(self.store.get_chat(first)["title"], "New chat")
        self.assertEqual(self.store.get_chat(second)["title"], "New chat")

    def test_reopen_continue_switch_rename_and_delete(self):
        first, second = self.store.create_chat(), self.store.create_chat()
        self.store.rename_chat(second, "Other chat")
        for question, answer in [("My code is MAPLE-37.", "Noted."),
                                 ("Another question", "Another answer"), ("A third question", "A third answer")]:
            turn = self.store.start_turn(first, question)
            self.store.finish_turn(turn, answer, EXAMPLE_TRACE)
        app = self.app(first)
        self.assertEqual(len(app.chat_message), 6)
        self.assertEqual(len(app.expander), 3)
        app.chat_input[0].set_value("What is my code?").run()
        self.assertFalse(app.exception, app.exception)
        self.assertTrue(any("MAPLE-37" in m.content for m in self.fake.inputs[-1]))
        self.assertEqual(self.store.load_turns(first)[-1]["answer"], "A deterministic UI test reply.")
        self.assertEqual(len(self.app(first).chat_message), 8)  # Fresh browser state reads SQLite.
        self.open_chat(app, second).click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(len(app.chat_message), 0)
        app.sidebar.text_input[0].set_value("Renamed chat")
        self.button(app, "Rename").click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(self.store.get_chat(second)["title"], "Renamed chat")
        self.button(app, "Delete chat").click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertIsNone(self.store.get_chat(second))
        self.assertEqual(len(self.store.load_turns(first)), 4)
        self.button(app, "New chat").click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(len(self.store.list_chats()), 2)
        self.assertEqual(len(app.chat_message), 0)
        new_chat = self.selected(app)
        self.assertNotEqual(new_chat, first)
        self.assertEqual(self.store.get_chat(new_chat)["title"], "New chat")
        app.sidebar.text_input[0].set_value("The newly selected chat")
        self.button(app, "Rename").click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(self.selected(app), new_chat)
        self.assertEqual(self.store.get_chat(new_chat)["title"], "The newly selected chat")
        self.assertEqual(self.store.get_chat(first)["title"], "My code is MAPLE-37.")

    def test_saved_chats_readable_when_agent_is_unavailable(self):
        chat = self.store.create_chat()
        turn = self.store.start_turn(chat, "Saved question")
        self.store.finish_turn(turn, "Saved answer", [])
        self.agent_patch.stop()
        self.agent_patch = patch("agent.make_agent", side_effect=RuntimeError("Index missing"))
        self.agent_patch.start()
        app = self.app(chat)
        self.assertEqual(len(app.chat_message), 2)
        self.assertTrue(any("Saved chats remain readable" in error.value for error in app.error))
        self.assertEqual(len(app.chat_input), 0)


def real_turn(store, chat, runner, cfg, question):
    history = store.load_turns(chat)
    turn = store.start_turn(chat, question)
    result = run_agent(runner, cfg, question, history)
    store.finish_turn(turn, result["answer"], tool_trace(result["messages"]), result["error"])
    if result["error"]:
        raise RuntimeError(result["error"])
    return result["answer"]


def seed_real():
    store = ChatStore()
    chat = store.create_chat()
    store.rename_chat(chat, "Disposable persistence check")
    try:
        runner, cfg = make_agent()
        real_turn(store, chat, runner, cfg, "My name is Tessa QL-47. Remember it for this chat and reply briefly.")
    except Exception:
        store.delete_chat(chat)
        raise
    print(chat)


def resume_real(chat):
    store = ChatStore()
    if not store.get_chat(chat) or store.get_chat(chat)["title"] != "Disposable persistence check":
        raise RuntimeError("The disposable persistence-check chat is missing.")
    try:
        runner, cfg = make_agent()
        answer = real_turn(store, chat, runner, cfg,
                           "What name did I give you in this conversation? Reply with the name only.")
        print("Actual answer after app restart:", answer)
        if "tessa ql-47" not in answer.casefold():
            raise AssertionError("The model did not recall the saved session name.")
        print("Saved chat reopened and continued successfully. Temperature override:", cfg["TEMPERATURE"])
    finally:
        store.delete_chat(chat)


if __name__ == "__main__":
    if sys.argv[1:] == ["--seed-real"]:
        seed_real()
    elif len(sys.argv) == 3 and sys.argv[1] == "--resume-real":
        resume_real(sys.argv[2])
    else:
        unittest.main()
