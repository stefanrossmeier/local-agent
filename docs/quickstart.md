# Quickstart

Run Local Agent on your computer with Docker, then reopen saved conversations whenever you return.

[Overview](../README.md) · [Technical reference](reference.md) · [Licenses](../THIRD_PARTY_NOTICES.md)

## Requirements

- Docker Desktop, or Docker Engine with Compose v2 or newer. Start Docker before running the scripts.
- Git and Bash. The scripts support macOS Bash 3.2; Windows users can run them in WSL2 with Docker integration.
- Internet access for the first setup, which downloads container images, Python packages and model weights.
- Several GB of free disk space. A host with 16 GB RAM is preferable; allocate enough memory to Docker. An 8 GB host may struggle.

No host Python, uv, Ollama, GPU or API key is needed. The app uses CPU inference in Linux containers; macOS containers do not use Apple Metal. The verified platform is macOS Apple Silicon with Docker; other platforms are not yet runtime-verified. CPU replies can take time.

## 1. Download and set up

```bash
git clone https://github.com/stefanrossmeier/local-agent.git
cd local-agent
./setup.sh
```

Setup builds from the frozen dependency lock, downloads missing models, indexes the four sample Markdown files and stops the containers. Repeating setup reuses downloaded weights and replaces the document index. It preserves saved chats.

The defaults are **Qwen3.5-4B**, thinking off, temperature 0, a 16K context and Qwen3-Embedding-0.6B. Defaults live in [`.env.example`](../.env.example). To customize, copy it to `.env` only if you do not already have that file, then edit it before setup. `.env` overrides the defaults; exported shell variables take precedence.

```bash
cp .env.example .env
# Edit .env, for example WEB_PORT=8502 or CHAT_MODEL=qwen3.5:2b.
```

Changing either model requires setup again. The optional 2B model is a smaller fallback, not a separately verified configuration. Restarting is enough for inference settings or the host port.

## 2. Start and open

```bash
./run.sh
```

Open the URL printed by the script, normally [http://127.0.0.1:8501](http://127.0.0.1:8501). Run uses existing artifacts and does not download anything. The app and Ollama run on the isolated runtime network; the UI is published only on host loopback.

Submit the included document-and-calculator demo:

> I want to order three Tern-X17 robots for delivery to Germany. What is the total cost including shipping, and how long is the warranty?

A successful answer gives **€430.90** and **19 months**, shows `products.md`, `shipping.md` and `warranty.md` as retrieved documents, and shows successful search and calculator tool panels. Expand the panels to inspect the actual arguments, results and sources. The model chooses its tool calls; wording can vary, and correct answers are not guaranteed.

Document labels come from actual search-tool records. Answers without retrieved documents are labeled **General knowledge or chat context**; filenames written by the model are not trusted as source metadata.

For a missing-information check, ask who the CEO of Velmora Robotics is. The supplied documents do not identify a CEO.

## 3. Save and continue a chat

Your first message creates a saved conversation, titled from that message. **New chat** opens an unsaved draft, so repeated clicks do not create empty records. Select a saved title in the sidebar to return to it. Under **Chat settings**, rename or delete that conversation.

The chat ID stays in the URL; reloading it restores the conversation. Transcripts and tool traces survive container restarts. The model receives only the selected chat's recent history that fits its context. Older messages remain visible but may no longer fit; there is no recall across different chats.

This is a local single-user app without accounts. Anyone with access to the app can read its chats. Private model reasoning is neither displayed nor stored.

## 4. Stop and return later

```bash
./stop.sh
./run.sh
```

Stopping preserves models, the document index and saved conversations in separate Docker volumes. Rebuilding the document index also preserves chats. Keep one checkout/instance running at a time: Docker resources retain the historical `local-first-llm-agent` prefix for compatibility.

## Use your own documents

Add, edit or remove UTF-8 `.md` files directly inside [`data/`](../data/), then run:

```bash
./setup.sh
./run.sh
```

Setup fully replaces the index, including edits and deletions. The sample company and product data are fictional. Avoid committing private documents to your fork; the supplied `data/` files are tracked by Git.

## Check or troubleshoot

```bash
./test.sh unit      # Deterministic code, database and UI checks
./test.sh offline   # Actual model/tool checks plus runtime isolation probes
./test.sh sessions  # Actual saved-history recall across an app restart
./common.sh logs --tail 100 app ollama
```

Run real-model checks while the chat is idle; browser requests and tests share one Ollama worker. If models or the index are missing or incompatible, run setup again. If the port is occupied, edit `WEB_PORT` in `.env` and run again. For memory pressure, increase Docker's memory allocation or try the smaller model after rerunning setup.

## Remove saved conversations

This permanently removes **all** chat titles, messages and tool traces. It keeps downloaded models and the document index, and leaves the app stopped:

```bash
./clear-chats.sh
./run.sh
```

For full configuration ranges, networking details, test modes and a complete volume reset, see the [technical reference](reference.md). Model and dependency terms are in the [third-party notices](../THIRD_PARTY_NOTICES.md); the application's own code and documentation use the [MIT license](../LICENSE).
