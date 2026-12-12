# Third-party licenses and notices

Local Agent's own code, documentation, configuration and original fictional sample documents use the [MIT license](LICENSE). The original `local-first-llm` attribution is retained. The app's license does not relicense its dependencies, model weights, container base layers or user-supplied documents.

The [full license bundle](third_party/THIRD_PARTY_LICENSES.txt) preserves the license texts, copyright notices and supplied bundled-library notices from the built application's installed Python distributions and base-image packages. It includes upstream license supplements where wheels omit them, plus uv, Ollama and the default Qwen models. The [manifest](third_party/manifest.json) records exact installed versions, source-archive URLs where supplied by the lockfile, source links and SHA-256 checksums. The [index](third_party/README.md) lists the installed Python distributions.

## Principal components

| Component | License | Upstream |
|---|---|---|
| Qwen3.5-4B chat weights | Apache-2.0 | [Model and license](https://huggingface.co/Qwen/Qwen3.5-4B/blob/main/LICENSE) |
| Qwen3-Embedding-0.6B weights | Apache-2.0 | [Official model card license declaration](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) |
| Ollama | MIT | [Pinned release license](https://github.com/ollama/ollama/blob/v0.40.22/LICENSE) |
| LangChain, its integrations and LangGraph | MIT | [LangChain](https://github.com/langchain-ai/langchain/blob/master/LICENSE), [LangGraph](https://github.com/langchain-ai/langgraph/blob/main/LICENSE) |
| Chroma | Apache-2.0 | [Upstream](https://github.com/chroma-core/chroma/blob/main/LICENSE) |
| Streamlit | Apache-2.0 | [Pinned release license](https://github.com/streamlit/streamlit/blob/1.68.0/LICENSE) |
| uv, copied into the application image | MIT OR Apache-2.0 | [MIT](https://github.com/astral-sh/uv/blob/0.13.14/LICENSE-MIT), [Apache](https://github.com/astral-sh/uv/blob/0.13.14/LICENSE-APACHE) |
| Python and Debian base-image components | Component-specific terms | Full Python license, Debian copyright files and common licenses are retained in the bundle and installed image |

This table is an overview. Transitive packages and their bundled libraries retain their own terms; consult the complete texts and manifest rather than treating this table as a replacement. Multiple-license upstream files are preserved as supplied. The full MPL-2.0 text referenced by packages such as certifi and tqdm is also included. The manifest links locked source archives for installed Python packages where available.

## What is distributed

This source repository contains application code, sample data, documentation and license/notice copies. It does not contain model weights, Python wheels, downloaded container images or chat databases. Setup downloads dependencies and models from their publishers. Their licenses continue to apply to those artifacts.

The application Dockerfile copies `LICENSE`, this notice and `third_party/` into `/app`, while installed dependencies retain their own files. Debian components also retain notices under `/usr/share/doc` and `/usr/share/common-licenses`; Python's license is under `/usr/local/lib/python3.12/LICENSE.txt`. The separate Ollama image is supplied by its publisher. If distributing a built image or model weights, preserve the applicable license/notice files and any source availability obligations for the components being distributed.

Optional or replacement models have separate publisher terms. Check them before using or redistributing those weights; the default Qwen notices do not cover every configurable model. Historical Nanbeige trials in the verification record do not bundle that model.

## Refreshing the bundle

From the repository root, after building the intended application image:

```bash
./licenses.sh
```

This explicit maintenance step needs internet. It launches a temporary container from the existing application image, reads installed package and base-image notices, and downloads only the HTTPS license files listed in [`third_party/upstream.json`](third_party/upstream.json). Downloads must match the configured SHA-256 checksums. No app data, model volume, documents, credentials or conversations are mounted. The running app and its network isolation are unchanged.

Use `./licenses.sh --check` to compare regenerated notices with the checked-in snapshot without changing files. Both modes require internet for the checksum-pinned license texts.

The command writes `third_party/THIRD_PARTY_LICENSES.txt`, `third_party/manifest.json` and `third_party/README.md` only after successful collection. It fails if an installed distribution is absent from `uv.lock`, lacks a notice/supplement, or has a different supplemental version or checksum. When changing dependencies, review upstream terms and update the versioned source/checksum configuration as needed, then regenerate and rebuild the image so it includes the new bundle. Retain all supplied copyright notices.

The checked-in snapshot records the architecture used to build it. Platform-specific wheels and system packages may differ, so regenerate for each image/platform you distribute. The bundle preserves notices supplied by those artifacts and the configured upstream sources; it is not a claim that upstream packages' own notice inventories are exhaustive.
