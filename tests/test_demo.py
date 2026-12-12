"""Deterministic checks by default; REAL_MODELS=1 adds real integration checks."""
import json
import os
import re
import tempfile
from pathlib import Path
import unittest
from decimal import Decimal
from unittest.mock import patch

from langchain_core.messages import AIMessage, ToolMessage

from agent import answer_body, arithmetic, context_tokens, make_agent, provenance, run_agent, tool_trace, verified_sources
from rag import build_index, open_index, search, settings, signature

DEMO = ("I want to order three Tern-X17 robots for delivery to Germany. "
        "What is the total cost including shipping, and how long is the warranty?")


class CalculatorTests(unittest.TestCase):
    def test_arithmetic(self):
        for expression, expected in [("3 * 137.40 + 18.70", "430.90"),
                                     ("0.1+0.2", "0.3"), ("-(2+3) / +2", "-2.5"),
                                     ("5-2*3", "-1"), (" (1.20 + 2.30) * 2 ", "7.00")]:
            with self.subTest(expression=expression):
                self.assertEqual(Decimal(arithmetic(expression)), Decimal(expected))

    def test_rejects_unsafe_and_invalid_input(self):
        for expression in ["__import__('os')", "x+1", "1/0", "2**8", "2//1", "1%2", "1+",
                           "True", "[1]", "abs(-1)", "1e9", "9" * 201, "1" + "+1" * 80,
                           "9999999999999999", "", "0x10", "1_000"]:
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                arithmetic(expression)


class ConfigurationTests(unittest.TestCase):
    def test_bad_settings(self):
        for key, value in [("CHUNK_OVERLAP", "10000"), ("TOP_K", "0"),
                           ("TEMPERATURE", "nan"), ("MAX_AGENT_STEPS", "0"),
                           ("THINKING", "maybe"), ("MAX_OUTPUT_TOKENS", "32768")]:
            with self.subTest(key=key), patch.dict(os.environ, {key: value}), self.assertRaises(ValueError):
                settings()

    def test_temperature_uses_model_default_unless_overridden(self):
        with patch.dict(os.environ, {"TEMPERATURE": ""}):
            self.assertIsNone(settings()["TEMPERATURE"])
        with patch.dict(os.environ, {"TEMPERATURE": "0.25"}):
            self.assertEqual(settings()["TEMPERATURE"], 0.25)

    def test_missing_index_fails_closed(self):
        with patch("rag.MARKER") as marker:
            marker.read_text.side_effect = FileNotFoundError
            with self.assertRaisesRegex(RuntimeError, "setup.sh"):
                open_index(settings())

    def test_changed_configuration_rejected(self):
        cfg = settings()
        original = signature(cfg)
        changed = dict(cfg, EMBEDDING_MODEL="different-model")
        with patch("rag.MARKER") as marker:
            marker.read_text.return_value = json.dumps(original)
            with self.assertRaisesRegex(RuntimeError, "setup.sh"):
                open_index(changed)

    def test_failed_build_invalidates_marker(self):
        with patch("rag.MARKER") as marker, patch("rag.STORE"), patch("rag.DATA") as data, patch("rag.check_models"):
            data.glob.return_value = []
            with self.assertRaisesRegex(RuntimeError, "No nonempty"):
                build_index()
            marker.unlink.assert_called_once_with(missing_ok=True)

    def test_reasoning_counts_toward_context(self):
        plain = [AIMessage(content="A short final answer.")]
        reasoning = [AIMessage(content="A short final answer.",
                               additional_kwargs={"reasoning_content": "internal text " * 100})]
        self.assertGreater(context_tokens(reasoning), context_tokens(plain) + 100)
        self.assertNotIn("internal text", str(tool_trace(reasoning)))

    def test_trace_uses_actual_artifacts(self):
        messages = [AIMessage(content="", tool_calls=[{"id": "a", "name": "search_documents",
                    "args": {"query": "example"}}]),
                    ToolMessage(content="actual passage", tool_call_id="a",
                                artifact=[{"source": "example.md", "text": "actual passage"}])]
        trace = tool_trace(messages)
        self.assertEqual(trace[0]["sources"], ["example.md"])
        self.assertEqual(trace[0]["result"], "actual passage")


class ProvenanceTests(unittest.TestCase):
    def test_invented_source_footers_are_removed_from_actual_answer_path(self):
        body = "Lionel Messi was born in Rosario, Argentina."
        class Runner:
            def stream(self, state, config, stream_mode):
                yield {"messages": state["messages"] + [AIMessage(content=self.answer)]}
        runner = Runner()
        for footer in ("\nSources: biography.md", "\n**Sources:** biography.md",
                       "\n### References\n- biography.md", " Sources: biography.md"):
            with self.subTest(footer=footer):
                runner.answer = body + footer
                result = run_agent(runner, settings(), "Where is Lionel Messi from?")
                self.assertIsNone(result["error"])
                self.assertEqual(result["answer"], body)
                self.assertEqual(verified_sources(tool_trace(result["messages"])), [])
                self.assertIn("General knowledge", provenance(tool_trace(result["messages"])))
        self.assertEqual(answer_body("Source code can be useful."), "Source code can be useful.")

    def test_provenance_uses_only_successful_document_tool_records(self):
        trace = [{"name": "search_documents", "status": "success", "sources": ["products.md", "shipping.md"]},
                 {"name": "search_documents", "status": "error", "sources": ["biography.md"]},
                 {"name": "calculate", "status": "success", "sources": ["invented.md"]}]
        self.assertEqual(verified_sources(trace), ["products.md", "shipping.md"])
        self.assertEqual(provenance(trace), "Retrieved documents: products.md, shipping.md")
        self.assertEqual(provenance(trace[-1:]), "Calculator result; no local documents retrieved.")


