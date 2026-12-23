#!/usr/bin/env bash
# pass-gate — porte shell d'une passe pass-triage locale planifiée (workstation, 23/12/2026).
#
# Équivalent workstation du trigger `roadmap-pass.trigger.js` des devbox : le CPU fait le
# pré-triage et le `start`, le modèle n'est appelé que s'il y a un ITEM à traiter, dans une
# session `claude -p` neuve (jamais un /loop dans une session longue : contexte relu à chaque tour).
#
# Usage : pass-gate.sh <clone>      (crontab ; une ligne par dépôt)
# Variables : PASS_TRIAGE (moteur, défaut : devbox-pass-triage.py voisin), PASS_GATE_MODEL (force),
#   PASS_GATE_CODE_MODEL (défaut opus), PASS_GATE_LIGHT_MODEL (défaut sonnet),
#   PASS_GATE_PERMISSION_MODE (défaut auto), PASS_GATE_LOG_DIR (défaut ~/w/nabla-ops/logs),
#   PASS_GATE_DRY_RUN=1 (n'appelle pas claude).
set -euo pipefail

clone=$(cd "${1:?usage: pass-gate.sh <clone>}" && pwd)
repo=$(basename "${clone}")
engine=${PASS_TRIAGE:-$(dirname "$(readlink -f "$0")")/devbox-pass-triage.py}
logdir=${PASS_GATE_LOG_DIR:-${HOME}/w/nabla-ops/logs}
mkdir -p "${logdir}"
stamp=$(date +%Y%m%dT%H%M%S)
log=${logdir}/pass-gate-${repo}-${stamp}.log
note() { printf 'pass-gate : %s\n' "$*" >>"${log}"; }

exec 9>"${logdir}/.pass-gate-${repo}.lock"
flock -n 9 || { note "passe déjà en cours"; exit 0; }

# Jeton longue durée pour `claude -p` hors de l'app : `claude setup-token` par le propriétaire,
# rangé en 0600 (CLAUDE_CODE_OAUTH_TOKEN=...) ; fichier partagé avec agent-pass-gate.sh (nabla-compose).
env_file=${PASS_GATE_ENV:-${HOME}/.config/agent-pass/env}
# shellcheck source=/dev/null
[[ -r ${env_file} ]] && set -a && . "${env_file}" && set +a

# Dépôts suivis par les devbox : même pré-triage (master et PR inchangés depuis une passe à vide).
pre=$(python3 "${engine}" precheck "${repo}" 2>/dev/null || true)
[[ -n ${pre} ]] && note "${pre}"
if [[ ${pre} == "PRECHECK : IDLE"* ]]; then
  note "modèle non appelé"
  exit 0
fi

out=$(python3 "${engine}" start --root "${clone}" 2>&1) || true
printf '%s\n' "${out}" >>"${log}"
item=$(grep -m1 '^ITEM : ' <<<"${out}" || true)
# Bloqué (arbre non commité, cache, branche protégée), triage en cours ou sans ITEM : le journal suffit.
if [[ -z ${item} || ${item} == "ITEM : BLOQUÉ"* || ${item} == "ITEM : BLOCAGE_CACHE"* ]]; then
  note "pas d'ITEM exploitable, modèle non appelé"
  exit 0
fi

if [[ -n ${PASS_GATE_MODEL:-} ]]; then
  model=${PASS_GATE_MODEL}
elif [[ ${item} =~ ^ITEM\ :\ (CONFLIT|BEHIND|RETOUR_PR|ATTENTE_EXTERNE) ]]; then
  model=${PASS_GATE_LIGHT_MODEL:-sonnet}
else
  model=${PASS_GATE_CODE_MODEL:-opus}
fi
note "passe confiée à ${model}"

prompt="Passe pass-triage locale planifiée sur ${clone}. Le start est déjà fait (ne pas le relancer) :
${out}
Traiter l'ITEM selon AGENTS.md du dépôt et le protocole pass-triage, puis
python3 ${engine} check --root ${clone} et python3 ${engine} report --root ${clone}.
Réserver une PR avant de la modifier : python3 ${engine} claim ${repo} <PR> (code 3 : la sauter)."

if [[ ${PASS_GATE_DRY_RUN:-} == 1 ]]; then
  note "DRY_RUN, claude non appelé"
  exit 0
fi

cd "${clone}"
# stream-json : tours, outils et tokens mesurables après coup ; le journal texte reçoit le
# résumé de pass-cost.py et le compte rendu final, le détail reste dans le .jsonl voisin.
jsonl=${log%.log}.jsonl
rc=0
PASS_TRIAGE_OWNER="ws-${repo}-${stamp}" claude -p "${prompt}" --model "${model}" \
  --permission-mode "${PASS_GATE_PERMISSION_MODE:-auto}" --output-format stream-json --verbose \
  >"${jsonl}" 2>>"${log}" || rc=$?
python3 "$(dirname "$(readlink -f "$0")")/pass-cost.py" "${jsonl}" >>"${log}" 2>&1 || true
if ((rc != 0)); then
  note "claude a échoué"
  grep -qs 'Failed to authenticate' "${log}" "${jsonl}" &&
    note "AUTH à faire par le propriétaire : claude setup-token, puis CLAUDE_CODE_OAUTH_TOKEN dans ${env_file} (0600)"
  exit 1
fi
