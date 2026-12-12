# Local Agent

**Big ideas. Local roots.**

A small local AI chatbot with saved conversations, document search and a calculator. Qwen3.5-4B runs through Ollama; one LangChain agent chooses between two real tools. Streamlit shows the answer, tool arguments, results and source filenames in a dark interface.

![Local Agent with its dark interface and saved-conversation sidebar](docs/images/local-agent.png)

[Quickstart](docs/quickstart.md) · [Technical reference](docs/reference.md) · [Verification](docs/verification.md) · [Licenses](THIRD_PARTY_NOTICES.md)

## Start here

Install and start Docker Desktop, or Docker Engine with Compose v2 or newer. Have Git and Bash available. A host with 16 GB RAM is preferable, with enough memory allocated to Docker and several GB of free disk space.

```bash
git clone https://github.com/stefanrossmeier/local-agent.git
cd local-agent
./setup.sh
./run.sh
```

Open the printed URL, normally [http://127.0.0.1:8501](http://127.0.0.1:8501). Stop with `./stop.sh`. The [quickstart](docs/quickstart.md) covers the demo, saved chats, configuration, custom documents and troubleshooting.

Initial setup needs internet for images, packages and model weights. After setup, runtime uses an isolated Docker network without external egress. No host Python, uv, Ollama, GPU or API key is required. Everything runs in Linux containers on the CPU.

## What it does

- Searches your local Markdown documents and shows the retrieved filenames.
- Executes bounded arithmetic using a decimal calculator rather than Python `eval`.
- Saves separate conversations in SQLite, with rename, reopen, continue and delete controls.
- Keeps model weights, the document index and chat history in separate Docker volumes.

The default chat model is `qwen3.5:4b`, with thinking off, temperature 0 and a 16K context. Retrieval uses `qwen3-embedding:0.6b` and embedded Chroma. Defaults live in `.env.example`; optional `.env` overrides them. The dark theme lives in `.streamlit/config.toml`. Repeated operations have scripts; the app does not download or rebuild its index during chat.

Try this with the fictional sample documents:

> I want to order three Tern-X17 robots for delivery to Germany. What is the total cost including shipping, and how long is the warranty?

The expected result is **€430.90** and a **19-month warranty**, with actual search/calculator panels and verified retrieved-document labels. See the [verification record](docs/verification.md) for observed results and platform limits.

## Repository contents

| Path | Contents and purpose |
|---|---|
| `app.py` | Streamlit chat, sidebar, persisted conversation selection, errors and tool panels |
| `agent.py` | One LangChain agent, native tool calls, safe calculator, context limits and real trace extraction |
| `rag.py` | Validated settings, model checks, document indexing and retrieval |
| `sessions.py` | SQLite schema, conversation operations and explicit database cleanup |
| `compose.yaml` | Two runtime services, setup-only model downloader, networks and persistent volumes |
| `Dockerfile` / `entrypoint.sh` | Frozen application image; network preparation and permanent drop to a non-root user |
| `.env.example` | Documented default model, inference, retrieval and host-port settings |
| `.streamlit/config.toml` | Native dark theme and colors, without external assets |
| `pyproject.toml` / `uv.lock` | Project metadata, direct dependency pins and the full resolved Python dependency lock |
| `common.sh` | Shared Compose/configuration wrapper, prerequisites and readiness checks |
| `setup.sh` | Online image/dependency setup, model acquisition and explicit index rebuild |
| `run.sh` / `stop.sh` | Start from existing artifacts / stop while preserving data |
| `clear-chats.sh` | Permanently remove all saved conversations, retaining models and index |
| `test.sh` / `scripts/check_docs.py` | Unit, documentation, smoke, offline-isolation and session-restart checks |
| `licenses.sh` / `scripts/collect_licenses.py` | Refresh the full third-party license bundle from the built image and pinned upstream notices |
| `third_party/upstream.json` | Versioned upstream license sources and expected SHA-256 checksums |
| `third_party/` | Full generated license texts, package/system inventory and provenance manifest |
| `tests/test_demo.py` | Calculator/configuration tests and actual model/retrieval acceptance checks |
| `tests/test_sessions.py` / `tests/__init__.py` | SQLite/history/sidebar checks and the disposable real-model restart test; test module marker |
| `data/company.md` | Fictional company profile for the retrieval demo |
| `data/products.md` | Fictional product names, prices and specifications |
| `data/shipping.md` | Fictional shipping fees and free-shipping threshold |
| `data/warranty.md` | Fictional product and battery warranty policies |
| `docs/quickstart.md` | First run, chat workflow, configuration, custom documents and common fixes |
| `docs/reference.md` | Architecture, configuration ranges, selected versions, privacy, testing and troubleshooting |
| `docs/verification.md` | Current acceptance results, tested platforms and historical model trials |
| `docs/images/local-agent.png` | Screenshot of the app with an empty conversation database |
| `LICENSE` / `THIRD_PARTY_NOTICES.md` | Application MIT license, preserved attribution and third-party license scope |
| `.gitignore` / `.dockerignore` / `.gitattributes` | Exclude local files from Git/build context and mark generated license records for review |
| `README.md` | Project overview and repository map |

The app derives document attribution from successful search-tool records. It removes model-written source footers, including in older saved replies. Answers without retrieved documents are labeled as general knowledge or chat context; a calculator-only answer is labeled separately. A retrieved-document label records what was fetched, not a guarantee that every claim is supported.

## Checks and maintenance

```bash
./test.sh unit
./test.sh docs
./test.sh offline
./test.sh sessions
./licenses.sh --check
```

Run real-model tests while the chat is idle. `licenses.sh` is an explicit online maintenance step: it reads the built image's installed notices and fetches checksum-verified upstream license texts. It does not mount conversations, model weights or custom documents. Refresh the bundle for each target image/platform when dependencies change; details are in [third-party notices](THIRD_PARTY_NOTICES.md).

Docker resource names retain the `local-first-llm-agent` prefix so existing installations keep their volumes. Run only one checkout/instance at a time. Stop/start preserves data; `clear-chats.sh` deletes conversations. The [technical reference](docs/reference.md) explains storage and reset behavior.

## Scope

This is an educational, single-user local app. It has no authentication, multi-user isolation, uploads, web access or autonomous work. Saved transcripts persist, while only recent history from the selected conversation fits into the model context. There is no cross-chat memory or automatic summarization. Models can hallucinate, mishandle document instructions or fail to produce an answer. Temperature 0 does not guarantee correctness or identical runs.

The verified runtime is Docker on macOS Apple Silicon. ARM64 and x86-64 base images exist, but Linux/x86-64 and Windows/WSL2 execution have not yet been verified. See [verification](docs/verification.md).

## License and origin

Application source, documentation, configuration and the original fictional sample corpus are licensed under [MIT](LICENSE). Third-party software, model weights and their notices retain their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and the bundled full texts.

Local Agent was extracted from the [local-first-llm experiment](https://github.com/stefanrossmeier/local-first-llm/tree/66c7fa5/experiments/local-agent). Its original copyright notice is preserved in `LICENSE`.
