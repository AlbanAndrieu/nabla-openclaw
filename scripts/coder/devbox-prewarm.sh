#!/usr/bin/env bash
# Préchauffe les outils des passes dans le home persistant de la devbox (option A, 21/12).
#   just devbox-prewarm [dépôt ...]   (défaut : les cinq dépôts agents)
# Le 21/12, chaque passe retéléchargeait Node (nodeenv), Go, BetterLeaks, helm... au moment de
# L3 et le proxy les refusait : aucune passe ne publiait. Ici, une fois par déploiement, chaque
# dépôt est cloné depuis son miroir local, puis `mise install` et `pre-commit install-hooks`
# remplissent ~/.local/share/mise et ~/.cache/pre-commit (volume ZFS conservé entre passes).
# Aucune modification d'image, de configuration ni de dépôt distant ; exécuté comme coder.
set -euo pipefail
repos=("$@")
[ ${#repos[@]} -gt 0 ] || repos=(fastapi-sample nabla-compose nabla-site-alban nabla-site-bababou nabla-yubikey)
for repo in "${repos[@]}"; do
  [[ $repo =~ ^[a-z0-9-]+$ ]] || { echo "prewarm=$repo invalid"; exit 2; }
done

ssh -o BatchMode=yes truenas "sudo -n docker exec -i -u 1001:1001 openclaw-devbox bash -s -- ${repos[*]}" <<'REMOTE'
set -uo pipefail
# `docker exec` ne passe pas par sshd : reprendre son SetEnv (proxy egress, TMPDIR, uv), comme une passe.
# shellcheck disable=SC2046
export $(sed -n 's/^SetEnv //p' /etc/ssh/sshd_config)
[ -n "${HTTPS_PROXY:-}" ] || { echo "prewarm=NO_PROXY_ENV (SetEnv absent de /etc/ssh/sshd_config)"; exit 1; }
cd /home/coder
mkdir -p .tmp
status=0
for repo in "$@"; do
  mirror=/home/coder/mirrors/$repo.git
  [ -d "$mirror" ] || { echo "prewarm=$repo NO_MIRROR"; status=1; continue; }
  work=$(mktemp -d -p /home/coder/.tmp prewarm-XXXXXX)
  git clone -q "$mirror" "$work/$repo" || { echo "prewarm=$repo CLONE_FAILED"; rm -rf "$work"; status=1; continue; }
  cd "$work/$repo"
  m=OK p=SKIP
  if [ -f mise.toml ] || [ -f .mise.toml ]; then  # `ls a b` échoue si un seul manque (22/12 : mise jamais lancé)
    mise trust -q . >/dev/null 2>&1
    timeout 1200 mise install >"$work/mise.log" 2>&1 || { m=FAIL; tail -3 "$work/mise.log" | sed "s/^/  $repo mise: /"; }
  else
    m=SKIP
  fi
  if [ -f .pre-commit-config.yaml ]; then
    p=OK
    timeout 1200 mise exec -- pre-commit install-hooks >"$work/pc.log" 2>&1 \
      || timeout 1200 pre-commit install-hooks >"$work/pc.log" 2>&1 \
      || { p=FAIL; tail -3 "$work/pc.log" | sed "s/^/  $repo pre-commit: /"; }
  fi
  echo "prewarm=$repo mise=$m pre-commit=$p"
  [ "$m$p" = "${m/FAIL/}${p/FAIL/}" ] || status=1
  cd /home/coder
  rm -rf "$work"
done
exit $status
REMOTE
