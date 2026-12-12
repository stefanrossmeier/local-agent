# Technical reference

[Overview](../README.md) · [Quickstart](quickstart.md) · [Verification](verification.md)

Run all commands from the repository root. Configuration lives in files; the shell scripts provide repeatable setup, operation and checks.

## Architecture

```mermaid
flowchart TD
    Browser[Browser: localhost:8501] --> UI
    subgraph app[app container]
        UI[Streamlit chat] --> Agent[LangChain create_agent]
        UI <--> Chats[(SQLite saved conversations)]
        Agent <--> Search[search_documents]
        Agent <--> Calc[calculate: Decimal AST]
        Search <--> DB[(Embedded persistent Chroma)]
        Docs[Read-only Markdown] -->|Explicit setup: split and embed| DB
    end
    subgraph ollama[ollama container]
        Chat[Qwen3.5 4B]
        Embeddings[Qwen3 Embedding 0.6B]
    end
    Agent <--> Chat
    DB <--> Embeddings
```

Exactly two long-running services share the internal `runtime` network. The app talks to `http://ollama:11434`; Ollama has no published host port. The UI binds to `0.0.0.0:8501` inside its container and is published only on host `127.0.0.1`.

The setup-profile `download` service temporarily uses an ordinary bridge network and the model volume. Setup stops all experiment services before using it, removes it before starting regular Ollama, and cleans up on success or failure. Two Ollama instances never intentionally share the weights concurrently. Indexing uses a one-off app container on the isolated network. No vector database server, API server or frontend service is added.

