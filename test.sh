#!/usr/bin/env bash
# Repeatable checks; no host Python, uv, curl or jq required.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"
prerequisites
artifacts
for script in "$ROOT"/*.sh; do bash -n "$script"; done
case "${1:-unit}" in
  docs)
    dc run --rm --no-deps --pull never -v "$ROOT:/repository:ro" app python /repository/scripts/check_docs.py
    ;;
  unit)
    dc run --rm --no-deps --pull never app python -X pycache_prefix=/tmp/pycache -m compileall -q app.py agent.py rag.py sessions.py tests
    dc run --rm --no-deps --pull never app python -m unittest discover -s tests -v
    ;;
  sessions)
    # A disposable real-model chat, an app restart, and recall from its saved history.
    dc up -d --no-build --pull never --wait --wait-timeout 180 ollama app
    chat_id="$(dc run --rm --no-deps --pull never app python -m tests.test_sessions --seed-real)"
    [ "${#chat_id}" -eq 32 ] || fail 'Persistence check returned an invalid chat ID.'
    case "$chat_id" in *[!0-9a-f]*) fail 'Persistence check returned an invalid chat ID.';; esac
    dc stop app
    dc up -d --no-build --pull never --wait --wait-timeout 180 app
    web_ready; printf '\n'
    dc run --rm --no-deps --pull never app python -m tests.test_sessions --resume-real "$chat_id"
    ;;
  smoke)
    dc up -d --no-build --pull never --wait --wait-timeout 180 ollama
    dc run --rm --no-deps --pull never -e REAL_MODELS=1 app python -m unittest discover -s tests -v
    ;;
  offline)
    dc up -d --no-build --pull never --wait --wait-timeout 180 ollama app
    network_id=local-first-llm-agent_runtime
    web_ready; printf '\n'
    dc exec -T app bash -c 'test -z "$(ip -4 route show default)$(ip -6 route show default)"'
    [ "$(docker network inspect "$network_id" --format '{{.Internal}}')" = true ] || fail 'Runtime network is not internal.'
    dc exec -T app python -c 'import socket; s=socket.socket(); s.settimeout(3)
try:
 s.connect(("1.1.1.1", 443))
except OSError:
 print("External TCP egress blocked.")
else:
 raise SystemExit("FAIL: external TCP egress available")
finally:
 s.close()
try:
 socket.getaddrinfo("example.com", 443)
except OSError:
 print("External DNS forwarding blocked.")
else:
 raise SystemExit("FAIL: external DNS forwarding available")'
    dc exec -T app python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8501/_stcore/health", timeout=3).read().decode())'
    dc run --rm --no-deps --pull never -e REAL_MODELS=1 app python -m unittest discover -s tests -v
    ;;
  *) fail 'Usage: ./test.sh [unit|docs|sessions|smoke|offline]';;
esac
