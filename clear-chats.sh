#!/usr/bin/env bash
# Explicit destructive operation: clear conversations, retaining models and documents.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"
prerequisites
artifacts
[ "$#" -eq 0 ] || fail 'Usage: ./clear-chats.sh (permanently deletes all saved chats)'
# Stop active inference before deleting; leave the app stopped until ./run.sh.
dc stop app
dc run --rm --no-deps --pull never app python sessions.py --clear
printf 'Models and document index retained. Run ./run.sh to reopen the app.\n'
