# Verification and model trials

## Publication documentation and source-attribution fix — 12 December 2026

The app now owns provenance labels. Model-written Sources/References footers are removed from new answers, display of older saved replies, and replayed chat history. Retrieved document names come only from successful `search_documents` execution records; calculator-only output is labeled separately. Without retrieved documents, the UI says **General knowledge or chat context — no local documents retrieved.** This does not claim that general-knowledge facts are correct, or that every statement is supported by a retrieved passage.

The full `./test.sh offline` suite passed all **28 checks**, including the exact Messi question, removal of an invented `biography.md` footer through the real answer path, suppression of older saved footers in the UI/history, and provenance based on successful tool records. The actual order demo searched the three expected documents, calculated `137.40 * 3 + 18.70`, and returned **EUR 430.90** and **19 months**. Its test now also rejects inconsistent amounts that lack retrieved or calculator evidence. The existing model tool-use prompt is retained; source attribution is enforced by application code.

`./test.sh sessions` passed again with the real Qwen agent, recalling **Tessa QL-47** after an app restart and deleting only its disposable test chat. In the live browser, the reported saved conversation showed the correct retrieved-document labels for the order answer and no invented filename on the Messi answer. Existing conversations were preserved.

The root README now maps the repository contents, with a separate quickstart and technical reference. `./test.sh docs` passed required-file, local-link, code-fence and license-provenance checks. `./licenses.sh --check` regenerated and matched the full license bundle for **119 installed Python distributions** and **130 base-image notice/license files**, with **323 notices** in total. Versioned upstream supplements and SHA-256 checksums cover missing wheel licenses, uv, Ollama, the default Qwen models and the full MPL-2.0 text. The application image includes the root MIT license, third-party notice and full bundle. This is an ARM64 snapshot; other distributed images need their own notice refresh.

## Qwen refresh with saved chats and dark theme — 12 December 2026

The restored defaults are `qwen3.5:4b`, `THINKING=false`, temperature 0, context 16384 and output cap 2048. Setup reused the downloaded Qwen models and rebuilt four document chunks. The native Streamlit dark theme lives in `.streamlit/config.toml` and is copied into the locked image.

`./test.sh unit` passed 20 deterministic/database/UI checks and explicitly skipped four real-model checks. `./test.sh offline` then passed all 24 checks, including actual retrieval, scratch reindex edits/deletions, missing-information behavior and the main agent demo. The actual demo called `search_documents` and `calculate("137.40 * 3 + 18.70")`, returned EUR 430.90 and a 19-month warranty, and cited all three source files. External TCP and DNS probes were blocked, and the host HTTP endpoint was reachable.

`./test.sh sessions` saved a disposable conversation, restarted the app and successfully recalled **Tessa QL-47** from SQLite using the real Qwen agent, then deleted that test conversation. Sidebar regressions cover duplicate saved titles, drafts that create no database rows until the first message, reopening/continuing/renaming/deleting, invalid chat URLs, and reading saved chats when inference is unavailable. The clear-database regression checks cascading deletion, reopening an empty database, repeat cleanup and rejection of a late reply from a deleted chat. A live browser check also verified the theme, first-message creation with a real Qwen reply, opening a new draft, switching back and reopening the saved URL after reload. The disposable browser chat was removed before handoff.

## Earlier Nanbeige session trial (historical)

The earlier session-enabled build used Nanbeige thinking mode with no explicit temperature override. The packaged model default is 0.6, confirmed both from Ollama model parameters and the inference sampler logs. The frozen dependencies are unchanged; SQLite comes from Python's standard library.

`./test.sh unit` ran 22 checks: 18 deterministic/database/UI checks passed and four real-model RAG tests were explicitly skipped. Coverage includes saved-chat isolation and reopen, error/unfinished turns, deletion with an in-flight reply, title/ID handling, bounded whole-pair history, duplicate sidebar titles, new/switch/rename/delete actions, and reading saved chats while the agent is unavailable. Headless UI checks use an isolated fake runner and temporary databases; those are not reported as model-inference tests.

`./test.sh sessions` also passed with the real `make_agent` / `run_agent` path: it saved a supplied name, stopped and started the app container, loaded the conversation from SQLite in a new container, and received the actual answer **Tessa QL-47**. The test removed only its disposable chat afterward. The document/model volumes were retained. This verifies selected-session context across an app restart; it does not claim semantic recall across different chats or unlimited long-conversation memory. The older RAG verification records below remain separate from this session test. The live browser was also checked for creating, renaming, switching, reopening after reload and deleting a disposable chat, including duplicate titles. A selection reset found during browser QA was corrected using buttons keyed by the saved chat IDs. The disposable UI checks were removed, leaving a fresh chat ready to use.


