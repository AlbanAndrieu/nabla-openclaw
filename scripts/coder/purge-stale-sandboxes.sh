#!/usr/bin/env bash
# Catch-up for the coder sandbox prune. OpenClaw 2026.10.7 prunes before creating a pass's sandbox
# and removes expired sandboxes one at a time; once #46 set idleHours to 24, ~300 expired at once
# and the 00:30 pass of 01/12 waited behind 1-3 min of rm -rf per sandbox under TrueNAS IO load.
# This takes the sandboxes OpenClaw itself would prune (`sandbox list`, same rule and config),
# renames them out of its way, then deletes them in the background at nice 19. OpenClaw still
# drops their registry entries on its next prune.
#   Usage: bash scripts/coder/purge-stale-sandboxes.sh [check|apply]
set -euo pipefail
mode=${1:-check}
cd "$(dirname "$0")/../.."

names=$(ssh -o BatchMode=yes truenas \
  'sudo -n docker exec openclaw-gateway timeout 100 node openclaw.mjs sandbox list --json 2>/dev/null' |
  python3 -c '
import json, sys, time
prune = json.load(open("deploy/truenas/openclaw.json"))["agents"]["entries"]["coder"]["sandbox"]["prune"]
raw = sys.stdin.read()
now = time.time() * 1000
for c in json.loads(raw[raw.index("{"):])["containers"]:
    if now - c["lastUsedAtMs"] > prune["idleHours"] * 3600e3 or now - c["createdAtMs"] > prune["maxAgeDays"] * 86400e3:
        print(c["containerName"], end=" ")  # one line: the names go on a remote command line
')
echo "stale=$(wc -w <<<"$names")"
[[ $mode == apply ]] || exit 0

# shellcheck disable=SC2086 # one argument per container name
ssh -o BatchMode=yes truenas "sudo -n docker exec -i -u 1001:1001 openclaw-devbox sh -s -- $names" \
  < scripts/coder/devbox-move-sandboxes.sh
ssh -o BatchMode=yes truenas \
  'sudo -n docker exec -d -u 1001:1001 openclaw-devbox nice -n 19 rm -rf -- /home/coder/.sandbox-trash'
echo "trash_delete=started"