**Docker port-publishing limitation and implemented deviation:** Docker Engine 29 does not wire published ports on internal-only bridge networks ([upstream discussion](https://github.com/moby/moby/discussions/53256)). This was reproduced on the test Mac: healthy services, an empty published-port mapping, and a refused localhost connection. The app therefore also attaches to a dedicated `ui` bridge. Before running any Python/Streamlit code, `entrypoint.sh` removes **all IPv4 and IPv6 default routes** in the app's network namespace and verifies their absence, then uses `setpriv` to become UID 1000, drop every capability and prevent privilege regain. Only this brief initialization receives `NET_ADMIN`; it never changes host networking. External DNS forwarding is disabled with a loopback resolver; Docker's local service-name resolution remains available. The app can answer browser connections through the connected UI bridge and reach Ollama through the internal bridge, but has no route to the external internet. This extra bridge/startup script and the `iproute2`/`util-linux` image packages are required for working loopback access on the tested Docker release. There is no third runtime service or host networking requirement. Connected Docker subnets and their host bridge addresses remain reachable; this is not host-service isolation.

## How it works

An **LLM** generates text and can request named tool calls. **RAG** supplies reference material the model did not already know: setup loads UTF-8 Markdown in filename order, splits it into overlapping character chunks and embeds each chunk into a numeric vector. Chroma persists those vectors with the text and source filename. Search embeds the question locally and returns the nearest `TOP_K` chunks using vector similarity.

The Qwen embedding model's [official model card](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) recommends a task instruction for retrieval queries and no instruction for documents. `QueryEmbeddings` applies that policy consistently at setup/runtime. The index marker records the instruction, models, document hash and chunk settings.

An **agent** chooses its next action from the conversation and tool results. Here `create_agent` alternates model calls and genuine tool executions until it gets a final answer or hits a bound. Retrieval is available as a tool rather than a fixed step before every answer. A normal conversational answer can use no tools. The calculator parses an allowlisted arithmetic AST with `Decimal`; it cannot execute Python, access variables or call functions.

The sidebar lists saved conversations, newest first. **New chat** opens an unsaved draft; the first message creates and titles the saved conversation. Repeatedly opening a draft does not add empty chats. Select a saved title to reopen it, or use **Rename** and **Delete chat** under **Chat settings**. The selected chat ID is in the local URL, so reloading that URL restores the same conversation. Chats and tool traces survive browser reloads and container restarts. Data stays in `/sessions/chats.sqlite3` on the separate `chats` volume; rebuilding the document index does not erase it. No current in-memory test chat is migrated from earlier versions.

The full transcript stays on disk, while the model receives recent successful user/final-answer pairs from **only the selected conversation**, in chronological order. Whole pairs are kept within half the available context, leaving room for the current question's reasoning and tools. Older saved messages remain visible but may fall outside the model's context; this first version does not summarize or search across chats. Previous tool traces and private reasoning are not replayed from storage. Native reasoning within the current question remains available across that question's tool calls and is never saved to SQLite or shown in the UI. The token guard also counts this reasoning and reserves space for the system/tool schemas and configured output; its accounting is approximate, not an exact tokenizer guarantee.

A question is saved before inference. If the app is interrupted before saving a reply, the transcript marks that request as unfinished; resend it to try again. This is completed-conversation persistence, not resumption of an interrupted model/tool execution. A deleted conversation stays deleted even if an old in-flight response arrives. Saved chats remain readable when the model or document index is unavailable.

## Configuration and selected versions

The scripts always load `.env.example` first. An optional `.env` overrides it, and exported shell variables take precedence, following Compose's interpolation rules. No script sources configuration as shell code or overwrites `.env`. Direct Compose commands must use the same env files (or use the `common.sh` Compose wrapper shown below).

```bash
cp .env.example .env  # Only if .env does not already exist.
# Edit .env, for example CHAT_MODEL=qwen3.5:2b
./setup.sh
./run.sh
```

| Setting | Default | Validation / meaning |
|---|---|---|
| `CHAT_MODEL` | `qwen3.5:4b` | Previous validated Qwen baseline |
| `EMBEDDING_MODEL` | `qwen3-embedding:0.6b` | Nonempty local embedding tag |
| `THINKING` | `false` | `true` / `false`; native Ollama thinking, hidden from the UI |
| `CONTEXT_LENGTH` | `16384` | Integer 2048–32768; includes reasoning and tool results |
| `MAX_OUTPUT_TOKENS` | `2048` | Per-model-call reasoning plus output; 128–8192 and at most context minus 1024 |
| `TEMPERATURE` | `0` | Earlier Qwen baseline; blank uses the packaged default; finite override 0–2 |
| `CHUNK_SIZE` | `500` | Characters, integer 100–1000 |
| `CHUNK_OVERLAP` | `50` | Characters, 0 to less than chunk size |
| `TOP_K` | `3` | Retrieved chunks per search, integer 1–5 |
| `MAX_AGENT_STEPS` | `6` | Model invocations per question, integer 1–12, including the final answer |
| `WEB_PORT` | `8501` | Valid available host TCP port; Compose/Docker validates it |

`ModelCallLimitMiddleware` stops on the next attempted call after the model invocation budget is spent, with a displayed error. A separate larger LangGraph recursion limit is a fallback for graph/middleware supersteps; it is not the user-facing step count. Tool calls themselves do not consume the model-call counter. Each model invocation is capped at `MAX_OUTPUT_TOKENS`, including thinking and any answer/tool-call tokens. Questions and search queries are capped at 1000 characters and calculator expressions at 200 characters. Calculator magnitude is limited to 1e15 and decimal precision to 28 significant digits. Increase context or start a new chat when the context guard stops a long exchange.

Rerun setup after changing either model, chunk settings or Markdown content. Model/document configuration mismatch invalidates the index. Other inference settings, including thinking and token budgets, take effect on restart. A different embedding family may require adapting the Qwen-specific query instruction. The supported lightweight alternative changes only `CHAT_MODEL=qwen3.5:2b` in configuration; no source change or model selector is needed.

Selected stable releases (all dependency versions, including transitives, are in the real generated `uv.lock`):

| Component | Pinned version/tag |
|---|---|
| Python image | `python:3.12.12-slim-bookworm` |
| uv image | `ghcr.io/astral-sh/uv:0.13.14` |
| Ollama image | `ollama/ollama:0.40.22` |
| LangChain | `1.6.0` |
| langchain-ollama | `1.2.0` |
| langchain-chroma | `1.2.0` |
| langchain-text-splitters | `1.2.0` |
| Streamlit | `1.68.0` |
| Chat model | `qwen3.5:4b` |
| Embedding model | `qwen3-embedding:0.6b` |

The default is [Qwen3.5-4B](https://ollama.com/library/qwen3.5:4b), restored after the Nanbeige trial produced missing replies in local use. It uses the earlier non-thinking profile with temperature 0. The larger 16,384-token context and 2048-token output cap are retained for saved-chat history and tool results. The Qwen release packages temperature 1, so leaving `TEMPERATURE` blank would restore that higher model default; use an explicit value for lower sampling. `THINKING=true` remains available, but reasoning consumes the output budget and can substantially increase CPU latency. These are functional demo settings, not benchmark settings. Changing either model requires setup to rebuild the configuration marker.

These image tags have ARM64 and x86-64 manifests. Model tags remain upstream-mutable: setup reuses existing local weights rather than forcing an update. This is a package lock, not a guarantee of immutable future model weights. The app runs as UID 1000 after the entrypoint prepares its network namespace; Docker initializes the index and chat volumes from directories owned by that user.

## Use your own documents

Add, edit or delete UTF-8 `.md` files directly inside [`data/`](../data/), then rerun `./setup.sh` and `./run.sh`. Setup fully replaces the collection, reflecting edits/deletions without duplicate chunks. The ready marker is removed before rebuilding and written only on success. A failure requires a clean retry of setup. Runtime refuses missing, empty or incompatible indexes; it does not ingest silently. The mounted directory is read-only and generated data stays in the volume. Source metadata contains filenames, never absolute host paths.

The included Velmora Robotics corpus is synthetic, purpose-written test data. Its distinctive identifiers and policies are intended to be absent from original model knowledge; publication cannot guarantee their absence from future training data. The expected combined order total is absent from [`data/`](../data/).

## Privacy and offline checks

Ollama attaches only to the internal network; the app shares it and has a dedicated UI bridge with its default routes removed before application startup. `OLLAMA_NO_CLOUD=1` disables Ollama cloud functionality. Ollama concurrency and loaded-model count are each limited to one, and keep-alive is zero: chat and embeddings need not remain resident together. Chroma anonymized telemetry, LangSmith/LangChain tracing and Streamlit usage statistics are explicitly disabled. No cloud API keys, external assets or analytics are configured. Chat content and tool traces are saved in the local SQLite chat volume until you delete the conversation. They are separate from the document index; private reasoning is not saved. This single-user demo has no accounts, so anyone able to access the local app can read its saved chats.

```bash
./test.sh offline
```

This checks the host-published HTTP health endpoint, Docker's `Internal` flag and the app's absent default routes, checks that a connection to external IP `1.1.1.1:443` fails, checks Streamlit's internal health endpoint, then runs the actual retrieval/agent tests on the internal network. For a stronger manual check, disconnect the host from the internet after successful setup, stop/start with the scripts and run the same demo in the browser. Confirm that the loopback URL is reachable and tool sources appear. The single IP probe does not constitute a complete security audit.

Inspect networking and bindings with:

```bash
./common.sh ps
./common.sh config
docker network inspect local-first-llm-agent_runtime
```

Isolation depends on Docker's platform networking and must be checked on the target host; do not bypass the entrypoint or restore default routes to make the app work. This is a single-user local demo without authentication or production hardening. Documents are untrusted: the prompt tells the model to treat them as data, but a small model may follow malicious instructions or hallucinate. Loopback and telemetry settings are not a claim of absolute security.

## Hardware and platforms

CPU-first Linux containers target both ARM64 and x86-64. macOS Docker containers do not normally access Apple Metal acceleration. Allocate enough memory to Docker as well as the host. 16 GB host RAM is preferable; an 8 GB host may struggle. Try the optional 2B model if necessary, with setup rerun. No inference speed or universal laptop compatibility is promised.

Allow several GB for model downloads plus images, dependencies and Docker build cache; compressed download size, on-disk size and working RAM are different quantities. CPU response latency can be minutes, especially with thinking enabled or when model loading alternates between tools. The server readiness timeout is 180 seconds; individual model HTTP requests allow up to 600 seconds. Model downloads display progress and can be interrupted/retried; partial model blobs are managed by Ollama.

## Tests and troubleshooting

```bash
./test.sh docs     # Documentation links and license snapshot provenance
./test.sh unit     # Bash syntax, Python compile, deterministic unittest tests
./test.sh sessions # Disposable actual-model chat, app restart, then recall saved context
./test.sh smoke    # Requires setup: actual embeddings, main agent demo, missing facts
./test.sh offline  # Runtime isolation checks plus the same real-model suite
```

The smoke test invokes the **same `make_agent` and `run_agent` functions as Streamlit**. It prints the actual final answer and tool evidence, checks successful retrieval/calculation calls, retrieved facts and sources, calculator output and numeric/semantic answer values. It does not impose an exact tool sequence or prose. Real-model tests are explicitly skipped in `unit` mode. Unit mode also checks SQLite reopen/isolation/deletion, complete-pair history trimming and the sidebar through Streamlit AppTest using a clearly isolated fake runner. `sessions` mode uses the actual `make_agent`/`run_agent` path: it saves a disposable chat, stops/starts the app, opens the same SQLite conversation from a new container and checks that the model recalls the name supplied before restart. The test removes its own chat after the recall check; it does not delete user conversations. CPU tests can take time; small-model reliability is probabilistic. Run real-model checks while the chat is idle: tests and browser requests share the same serial Ollama worker, so simultaneous use queues requests and increases latency.

- **Docker unavailable:** install/start Docker manually and ensure `docker info` and `docker compose version` work. Scripts never install host software, use sudo or start Docker Desktop.
- **Missing image, model, changed documents or incompatible index:** rerun setup. It can require internet even when weights are present. Check available disk space and model tags. `ollama show` validates local models without downloading them.
- **Memory pressure or container exit:** increase Docker memory, close other memory-heavy apps or select 2B in `.env`, then rerun setup. Model weight size is not total RAM usage.
- **Port occupied:** set `WEB_PORT` in `.env` to an available port and run again. The printed URL reflects Docker's actual mapping.
- **Wrong answer or missing tool call:** inspect trace arguments, returned passages and sources. Run the retrieval smoke test. Try a fresh chat, verify the default configuration, inspect context limits and adjust the general prompt/schema only if actual evidence warrants it. Never hardcode the demo answer or force a fixed tool route.
- **Step/context/output limit:** clear chat, ask a shorter question, or adjust the documented limits. An empty/truncated final response is surfaced as an error when detectable.
- **Logs/restart:** `./common.sh logs --tail 100 app ollama`, then `./stop.sh` and `./run.sh`. Streamlit health confirms HTTP readiness; it does not prove a browser chat or model answer works.

To permanently remove **all saved conversations** while keeping models and the document index:

```bash
./clear-chats.sh
./run.sh
```

The script stops the app first, deletes chats and their turns, checkpoints SQLite and reclaims database pages. It leaves the app stopped until you run it again. It does not erase external backups or provide a forensic secure-erasure guarantee.

Destructive reset, only when you intend to delete **this app's downloaded models, document index and all saved chats**:

```bash
./common.sh --profile setup down -v
./setup.sh
```

## Scope and limitations

Markdown only, small corpus, approximate context accounting, no reranking, cross-chat semantic memory, automatic conversation summaries, uploads, web access or autonomous work. Conversation transcripts persist locally, but the model only receives the recent history that fits its context. No authentication, multi-user isolation or production deployment features. Safe arithmetic is bounded and does not provide unlimited precision mathematics. Model failures and document prompt injection remain possible. Temperature zero reduces sampling variation but does not guarantee identical runs or correct answers.

Official references: [Ollama](https://docs.ollama.com/), [Qwen3.5 tags](https://ollama.com/library/qwen3.5), [Qwen3 embedding tags](https://ollama.com/library/qwen3-embedding), [LangChain agents](https://docs.langchain.com/oss/python/langchain/agents), [ChatOllama](https://docs.langchain.com/oss/python/integrations/chat/ollama), [Chroma integration](https://docs.langchain.com/oss/python/integrations/vectorstores/chroma), [Streamlit](https://docs.streamlit.io/), [uv](https://docs.astral.sh/uv/), [Docker Compose](https://docs.docker.com/compose/).