@unittest.skipUnless(os.environ.get("REAL_MODELS") == "1", "requires setup and actual Ollama models")
class RealModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner, cls.cfg = make_agent()

    def test_retrieval(self):
        db = open_index(self.cfg)
        expected = [("Tern-X17 unit price", "products.md", "137.40"),
                    ("Germany shipping cost and free shipping threshold", "shipping.md", "500.00"),
                    ("Tern-X17 warranty period", "warranty.md", "19 months")]
        for query, source, fact in expected:
            hits = search(db, self.cfg, query)
            self.assertTrue(any(h["source"] == source and fact in h["text"] for h in hits), hits)
        self.assertEqual(db._collection.count(), json_chunk_count(self.cfg))

    def test_reindex_changes_deletions_and_repeat(self):
        # Actual embeddings, isolated scratch corpus/database; never mutate sample data.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data, store = root / "data", root / "store"
            data.mkdir()
            (data / "a.md").write_text("The calibration code is cobalt.")
            (data / "b.md").write_text("The retired prototype is amber.")
            with patch("rag.DATA", data), patch("rag.STORE", store), patch("rag.MARKER", store / "ready.json"):
                build_index()
                build_index()
                self.assertEqual(open_index(self.cfg)._collection.count(), 2)
                (data / "a.md").write_text("The calibration code is violet.")
                (data / "b.md").unlink()
                build_index()
                db = open_index(self.cfg)
                self.assertEqual(db._collection.count(), 1)
                hits = search(db, self.cfg, "calibration code")
                self.assertEqual(hits, [{"source": "a.md", "text": "The calibration code is violet."}])

    def test_main_demo(self):
        result = run_agent(self.runner, self.cfg, DEMO)
        trace = tool_trace(result["messages"])
        print("\nACTUAL DEMO ANSWER:\n", result["answer"], "\nACTUAL TOOL TRACE:\n", json.dumps(trace, indent=2))
        self.assertIsNone(result["error"], result["error"])
        thinking_chars = sum(len(m.additional_kwargs.get("reasoning_content", "")) for m in result["messages"])
        print("Thinking enabled:", self.cfg["THINKING"], "· actual reasoning characters:", thinking_chars)
        if self.cfg["THINKING"]:
            self.assertGreater(thinking_chars, 0, "Thinking requested but no native reasoning was returned.")
        self.assertTrue(trace)
        self.assertTrue(all(t["status"] == "success" for t in trace), trace)
        self.assertTrue({"search_documents", "calculate"}.issubset({t["name"] for t in trace}))
        sources = {s for t in trace for s in t["sources"]}
        self.assertTrue({"products.md", "shipping.md", "warranty.md"}.issubset(sources), sources)
        retrieved = " ".join(str(t["result"]) for t in trace if t["name"] == "search_documents")
        for fact in ("137.40", "18.70", "500.00", "19 months"):
            self.assertIn(fact, retrieved)
        # Allow one combined calculation or several legitimate arithmetic steps.
        values = [Decimal(t["result"]) for t in trace if t["name"] == "calculate"]
        self.assertIn(Decimal("430.90"), values)
        # Reject contradictory invented amounts even if the correct total also appears.
        evidenced_amounts = {Decimal(n) for n in re.findall(r"\b\d+\.\d{2}\b", retrieved)} | set(values)
        stated_amounts = {Decimal(n.replace(",", ".")) for n in re.findall(r"\b\d+[.,]\d{2}\b", result["answer"])}
        self.assertTrue(stated_amounts.issubset(evidenced_amounts), stated_amounts - evidenced_amounts)
        self.assertRegex(result["answer"], r"430[.,]90")
        self.assertRegex(result["answer"].lower(), r"19[\s-]*months?")
        self.assertEqual(verified_sources(trace), ["products.md", "shipping.md", "warranty.md"])

    def test_general_knowledge_does_not_invent_document_sources(self):
        result = run_agent(self.runner, self.cfg, "Where is Lionel Messi from?")
        trace = tool_trace(result["messages"])
        print("\nACTUAL GENERAL-KNOWLEDGE ANSWER:\n", result["answer"], "\nPROVENANCE:", provenance(trace))
        self.assertIsNone(result["error"], result["error"])
        self.assertIn("argentina", result["answer"].casefold())
        self.assertNotIn("biography.md", result["answer"].casefold())
        self.assertEqual(verified_sources(trace), [])
        self.assertIn("General knowledge", provenance(trace))

    def test_missing_information(self):
        result = run_agent(self.runner, self.cfg, "Who is the CEO of Velmora Robotics?")
        print("\nACTUAL MISSING-INFORMATION ANSWER:\n", result["answer"])
        self.assertIsNone(result["error"], result["error"])
        self.assertTrue(any(t["name"] == "search_documents" for t in tool_trace(result["messages"])))
        self.assertRegex(result["answer"].lower(), r"not (?:include|contain|mention|provide|available|specified|listed)|no information|don't know|doesn't|does not|isn't|unknown|cannot|can't")


def json_chunk_count(cfg):
    from langchain_core.documents import Document
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from rag import DATA
    docs = [Document(page_content=p.read_text()) for p in sorted(DATA.glob("*.md"))]
    return len(RecursiveCharacterTextSplitter(chunk_size=cfg["CHUNK_SIZE"],
               chunk_overlap=cfg["CHUNK_OVERLAP"]).split_documents(docs))


if __name__ == "__main__":
    unittest.main()
