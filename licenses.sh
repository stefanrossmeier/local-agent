#!/usr/bin/env bash
# Explicit online maintenance; application data is never mounted in this container.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"
prerequisites
artifacts
case "${1:-}" in
  '') mode=update ;;
  --check) mode=check ;;
  *) fail 'Usage: ./licenses.sh [--check]' ;;
esac
[ "$#" -le 1 ] || fail 'Usage: ./licenses.sh [--check]'
staging="$(mktemp -d "${TMPDIR:-/tmp}/local-agent-licenses.XXXXXX")"
trap 'rm -rf "$staging"' EXIT
printf 'Collecting installed notices and fetching checksum-pinned upstream license texts…\n'
docker run --rm --pull never --network bridge --entrypoint python \
  --user 1000 --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:size=32m \
  --mount "type=bind,src=$ROOT/scripts,dst=/maintenance,readonly" \
  --mount "type=bind,src=$ROOT/third_party,dst=/config,readonly" \
  --mount "type=bind,src=$ROOT/uv.lock,dst=/uv.lock,readonly" \
  local-first-llm-agent:local /maintenance/collect_licenses.py > "$staging/notices.tar"
# Extract only after collection succeeds, so a failed refresh leaves prior notices intact.
tar -xf "$staging/notices.tar" -C "$staging"
for name in README.md THIRD_PARTY_LICENSES.txt manifest.json; do
  if [ "$mode" = check ]; then
    cmp -s "$staging/third_party/$name" "$ROOT/third_party/$name" ||
      fail "third_party/$name is stale; review and run ./licenses.sh, then rebuild the image."
  else
    cp "$staging/third_party/$name" "$ROOT/third_party/$name"
  fi
done
printf 'Third-party license bundle %s complete.\n' "$mode"
