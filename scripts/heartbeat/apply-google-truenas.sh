#!/usr/bin/env bash
# Owner only. Additive deployment of the reader and main skill, no cron/config changes.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ ${NABLA_RUNTIME_CHANGE_APPROVED:-} != yes ]]; then
  echo 'BLOCKED: runtime_approval_required' >&2
  exit 2
fi
# Require merged, tracked and unmodified reviewed source; no application from a draft.
reader=scripts/heartbeat/google-workspace.mjs
skill=workspaces/main/skills/nabla-google-workspace/SKILL.md
if ! git merge-base --is-ancestor HEAD origin/master ||
   ! git ls-files --error-unmatch "$reader" "$skill" >/dev/null ||
   ! git diff --quiet HEAD -- "$reader" "$skill"; then
  echo 'BLOCKED: merged_clean_source_required' >&2
  exit 2
fi
remote() { ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 truenas "$@"; }
# Run writes as the existing Gateway UID, not as root on the NAS dataset.
# Fixed destination paths; no overwriting divergent files, no secret transfer.
upload() {
  local src=$1 dest=$2
  local code='set -eu; umask 077; dir=$(dirname "$1"); mkdir -p "$dir"; tmp=$(mktemp "$dir/.nabla-google.XXXXXX"); trap "rm -f \"$tmp\"" EXIT; cat >"$tmp"; chmod 0400 "$tmp"; if test -e "$1" || test -L "$1"; then test -f "$1" && test ! -L "$1" && cmp -s "$tmp" "$1"; else ln "$tmp" "$1"; fi'
  remote "sudo -n docker exec -i --user 1000 openclaw-gateway sh -c '$code' sh '$dest'" < "$src"
}
ws=/home/node/.openclaw/workspace
upload "$reader" "$ws/scripts/google-workspace.mjs"
upload "$skill" "$ws/skills/nabla-google-workspace/SKILL.md"
echo 'GOOGLE_WORKSPACE_INSTALLED'