## Nanbeige4.3-3B thinking trial at temperature 1.0

The tested thinking trial on 12 December 2026 used `nanbeige/Nanbeige4.3-3B:q6_k` (Ollama ID `95ecc11a4b6b`), `THINKING=true`, a 16K context, a 2048-token per-call output cap and temperature 1.0. Temperature was subsequently changed to the packaged model default (0.6); the real-model results below describe the prior 1.0 run and have not been repeated at 0.6. The Ollama/Python images and locked dependencies are unchanged. The existing embedding model is reused, and setup rebuilt the four document chunks for the new chat-model marker.

Eight deterministic tests passed, with four real-model tests explicitly skipped in unit mode. The thinking-mode main demo also passed on the isolated runtime: two actual searches returned `products.md`, `shipping.md` and `warranty.md`; `calculate("3 * 137.40")` returned `412.20` and `calculate("412.20 + 18.70")` returned `430.90`. The answer stated EUR 430.90 and a 19-month warranty, with all three citations. The test confirmed a nonempty native reasoning channel without printing its contents. The UI shows “Thinking enabled”; raw reasoning remains hidden. External TCP and DNS probes were blocked, and host HTTP access succeeded.

The thinking-mode missing-information check also passed: the model searched and acknowledged that the documents do not identify a CEO. The full 12-test run was stopped during the subsequent scratch reindex check because simultaneous browser requests were queueing on the same single CPU inference worker. No assertion had failed, but the scratch reindex and standalone retrieval tests did not complete in this Nanbeige run; the previous Qwen record below covers those unchanged embedding/index paths. The later Qwen refresh above completed the full offline suite.

The first non-thinking test run was interrupted when thinking mode was requested, so it is not counted as a completed Nanbeige non-thinking acceptance run. CPU thinking can take several minutes; no speed comparison or broad benchmark claim follows from this functional trial. This historical trial did not become the current default.

## Previous Qwen3.5-4B baseline

Tested on 12 December 2026 on a macOS Apple Silicon host, Docker Engine 29.4.0, Compose 5.1.1 and Bash 3.2.57. The Docker Linux ARM64 VM had 14 CPUs and about 7.7 GiB of RAM. This is a functional check, not a performance benchmark.

- The real uv lock resolved 122 packages; the frozen image build, Python compile, Bash syntax and executable-permission checks passed.
- Deterministic mode passed seven tests and explicitly skipped four real-model tests.
- The full smoke suite passed all 11 tests, including actual embedding retrieval, missing CEO information, repeated indexing without duplication, and changed/deleted scratch documents.
- Repeated setup reused both models and rebuilt four chunks. Stop/start preserved models and the index. Downloaded tags were `qwen3.5:4b` (local ID `d8b0f5e9760c`, about 3.3 GB) and `qwen3-embedding:0.6b` (local ID `ac6da0dfba84`, about 639 MB).
- The final offline suite passed all 11 tests as well. In the actual browser, the main question displayed the correct answer and expandable successful search/calculator panels, including arguments, results and all three source filenames. Clear chat removed both messages and traces. A normal greeting returned a response without tools.
- Host HTTP access succeeded on `127.0.0.1:8501`, with no published Ollama port. The internal-network flag and missing app default routes were inspected; external TCP connection and external DNS lookup probes failed as intended. Streamlit ran as UID 1000 with zero effective/bounding capabilities and `NoNewPrivs=1`.

The observed main tool trace on the final prompt used `search_documents("Tern-X17 robot price shipping warranty Germany")`, returning `products.md`, `warranty.md` and `shipping.md`, followed by `calculate("137.40 * 3 + 18.70")`, returning `430.90`. The actual final answer stated EUR 430.90, 19 months from purchase, and cited all three filenames. Early prompt variants omitted citations or skipped calculation; the final general tool-use instruction was strengthened and the acceptance tests rerun. These observations do not guarantee reliability on every question or model run. The scratch reindex tests can emit an upstream HTTP-client `ResourceWarning` during garbage collection; their assertions pass.

Not yet verified: native Linux/x86-64 execution, the optional 2B model, a different host port, or physically disconnecting the host's internet connection. Multi-architecture base-image manifests were inspected, but that is not an x86-64 runtime test. Follow the quick start and offline/browser checks on each target platform.


[Overview](../README.md) · [Quickstart](quickstart.md) · [Technical reference](reference.md)
