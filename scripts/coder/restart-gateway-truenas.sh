#!/usr/bin/env bash
# Restarts the TrueNAS OpenClaw Gateway between coder passes only (owner decision
# 29/11/2026: homelab restarts are pre-approved, the Gateway outside pass windows).
# A restart kills every running cron run, so it is refused while any job runs or
# starts within 5 minutes. Usage: restart-gateway-truenas.sh [check|apply].
# check is read-only; exit 3 = inside a pass window, exit 4 = not healthy after apply.
set -euo pipefail
mode=${1:-check}
remote() { ssh -o BatchMode=yes truenas "$@"; }

window=$(remote "sudo -n docker exec openclaw-gateway node openclaw.mjs cron list --json --timeout 60000" \
  | python3 -c '
import json, sys, time
raw = sys.stdin.read()
jobs = json.loads(raw[raw.index("{"):]).get("jobs", [])
states = [(j.get("name", "?"), j.get("state") or {}) for j in jobs if j.get("enabled", True)]
running = [name for name, s in states if s.get("runningAtMs")]
if running:
    print("busy running=" + ",".join(running))
    sys.exit()
upcoming = sorted((s["nextRunAtMs"], name) for name, s in states if s.get("nextRunAtMs"))
left = int((upcoming[0][0] - time.time() * 1000) / 1000) if upcoming else 10**9
nxt = upcoming[0][1] if upcoming else "none"
print(("busy" if left < 300 else "free") + f" next={nxt} in={left}s")
')
echo "pass_window=${window}"
[[ "${window}" == free* ]] || exit 3
[[ "${mode}" == apply ]] || exit 0

remote "sudo -n docker restart -t 60 openclaw-gateway" >/dev/null
for _ in $(seq 36); do
  health=$(remote "sudo -n docker inspect -f '{{.State.Health.Status}}' openclaw-gateway" || true)
  if [[ "${health}" == healthy ]]; then
    echo "gateway_health=healthy"
    exit 0
  fi
  sleep 5
done
echo "gateway_health=${health:-absent}"
exit 4
