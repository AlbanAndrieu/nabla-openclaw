#!/usr/bin/env bash
# Lanceur de pass-gate.sh pour un worker OpenHands (PASS_GATE_LAUNCHER) : clé LiteLLM openhands-pass,
# budget séparé de celui du canvas. Réglages : OPENHANDS_TARGET, OPENHANDS_MODEL, OPENHANDS_BUDGET_USD.
# Usage : openhands-worker-launcher.sh <consigne> [itérations]
set -euo pipefail
if grep -qiE 'claude|anthropic|sonnet|opus|haiku|fable' <<<"${OPENHANDS_MODEL:-}"; then
  echo "modèle Claude refusé pour une passe : ${OPENHANDS_MODEL}" >&2
  exit 4
fi
export OPENHANDS_TARGET=${OPENHANDS_TARGET:-worker:taloswkws}
pod_name() { kubectl -n openhands get pods -o name | grep -m1 "agent-server-${OPENHANDS_TARGET#worker:}-" | sed 's#^pod/##'; }

# Dépendances Node du dépôt : le conteneur n'a que GitHub en réseau, donc ni typecheck, ni format, ni test .tsx
# (24/12 : S5 a relu les sources de ReactFlow par l'API GitHub, 6 tours). `npm ci --ignore-scripts` ici, puis
# copie dans /workspace/task/node_modules : Node le trouve depuis pass-*/ sans lien ni fichier dans le dépôt.
node_deps() {
  local clone=${PASS_GATE_CLONE:-} base hash pod dir file
  base=$(sed -n 's/^BASE : //p' "$1" | head -n 1)
  [[ -n ${clone} && -n ${base} ]] && git -C "${clone}" cat-file -e "origin/${base}:package-lock.json" 2>/dev/null || return 0
  hash=$(git -C "${clone}" show "origin/${base}:package-lock.json" | sha256sum | cut -c1-16)
  pod=$(pod_name) || return 1
  [[ $(kubectl -n openhands exec "${pod}" -- cat /workspace/task/node_modules/.lock-hash 2>/dev/null) != "${hash}" ]] || return 0
  dir=$(mktemp -d -p "$(dirname "$1")" "deps-XXXX")
  # shellcheck disable=SC2064  # chemin figé maintenant
  trap "rm -rf '${dir}'" RETURN
  for file in package.json package-lock.json .npmrc; do
    git -C "${clone}" show "origin/${base}:${file}" >"${dir}/${file}" 2>/dev/null || rm -f "${dir:?}/${file}"
  done
  (cd "${dir}" && npm ci --ignore-scripts --no-audit --no-fund >/dev/null 2>&1) || return 1
  echo "${hash}" >"${dir}/node_modules/.lock-hash"
  tar -C "${dir}" -czf - node_modules | kubectl -n openhands exec -i "${pod}" -- sh -c \
    'cd /workspace/task && rm -rf .deps node_modules && mkdir .deps && tar -xzf - -C .deps && mv .deps/node_modules . && rmdir .deps'
}
if [[ ${OPENHANDS_ROUTING_V1:-0} != 1 ]]; then
  node_deps "$1" || echo "DEPENDANCES=NOT_RUN"
fi

rc=0
python3 "${OPENHANDS_PASS:-$(dirname "$(readlink -f "$0")")/openhands-pass.py}" "$1" --max-iterations "${2:-60}" || rc=$?

# PT-01/R2 : no publication from the worker or automatic rescue of untested WIP.
if [[ ${OPENHANDS_ROUTING_V1:-0} == 1 ]]; then
  if ((rc != 0)); then exit "${rc}"; fi
  stamp=$(sed -nE '1s/^Passe planifiée ([0-9T]+) .*/\1/p' "$1")
  base_sha=$(sed -n 's/^BASE_SHA : //p' "$1" | head -n 1)
  [[ ${stamp} =~ ^[0-9]{8}T[0-9]{6}$ && ${base_sha} =~ ^[0-9a-f]{40}$ && -n ${OPENHANDS_BUNDLE_OUT:-} ]] || exit 4
  pod=$(pod_name) || exit 4
  src=/workspace/task/pass-${stamp}
  # A dirty worktree or missing commit cannot be published by the independent gate.
  [[ -z $(kubectl -n openhands exec "${pod}" -- git -C "${src}" status --porcelain) ]] || exit 4
  tmp=$(mktemp "${OPENHANDS_BUNDLE_OUT}.XXXXXX")
  trap 'rm -f "${tmp}"' EXIT
  kubectl -n openhands exec "${pod}" -- git -C "${src}" bundle create - "${base_sha}..HEAD" >"${tmp}" || exit 4
  [[ -s ${tmp} ]] || exit 4
  mv "${tmp}" "${OPENHANDS_BUNDLE_OUT}"
  echo "OPENHANDS_BUNDLE=READY"
  exit 0
