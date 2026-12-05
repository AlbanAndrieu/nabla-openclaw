#!/bin/sh
# Clones an agent repository into ./<repo> for a coder pass, from a persistent bare mirror
# in /home/coder/mirrors. The mirror sits on the sandboxes' filesystem, so git hardlinks its
# objects instead of downloading and rewriting the history on every pass. Installed in the
# devbox as /home/coder/bin/clone-repo by scripts/coder/apply-truenas.sh.
#   Usage: clone-repo <repo>
set -eu
repo=${1:?usage: clone-repo <repo>}
# Agents also pass the GitHub URL (01/12: security-audit-daily, from its message text).
repo=${repo%.git}
repo=${repo##*/}
case $repo in
  nabla-compose | fastapi-sample | nabla-site-alban | nabla-site-bababou | nabla-yubikey) ;;
  *) echo "clone-repo: $repo is not an agent repository" >&2; exit 2 ;;
esac
test -d "$repo/.git" && exit 0
url=https://github.com/AlbanAndrieu/$repo.git
mirrors=${CLONE_REPO_MIRRORS:-/home/coder/mirrors}
mirror=$mirrors/$repo.git

if ! test -d "$mirror"; then
  mkdir -p "$mirrors"
  # Built beside, then renamed: a pass killed mid-clone never leaves a half mirror.
  tmp=$(mktemp -d "$mirror.XXXXXX")
  if git clone -q --bare "$url" "$tmp" && git -C "$tmp" config remote.origin.fetch '+refs/heads/*:refs/heads/*'; then
    mv -T "$tmp" "$mirror" 2>/dev/null || rm -rf "$tmp"
  else
    rm -rf "$tmp"
  fi
fi
# Another pass may hold the mirror's ref locks: a stale mirror is fine, the clone fetches the rest.
git -C "$mirror" fetch -q --prune origin 2>/dev/null || true
if git clone -q "$mirror" "$repo" 2>/dev/null; then
  git -C "$repo" remote set-url origin "$url"
  git -C "$repo" fetch -q origin
  git -C "$repo" merge -q --ff-only "@{upstream}"
else
  rm -rf "$repo"
  git clone -q --filter=blob:none "$url" "$repo"
fi

# Python environment, CODER_ENV_MODE (sandbox env of the coder agent):
# - persistent (default, owner 05/12): .venv links to one environment per repository, so
#   `uv sync --frozen` applies only the lock diff instead of relinking ~450 packages from the
#   uv cache on every pass (1 min 33 s per fastapi-sample gate on 05/12);
# - fresh: one new .venv per pass, built from the shared uv cache (previous behaviour).
if [ "${CODER_ENV_MODE:-persistent}" = persistent ] && test -f "$repo/uv.lock" && ! test -e "$repo/.venv"; then
  env_dir=${CODER_ENVS:-/home/coder/envs}/$repo/.venv
  # uv writes the path it sees, this pass's .venv link, into each script's shebang: deleted
  # with the sandbox, it broke every next pass (05/12 12:34, "Failed to spawn: pytest").
  # A relocatable env uses `#!/bin/sh` launchers instead; an env uv rebuilt without it is
  # rebuilt here. Run in the repository so uv honours its .python-version.
  if ! grep -qx 'relocatable = true' "$env_dir/pyvenv.cfg" 2>/dev/null; then
    rm -rf "$env_dir"
    (cd "$repo" && uv venv -q --relocatable "$env_dir")
  fi
  ln -s "$env_dir" "$repo/.venv"
  # `.venv/` in .gitignore matches directories only, not this link: keep it out of commits.
  echo /.venv >> "$repo/.git/info/exclude"
fi
