"""Explicit index build (python rag.py) and read-only runtime retrieval."""
import hashlib
import json
import math
import os
from pathlib import Path

from chromadb.config import Settings
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from ollama import Client

URL = "http://ollama:11434"
DATA = Path("/app/data")
STORE = Path("/storage")
MARKER = STORE / "ready.json"
QUERY_PREFIX = "Instruct: Retrieve relevant passages that answer the question\nQuery: "


def settings():
    """Compose supplies defaults from .env.example, then optional .env overrides."""
    try:
        cfg = {key: os.environ[key].strip() for key in ("CHAT_MODEL", "EMBEDDING_MODEL")}
        for key in ("CONTEXT_LENGTH", "MAX_OUTPUT_TOKENS", "CHUNK_SIZE", "CHUNK_OVERLAP", "TOP_K", "MAX_AGENT_STEPS"):
            cfg[key] = int(os.environ[key])
        temperature = os.environ.get("TEMPERATURE", "").strip()
        cfg["TEMPERATURE"] = float(temperature) if temperature else None
        thinking = os.environ["THINKING"].strip().lower()
        assert thinking in ("true", "false")
        cfg["THINKING"] = thinking == "true"
        assert all(cfg[k] for k in ("CHAT_MODEL", "EMBEDDING_MODEL"))
        assert 2048 <= cfg["CONTEXT_LENGTH"] <= 32768
        assert 128 <= cfg["MAX_OUTPUT_TOKENS"] <= min(8192, cfg["CONTEXT_LENGTH"] - 1024)
        assert 100 <= cfg["CHUNK_SIZE"] <= 1000
        assert 0 <= cfg["CHUNK_OVERLAP"] < cfg["CHUNK_SIZE"]
        assert 1 <= cfg["TOP_K"] <= 5 and 1 <= cfg["MAX_AGENT_STEPS"] <= 12
        assert cfg["TEMPERATURE"] is None or (math.isfinite(cfg["TEMPERATURE"]) and 0 <= cfg["TEMPERATURE"] <= 2)
        return cfg
    except (KeyError, ValueError, AssertionError) as exc:
        raise ValueError("Invalid settings. Check .env against the ranges in README.md; use ./setup.sh.") from exc


class QueryEmbeddings(OllamaEmbeddings):
    # Qwen recommends an instruction on queries only, never on document text.
    def embed_query(self, text):
        return super().embed_query(QUERY_PREFIX + text)


def signature(cfg):
    files = sorted(DATA.glob("*.md"))
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return {"version": 1, "documents": digest.hexdigest(), "query_prefix": QUERY_PREFIX,
            **{k: cfg[k] for k in ("CHAT_MODEL", "EMBEDDING_MODEL", "CHUNK_SIZE", "CHUNK_OVERLAP")}}


def check_models(cfg):
    with Client(host=URL, timeout=30) as client:
        for key in ("CHAT_MODEL", "EMBEDDING_MODEL"):
            try:
                client.show(cfg[key])  # Local inspection only: this never pulls a model.
            except Exception as exc:
                raise RuntimeError(f"Model {cfg[key]} unavailable. Rerun ./setup.sh. ({exc})") from exc


def open_index(cfg, rebuild=False):
    expected = signature(cfg)
    if not rebuild:
        try:
            if json.loads(MARKER.read_text()) != expected:
                raise ValueError("configuration or documents changed")
        except (OSError, ValueError) as exc:
            raise RuntimeError("Index missing or incompatible; rerun ./setup.sh.") from exc
    db = Chroma(collection_name="documents", persist_directory=str(STORE / "chroma"),
                embedding_function=QueryEmbeddings(model=cfg["EMBEDDING_MODEL"], base_url=URL,
                                                  keep_alive=0, client_kwargs={"timeout": 300}),
                client_settings=Settings(anonymized_telemetry=False),
                create_collection_if_not_exists=rebuild)
    if not rebuild and db._collection.count() == 0:
        raise RuntimeError("Index is empty; rerun ./setup.sh.")
    return db


def search(db, cfg, query):
    if not query.strip() or len(query) > 1000:
        raise ValueError("Search query must contain 1–1000 characters.")
    docs = db.similarity_search(query, k=cfg["TOP_K"])
    return [{"source": d.metadata["source"], "text": d.page_content} for d in docs]


def build_index():
    cfg = settings()
    STORE.mkdir(exist_ok=True)
    MARKER.unlink(missing_ok=True)  # A failed rebuild must never look ready.
    check_models(cfg)
    docs = [Document(page_content=p.read_text(encoding="utf-8"), metadata={"source": p.name})
            for p in sorted(DATA.glob("*.md"))]
    chunks = RecursiveCharacterTextSplitter(chunk_size=cfg["CHUNK_SIZE"],
                                            chunk_overlap=cfg["CHUNK_OVERLAP"]).split_documents(docs)
    if not chunks:
        raise RuntimeError("No nonempty Markdown documents in data/. Add documents and rerun setup.")
    db = open_index(cfg, rebuild=True)
    db.reset_collection()
    db.add_documents(chunks, ids=[str(i) for i in range(len(chunks))])
    if db._collection.count() != len(chunks):
        raise RuntimeError("Index count mismatch; rerun ./setup.sh.")
    MARKER.write_text(json.dumps(signature(cfg), indent=2))
    print(f"Indexed {len(chunks)} chunks from {len(docs)} Markdown documents.")


if __name__ == "__main__":
    build_index()
