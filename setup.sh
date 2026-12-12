#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"
prerequisites
cleanup() {
  local status=$?
  if [ "$status" -ne 0 ]; then dc --profile setup logs --tail 40 >&2 || true; fi
  # Also on interruption/failure: no second Ollama can remain using the volume.
  dc --profile setup down --remove-orphans || status=1
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
dc --profile setup down --remove-orphans
dc --profile setup pull download
dc build app
# Validate application settings before downloading potentially large models.
models="$(dc run --rm --no-deps --pull never app python -c 'from rag import settings; c=settings(); print(c["CHAT_MODEL"]); print(c["EMBEDDING_MODEL"])')"
dc --profile setup up -d --no-build --pull never --wait --wait-timeout 180 download
while IFS= read -r model; do
  if dc exec -T download ollama show "$model" </dev/null >/dev/null 2>&1; then
    printf 'Reusing model: %s\n' "$model"
  else
    dc exec -T download ollama pull "$model" </dev/null
  fi
done <<< "$models"
dc --profile setup stop download
dc --profile setup rm -f download
dc up -d --no-build --pull never --wait --wait-timeout 180 ollama
dc run --rm --no-deps --pull never app python rag.py
printf '\nSetup complete. Models and rebuilt index are persistent. Run ./run.sh next.\n'
