#!/usr/bin/env bash
# Shared Compose invocation: defaults stay in .env.example, never shell-sourced.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_ARGS=(-p local-first-llm-agent --project-directory "$ROOT" -f "$ROOT/compose.yaml" --env-file "$ROOT/.env.example")
if [ -f "$ROOT/.env" ]; then COMPOSE_ARGS+=(--env-file "$ROOT/.env"); fi
dc() { docker compose "${COMPOSE_ARGS[@]}" "$@"; }
fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }
prerequisites() {
  command -v docker >/dev/null 2>&1 || fail 'Install Docker Desktop or Docker Engine with Compose v2.'
  docker info >/dev/null 2>&1 || fail 'Docker daemon unavailable. Start Docker and retry.'
  local version major
  version="$(docker compose version --short 2>/dev/null)" || fail 'Install Docker Compose v2 or newer.'
  version="${version#v}"; major="${version%%.*}"
  case "$major" in ''|*[!0-9]*) fail 'Cannot identify Compose version.';; esac
  [ "$major" -ge 2 ] || fail 'Compose v2 or newer is required.'
  dc config --quiet
}
artifacts() {
  local image
  while IFS= read -r image; do
    docker image inspect "$image" >/dev/null 2>&1 || fail "Image $image missing; run ./setup.sh."
  done < <(dc config --images)
  docker volume inspect local-first-llm-agent_models local-first-llm-agent_index >/dev/null 2>&1 ||
    fail 'Model/index volumes missing; run ./setup.sh.'
}
web_ready() {
  local address port response
  address="$(dc port app 8501)"
  case "$address" in 127.0.0.1:[0-9]*) ;; *) fail 'Docker did not publish the loopback UI port. See README networking notes.';; esac
  port="${address##*:}"
  exec 3<>"/dev/tcp/127.0.0.1/$port" || fail "UI port $port is not reachable from the host."
  printf 'GET /_stcore/health HTTP/1.0\r\nHost: localhost\r\n\r\n' >&3
  IFS= read -r -t 5 response <&3 || fail 'Host UI health request timed out.'
  exec 3<&-; exec 3>&-
  case "$response" in HTTP/*' 200 '*) ;; *) fail "Host UI health check failed: $response";; esac
  printf 'http://%s' "$address"
}
logs_on_error() {
  local status=$?
  if [ "$status" -ne 0 ]; then
    dc logs --tail 40 app ollama >&2 || true
    printf 'Command failed. Check the logs above; run ./setup.sh if models/index are missing.\n' >&2
  fi
  exit "$status"
}

# Also a Bash-safe wrapper for documented Compose inspection/reset commands.
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  prerequisites
  dc "$@"
fi
