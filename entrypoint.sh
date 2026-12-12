#!/usr/bin/env bash
# Docker does not publish ports on internal-only networks. The UI bridge permits
# publishing; remove its outbound default routes before any application code runs.
set -euo pipefail
for family in -4 -6; do
  ip "$family" route flush default
  [ -z "$(ip "$family" route show default)" ] || {
    printf 'Cannot isolate runtime: default route remains.\n' >&2
    exit 1
  }
done
# Never let the application restore routes or regain root privileges.
exec setpriv --reuid=agent --regid=agent --init-groups --bounding-set=-all \
  --inh-caps=-all --ambient-caps=-all --no-new-privs "$@"
