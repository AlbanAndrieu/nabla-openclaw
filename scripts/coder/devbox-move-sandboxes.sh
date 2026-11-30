#!/bin/sh
# Moves the named coder sandboxes into a trash dir on the same dataset (an instant rename), so the
# OpenClaw prune that runs before each pass finds nothing left to delete. Runs in the devbox, names
# on the command line, script on stdin, from scripts/coder/purge-stale-sandboxes.sh.
set -eu
root=${SANDBOX_ROOT:-/home/coder/sandboxes}
trash=${SANDBOX_TRASH:-/home/coder/.sandbox-trash}
mkdir -p "$trash"
# A rename across filesystems would copy hundreds of GB: refuse.
test "$(stat -c %d "$root")" = "$(stat -c %d "$trash")"
moved=0
for name; do
  case $name in openclaw-ssh-workspace-*) ;; *) continue ;; esac
  test -d "$root/$name" || continue
  # The sandbox OpenClaw is deleting right now stays where it is.
  pgrep -f "rm -rf -- $root/$name" >/dev/null && continue
  mv -T "$root/$name" "$trash/$name"
  moved=$((moved + 1))
done
echo "moved=$moved"