fi

# Rattrapage par le CPU : au plafond de coût, l'agent s'arrête avant le push ou avant la PR (deux passes
# S1 du 23/12, 5 USD). Ses commits sont publiés en PR Draft depuis la Workstation, sans autre appel au modèle.
rescue() {
  local task=$1 slug stamp branch base pod src dir
  slug=$(sed -nE '1s/^Passe planifiée [0-9T]+ du dépôt GitHub ([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+),.*/\1/p' "${task}")
  stamp=$(sed -nE '1s/^Passe planifiée ([0-9T]+) .*/\1/p' "${task}")
  branch=$(sed -n 's/^BRANCHE : //p' "${task}" | head -n 1)
  base=$(sed -n 's/^BASE : //p' "${task}" | head -n 1)
  [[ -n ${slug} && -n ${stamp} && -n ${branch} && -n ${base} && ${branch} != "${base}" && ! ${branch} =~ ^(master|main)$ ]] || return 1
  pod=$(pod_name) || return 1
  src=/workspace/task/pass-${stamp}
  dir=$(mktemp -d -p "$(dirname "${task}")" "rescue-XXXX")
  # shellcheck disable=SC2064  # chemin figé maintenant
  trap "rm -rf '${dir}'" EXIT
  git clone -q "${OPENHANDS_RESCUE_REMOTE:-https://github.com/${slug}}" "${dir}/repo" || return 1
  # Travail testé mais pas encore commité au plafond (S5 du 24/12, presque fini) : le garder dans un commit wip.
  # shellcheck disable=SC2016  # développé dans le conteneur
  kubectl -n openhands exec "${pod}" -- sh -c 'cd "$1" && [ -n "$(git status --porcelain)" ] || exit 0
    git ls-files -mo --exclude-standard -z | git add --pathspec-from-file=- --pathspec-file-nul &&
    GIT_AUTHOR_NAME=openhands GIT_AUTHOR_EMAIL=openhands@all-hands.dev GIT_COMMITTER_NAME=openhands \
    GIT_COMMITTER_EMAIL=openhands@all-hands.dev git commit -q -m "wip: tranche interrompue, à terminer"' _ "${src}" >/dev/null 2>&1 || true
  kubectl -n openhands exec "${pod}" -- git -C "${src}" bundle create - "origin/${base}..HEAD" >"${dir}/pass.bundle" 2>/dev/null || return 1
  git -C "${dir}/repo" fetch -q "${dir}/pass.bundle" HEAD || return 1
  local head remote_head open
  head=$(git -C "${dir}/repo" rev-parse FETCH_HEAD)
  remote_head=$(git -C "${dir}/repo" rev-parse -q --verify "origin/${branch}") || remote_head=""
  ! git -C "${dir}/repo" diff --quiet "origin/${base}" "${head}" || return 1 # déjà sur la base
  open=$(gh pr list --repo "${slug}" --state open --head "${branch}" --json number --jq '.[].number') || return 1
  [[ ${head} != "${remote_head}" || -z ${open} ]] || return 1
  if [[ ${head} != "${remote_head}" ]]; then
    git -C "${dir}/repo" push -q origin "${head}:refs/heads/${branch}" || return 1 # jamais de force
  fi
  [[ -z ${open} ]] || return 0
  {
    printf '## Résumé\n\n%s\n\n' "$(git -C "${dir}/repo" log -1 --format=%b "${head}")"
    printf 'PR ouverte par la Workstation à la fin de la passe %s (plafond de coût ou erreur).\n\n' "${stamp}"
    printf '## Preuves\n\nPorte complète, DEPLOYED et ACCEPTED : NOT_RUN. À relire avant fusion.\n'
  } >"${dir}/body.md"
  gh pr create --repo "${slug}" --draft --base "${base}" --head "${branch}" \
    --title "$(git -C "${dir}/repo" log -1 --format=%s "${head}")" --body-file "${dir}/body.md"
}
if ((rc != 0)); then
  if rescue "$1"; then echo "RATTRAPAGE=publié"; else echo "RATTRAPAGE=rien à publier"; fi
fi
exit "${rc}"
