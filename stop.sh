#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"
prerequisites
dc down
printf 'Stopped. Model weights, document index and saved chats are preserved.\n'
