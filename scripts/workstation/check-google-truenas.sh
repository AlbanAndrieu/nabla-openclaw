#!/usr/bin/env bash
# Existing owner/operator SSH path only. No local Google account fallback.
set -euo pipefail
# No private output other than the two status codes from the fixed reader.
if timeout 145s ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 truenas \
  'sudo -n docker exec --user 1000 openclaw-gateway node /home/node/.openclaw/workspace/scripts/google-workspace.mjs check' 2>/dev/null; then
  exit 0
else
  rc=$?
  echo 'UNVERIFIED: check failed (see service statuses above, if available; otherwise check SSH/Gateway/installation)' >&2
  exit "$rc"
fi
