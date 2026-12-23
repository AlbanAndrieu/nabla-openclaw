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
rc=0
python3 "${OPENHANDS_PASS:-$(dirname "$(readlink -f "$0")")/openhands-pass.py}" "$1" --max-iterations "${2:-60}" || rc=$?

# Rattrapage par le CPU : au plafond de coût, l'agent s'arrête avant le push ou avant la PR (deux passes
# S1 du 23/12, 5 USD). Ses commits sont publiés en PR Draft depuis la Workstation, sans autre appel au modèle.
rescue() {
  local task=$1 slug stamp branch base pod src dir
  slug=$(sed -nE '1s/^Passe planifiée [0-9T]+ du dépôt GitHub ([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+),.*/\1/p' "${task}")
  stamp=$(sed -nE '1s/^Passe planifiée ([0-9T]+) .*/\1/p' "${task}")
  branch=$(sed -n 's/^BRANCHE : //p' "${task}" | head -n 1)
  base=$(sed -n 's/^BASE : //p' "${task}" | head -n 1)
  [[ -n ${slug} && -n ${stamp} && -n ${branch} && -n ${base} && ${branch} != "${base}" && ! ${branch} =~ ^(master|main)$ ]] || return 1
  pod=$(kubectl -n openhands get pods -o name | grep -m1 "agent-server-${OPENHANDS_TARGET#worker:}-") || return 1
  src=/workspace/task/pass-${stamp}
  dir=$(mktemp -d -p "$(dirname "${task}")" "rescue-XXXX")
  # shellcheck disable=SC2064  # chemin figé maintenant
  trap "rm -rf '${dir}'" EXIT
  git clone -q "${OPENHANDS_RESCUE_REMOTE:-https://github.com/${slug}}" "${dir}/repo" || return 1
  kubectl -n openhands exec "${pod#pod/}" -- git -C "${src}" bundle create - "origin/${base}..HEAD" >"${dir}/pass.bundle" 2>/dev/null || return 1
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
