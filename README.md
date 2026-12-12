# Local Agent

A standalone app, extracted from the [local-first-llm experiment](https://github.com/stefanrossmeier/local-first-llm/tree/66c7fa5/experiments/local-agent). This repository is private during development. Follow-up work is tracked in [TODO.md](TODO.md).

A small educational chatbot with **one LangChain agent and two real tools**: local Markdown search and a safe decimal calculator. Nanbeige4.3-3B decides when to call each tool through Ollama's native tool-calling API. Streamlit shows the answer and the actual tool arguments, results and retrieved source filenames. A sidebar saves local conversations so you can reopen and continue them later.

Everything runs in Linux containers on the CPU. No host Python, uv, Ollama, GPU or API key is required. Initial setup needs internet for images, Python packages and model weights. Subsequent operation uses an isolated Docker network without external egress.

## Quick start

Install Docker Desktop, or Docker Engine with Compose v2 or newer, and have Bash available (macOS Bash 3.2 works). Start the Docker daemon yourself. Allow adequate Docker memory and disk space; 8 GB host RAM can be tight, and 16 GB is preferable for the default Nanbeige model plus Docker and other applications.

```bash
git clone https://github.com/stefanrossmeier/local-agent.git
cd local-agent
./setup.sh
./run.sh
```

Open <http://localhost:8501>. Stop with:

```bash
./stop.sh
```

Setup builds the locked application image, downloads missing models, rebuilds the document index, then stops the experiment's containers. Repeating setup reuses present models and replaces the tiny index. Run never pulls images, installs packages or downloads models. It validates models and the existing index before starting the UI. Health checks verify server readiness, not that a CPU inference has completed.

Named volumes `local-first-llm-agent_models`, `local-first-llm-agent_index` and `local-first-llm-agent_chats` preserve model weights, Chroma data and SQLite chat history across stop/start. The scripts retain the historical Docker project name `local-first-llm-agent` so the standalone checkout reuses existing models, indexes and saved chats without copying or deleting volumes. The image tag keeps the same prefix for compatibility. These resource names do not depend on the checkout directory. Run one checkout/instance at a time; the former experiment checkout must not run alongside this app.

## Try the demonstration

Submit this exact question:

> I want to order three Tern-X17 robots for delivery to Germany. What is the total cost including shipping, and how long is the warranty?

Expected output (acceptance values, not a measured transcript):

| Item | Expected result |
|---|---:|
| Three robots at €137.40 each | €412.20 |
| German shipping, merchandise subtotal below €500 | €18.70 |
| Total including shipping | **€430.90** |
| Robot warranty | **19 months** |

A successful demonstration includes actual `search_documents` and `calculate` executions. Expand the tool panels: the retrieved evidence must include `products.md`, `shipping.md` and `warranty.md`. The answer should cite these files. The model may search more than once or calculate in several steps; wording and behavior can vary with sampling and context. The expected total exists only in documentation/tests, never the system prompt or indexed corpus.

For a secondary missing-information check, ask who the CEO of Velmora Robotics is. The supplied documents do not say; the model should acknowledge that after searching.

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
        Chat[Nanbeige4.3 3B Q6_K]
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

The sidebar lists saved conversations, newest first. **New chat** starts a separate conversation; select a saved title to reopen it, or use **Rename** and **Delete chat**. The selected chat ID is in the local URL, so reloading that URL restores the same conversation. Chats and tool traces survive browser reloads and container restarts. Data stays in `/sessions/chats.sqlite3` on the separate `chats` volume; rebuilding the document index does not erase it. No current in-memory test chat is migrated from earlier versions.

The full transcript stays on disk, while the model receives recent successful user/final-answer pairs from **only the selected conversation**, in chronological order. Whole pairs are kept within half the available context, leaving room for the current question's reasoning and tools. Older saved messages remain visible but may fall outside the model's context; this first version does not summarize or search across chats. Previous tool traces and private reasoning are not replayed from storage. Native reasoning within the current question remains available across that question's tool calls and is never saved to SQLite or shown in the UI. The token guard also counts this reasoning and reserves space for the system/tool schemas and configured output; its accounting is approximate, not an exact tokenizer guarantee.

A question is saved before inference. If the app is interrupted before saving a reply, the transcript marks that request as unfinished; resend it to try again. This is completed-conversation persistence, not resumption of an interrupted model/tool execution. A deleted conversation stays deleted even if an old in-flight response arrives. Saved chats remain readable when the model or document index is unavailable.

## Code and scripts

| File | Responsibility |
|---|---|
| `rag.py` | Small settings validator, local-model checks, explicit index build and retrieval |
| `agent.py` | Safe arithmetic, exactly two tools, `ChatOllama`/`create_agent`, bounded execution and extraction of real tool traces |
| `app.py` | Native Streamlit chat, saved-chat sidebar, errors and tool expanders |
| `sessions.py` | SQLite schema and operations for chat titles, questions, answers and tool traces |
| `common.sh` | Shared Compose invocation, prerequisites, artifact/host-HTTP checks and direct Compose wrapper |
| `entrypoint.sh` | Remove app default routes, then permanently drop root and capabilities |
| `setup.sh` | Download/build online, acquire models, rebuild index, stop containers |
| `run.sh` / `stop.sh` | Start from existing artifacts with bounded health waits / stop preserving volumes |
| `test.sh` | Repeatable syntax, compile, unit, real-model and isolation checks |
| `tests/test_demo.py` | Calculator/configuration and actual model/retrieval checks |
| `tests/test_sessions.py` | SQLite/history tests, headless sidebar tests and a real-model restart check |

The core construction is `create_agent(model=ChatOllama(..., reasoning=cfg["THINKING"]), tools=[search_documents, calculate], ...)`. Search results carry filenames both in model-facing JSON and in tool artifacts. The UI renders those artifacts, not just citations the model writes. It never displays reasoning metadata or intermediate AI prose. On failures it preserves completed tool evidence and shows an error rather than an invented answer.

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
| `CHAT_MODEL` | `nanbeige/Nanbeige4.3-3B:q6_k` | Publisher's recommended Q6_K quantization |
| `EMBEDDING_MODEL` | `qwen3-embedding:0.6b` | Nonempty local embedding tag |
| `THINKING` | `true` | `true` / `false`; native Ollama thinking, hidden from the UI |
| `CONTEXT_LENGTH` | `16384` | Integer 2048–32768; includes reasoning and tool results |
| `MAX_OUTPUT_TOKENS` | `2048` | Per-model-call reasoning plus output; 128–8192 and at most context minus 1024 |
| `TEMPERATURE` | blank | Use the model's packaged default (Nanbeige Q6_K: 0.6); optional finite override 0–2 |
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
| Chat model | `nanbeige/Nanbeige4.3-3B:q6_k` |
| Embedding model | `qwen3-embedding:0.6b` |

The current chat model is the publisher's [Nanbeige4.3-3B Q6_K Ollama release](https://ollama.com/nanbeige/Nanbeige4.3-3B:q6_k), selected from the [official GGUF deployment guide](https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF). Its 3,722,832,480-byte model blob matches the publisher's Q6_K SHA-256 `5d89fb9600b8ffa82a5291f13b5f1f7f6a3ff38d1c6158668621fbbff4bfca1c` at Hugging Face revision `fe50591c889c2beeb957f0bc39a9bec23783846f`. Ollama 0.40.22 reports `quantization_level=Q4_K_M` for this artifact despite identifying its parent as `Nanbeige4.3-3B-Q6_K.gguf`; the tier was verified using the official filename, byte size and matching SHA-256 rather than that summary field. The model name refers to 3B non-embedding parameters. No claim is made here about outperforming other models; this demo checks its actual tool use on the supplied task.

The current local trial enables native thinking, a 16,384-token context and a 2048-token output cap per model invocation. Thinking consumes that output budget too. Temperature is left unset so Ollama uses the model's packaged default, currently 0.6 for this Nanbeige release; the model also supplies top-p 0.95 and top-k 20. A numeric `TEMPERATURE` in `.env` explicitly overrides that default. Context/output limits are deliberately smaller than the publisher's benchmark recipe for this CPU demo. Thinking can substantially increase latency and context memory; this is not a benchmark-equivalent configuration. Set `THINKING=false` in `.env` and restart to compare non-thinking mode, or adjust `MAX_OUTPUT_TOKENS` if the reasoning exhausts the response budget. `qwen3.5:4b` remains available as the previous baseline through `.env`; `qwen3.5:2b` remains an optional smaller fallback. Changing the chat model still requires setup to rebuild the configuration marker.

These image tags have ARM64 and x86-64 manifests. Model tags remain upstream-mutable: setup reuses existing local weights rather than forcing an update. This is a package lock, not a guarantee of immutable future model weights. The app runs as UID 1000 after the entrypoint prepares its network namespace; Docker initializes the index and chat volumes from directories owned by that user.

## Use your own documents

Add, edit or delete UTF-8 `.md` files directly inside `data/`, then rerun `./setup.sh` and `./run.sh`. Setup fully replaces the collection, reflecting edits/deletions without duplicate chunks. The ready marker is removed before rebuilding and written only on success. A failure requires a clean retry of setup. Runtime refuses missing, empty or incompatible indexes; it does not ingest silently. The mounted directory is read-only and generated data stays in the volume. Source metadata contains filenames, never absolute host paths.

The included Velmora Robotics corpus is synthetic, purpose-written test data. Its distinctive identifiers and policies are intended to be absent from original model knowledge; publication cannot guarantee their absence from future training data. The expected combined order total is absent from `data/`.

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

Destructive reset, only when you intend to delete **this experiment's downloaded models, document index and all saved chats**:

```bash
./common.sh --profile setup down -v
./setup.sh
```

## Verification record

### Saved conversations and model-default temperature

The session-enabled build uses Nanbeige thinking mode with no explicit temperature override. The packaged model default is 0.6, confirmed both from Ollama model parameters and the inference sampler logs. The frozen dependencies are unchanged; SQLite comes from Python's standard library.

`./test.sh unit` ran 22 checks: 18 deterministic/database/UI checks passed and four real-model RAG tests were explicitly skipped. Coverage includes saved-chat isolation and reopen, error/unfinished turns, deletion with an in-flight reply, title/ID handling, bounded whole-pair history, duplicate sidebar titles, new/switch/rename/delete actions, and reading saved chats while the agent is unavailable. Headless UI checks use an isolated fake runner and temporary databases; those are not reported as model-inference tests.

`./test.sh sessions` also passed with the real `make_agent` / `run_agent` path: it saved a supplied name, stopped and started the app container, loaded the conversation from SQLite in a new container, and received the actual answer **Tessa QL-47**. The test removed only its disposable chat afterward. The document/model volumes were retained. This verifies selected-session context across an app restart; it does not claim semantic recall across different chats or unlimited long-conversation memory. The older RAG verification records below remain separate from this session test. The live browser was also checked for creating, renaming, switching, reopening after reload and deleting a disposable chat, including duplicate titles. A selection reset found during browser QA was corrected using buttons keyed by the saved chat IDs. The disposable UI checks were removed, leaving a fresh chat ready to use.


### Nanbeige4.3-3B thinking trial at temperature 1.0

The tested thinking trial on 12 December 2026 used `nanbeige/Nanbeige4.3-3B:q6_k` (Ollama ID `95ecc11a4b6b`), `THINKING=true`, a 16K context, a 2048-token per-call output cap and temperature 1.0. Temperature was subsequently changed to the packaged model default (0.6); the real-model results below describe the prior 1.0 run and have not been repeated at 0.6. The Ollama/Python images and locked dependencies are unchanged. The existing embedding model is reused, and setup rebuilt the four document chunks for the new chat-model marker.

Eight deterministic tests passed, with four real-model tests explicitly skipped in unit mode. The thinking-mode main demo also passed on the isolated runtime: two actual searches returned `products.md`, `shipping.md` and `warranty.md`; `calculate("3 * 137.40")` returned `412.20` and `calculate("412.20 + 18.70")` returned `430.90`. The answer stated EUR 430.90 and a 19-month warranty, with all three citations. The test confirmed a nonempty native reasoning channel without printing its contents. The UI shows “Thinking enabled”; raw reasoning remains hidden. External TCP and DNS probes were blocked, and host HTTP access succeeded.

The thinking-mode missing-information check also passed: the model searched and acknowledged that the documents do not identify a CEO. The full 12-test run was stopped during the subsequent scratch reindex check because simultaneous browser requests were queueing on the same single CPU inference worker. No assertion had failed, but the scratch reindex and standalone retrieval tests did not complete in this Nanbeige run; the previous Qwen record below covers those unchanged embedding/index paths. Rerun `./test.sh offline` while the chat is idle before publication.

The first non-thinking test run was interrupted when thinking mode was requested, so it is not counted as a completed Nanbeige non-thinking acceptance run. CPU thinking can take several minutes; no speed comparison or broad benchmark claim follows from this functional trial. Changes are being tried locally before publication.

### Previous Qwen3.5-4B baseline

Tested on 12 December 2026 on a macOS Apple Silicon host, Docker Engine 29.4.0, Compose 5.1.1 and Bash 3.2.57. The Docker Linux ARM64 VM had 14 CPUs and about 7.7 GiB of RAM. This is a functional check, not a performance benchmark.

- The real uv lock resolved 122 packages; the frozen image build, Python compile, Bash syntax and executable-permission checks passed.
- Deterministic mode passed seven tests and explicitly skipped four real-model tests.
- The full smoke suite passed all 11 tests, including actual embedding retrieval, missing CEO information, repeated indexing without duplication, and changed/deleted scratch documents.
- Repeated setup reused both models and rebuilt four chunks. Stop/start preserved models and the index. Downloaded tags were `qwen3.5:4b` (local ID `d8b0f5e9760c`, about 3.3 GB) and `qwen3-embedding:0.6b` (local ID `ac6da0dfba84`, about 639 MB).
- The final offline suite passed all 11 tests as well. In the actual browser, the main question displayed the correct answer and expandable successful search/calculator panels, including arguments, results and all three source filenames. Clear chat removed both messages and traces. A normal greeting returned a response without tools.
- Host HTTP access succeeded on `127.0.0.1:8501`, with no published Ollama port. The internal-network flag and missing app default routes were inspected; external TCP connection and external DNS lookup probes failed as intended. Streamlit ran as UID 1000 with zero effective/bounding capabilities and `NoNewPrivs=1`.

The observed main tool trace on the final prompt used `search_documents("Tern-X17 robot price shipping warranty Germany")`, returning `products.md`, `warranty.md` and `shipping.md`, followed by `calculate("137.40 * 3 + 18.70")`, returning `430.90`. The actual final answer stated EUR 430.90, 19 months from purchase, and cited all three filenames. Early prompt variants omitted citations or skipped calculation; the final general tool-use instruction was strengthened and the acceptance tests rerun. These observations do not guarantee reliability on every question or model run. The scratch reindex tests can emit an upstream HTTP-client `ResourceWarning` during garbage collection; their assertions pass.

Not yet verified: native Linux/x86-64 execution, the optional 2B model, a different host port, or physically disconnecting the host's internet connection. Multi-architecture base-image manifests were inspected, but that is not an x86-64 runtime test. Follow the quick start and offline/browser checks on each target platform.

## Scope and limitations

Markdown only, small corpus, approximate context accounting, no reranking, cross-chat semantic memory, automatic conversation summaries, uploads, web access or autonomous work. Conversation transcripts persist locally, but the model only receives the recent history that fits its context. No authentication, multi-user isolation or production deployment features. Safe arithmetic is bounded and does not provide unlimited precision mathematics. Model failures and document prompt injection remain possible. Temperature zero reduces sampling variation but does not guarantee identical runs or correct answers.

Official references: [Nanbeige4.3-3B](https://huggingface.co/Nanbeige/Nanbeige4.3-3B), [Nanbeige official GGUF](https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF), [Ollama](https://docs.ollama.com/), [Qwen3.5 tags](https://ollama.com/library/qwen3.5), [Qwen3 embedding tags](https://ollama.com/library/qwen3-embedding), [LangChain agents](https://docs.langchain.com/oss/python/langchain/agents), [ChatOllama](https://docs.langchain.com/oss/python/integrations/chat/ollama), [Chroma integration](https://docs.langchain.com/oss/python/integrations/vectorstores/chroma), [Streamlit](https://docs.streamlit.io/), [uv](https://docs.astral.sh/uv/), [Docker Compose](https://docs.docker.com/compose/).
