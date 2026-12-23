#!/usr/bin/env bash
# pass-gate — porte shell d'une passe pass-triage locale planifiée (workstation, 23/12/2026).
#
# Équivalent workstation du trigger `roadmap-pass.trigger.js` des devbox : le CPU fait le
# pré-triage et le `start`, le modèle n'est appelé que s'il y a un ITEM à traiter, dans une
# session `codex exec` neuve (jamais un /loop dans une session longue : contexte relu à chaque tour).
# Décision du propriétaire (23/12) : ni Claude ni Sonnet pour les passes ; Codex (abonnement ChatGPT,
# `codex login`) sans la config utilisateur (MCP, plugins : −25 % de tokens d'entrée par appel).
#
# Usage : pass-gate.sh <clone>      (crontab ; une ligne par dépôt)
# Variables : PASS_TRIAGE (moteur, défaut : devbox-pass-triage.py voisin), PASS_GATE_MODEL (force),
#   PASS_GATE_CODE_MODEL (défaut gpt-5.6-terra), PASS_GATE_CODE_EFFORT (défaut medium),
#   PASS_GATE_LIGHT_MODEL (défaut gpt-5.6-luna), PASS_GATE_LIGHT_EFFORT (défaut low),
#   PASS_GATE_LOG_DIR (défaut ~/w/nabla-ops/logs), PASS_GATE_DRY_RUN=1 (n'appelle pas codex).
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

# Réglages PASS_GATE_* éventuels, en 0600 ; fichier partagé avec agent-pass-gate.sh (nabla-compose).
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

effort=${PASS_GATE_CODE_EFFORT:-medium}
if [[ -n ${PASS_GATE_MODEL:-} ]]; then
  model=${PASS_GATE_MODEL}
elif [[ ${item} =~ ^ITEM\ :\ (CONFLIT|BEHIND|RETOUR_PR|ATTENTE_EXTERNE) ]]; then
  model=${PASS_GATE_LIGHT_MODEL:-gpt-5.6-luna}
  effort=${PASS_GATE_LIGHT_EFFORT:-low}
else
  model=${PASS_GATE_CODE_MODEL:-gpt-5.6-terra}
fi
if [[ ${model,,} =~ claude|sonnet|opus|haiku ]]; then
  note "modèle ${model} refusé : ni Claude ni Sonnet pour les passes (décision du 23/12)"
  exit 2
fi
note "passe confiée à ${model} (effort ${effort})"

prompt="Passe pass-triage locale planifiée sur ${clone}, sans opérateur joignable. Le start est déjà fait (ne pas le relancer) :
${out}
Livrer au moindre coût :
- Traiter l'ITEM selon AGENTS.md du dépôt : plus petit changement complet, avec un test ciblé ; privilégier
  la montée de version d'une dépendance ou d'un framework à tout contournement de l'ancienne version.
- Tests ciblés seulement, sorties filtrées (| tail -n 40) ; la porte complète est python3 ${engine} check --root ${clone},
  une fois par commit (git add <fichier> uniquement, jamais -A).
- Réception runtime (SSH, LAN, TrueNAS, matériel) : NOT_RUN, jamais bloquante ; écrire la fiche de recette
  demandée par le moteur et continuer.
- Décision : se demander d'abord si le propriétaire est vraiment nécessaire. Hors action réservée (fusion, matériel,
  secret, WAN, suppression, dépense, publication), trancher par l'option par défaut réversible, la coder, et poser la
  question dans « ## Questions » du corps de la PR, sans attendre de réponse. Action réservée : parquer
  DÉCISION (<catégorie>) et passer à l'item suivant.
- Puis python3 ${engine} report --root ${clone} : exécuter exactement PUBLICATION_AUTORISÉE ou PR_DRAFT_À_CRÉER
  (PR Draft, jamais de fusion), relancer report ; continuer sur l'ITEM suivant donné par check tant qu'il y en a.
Réserver une PR avant de la modifier : python3 ${engine} claim ${repo} <PR> (code 3 : la sauter)."

if [[ ${PASS_GATE_DRY_RUN:-} == 1 ]]; then
  note "DRY_RUN, codex non appelé"
  exit 0
fi

cd "${clone}"
# --json : appels, tokens et sorties mesurables après coup ; le journal texte reçoit le résumé
# de pass-cost.py et le compte rendu final, le détail reste dans le .jsonl voisin.
# Bac à sable workspace-write : .git ajouté (commit), réseau ouvert (push HTTPS, gh), caches npm.
jsonl=${log%.log}.jsonl
rc=0
started=${SECONDS}
dirs=()
for d in "${clone}/.git" "${logdir}" "${HOME}/.npm" "${HOME}/.cache"; do if [[ -d ${d} ]]; then dirs+=(--add-dir "${d}"); fi; done
PASS_TRIAGE_OWNER="ws-${repo}-${stamp}" PASS_TRIAGE_PUSH=1 codex exec --json --ephemeral --ignore-user-config \
  -m "${model}" -c "model_reasoning_effort=${effort}" -c approval_policy=never \
  -s workspace-write -c sandbox_workspace_write.network_access=true \
  "${dirs[@]}" \
  "${prompt}" >"${jsonl}" 2>>"${log}" </dev/null || rc=$?
note "durée $((SECONDS - started)) s"
python3 "$(dirname "$(readlink -f "$0")")/pass-cost.py" "${jsonl}" >>"${log}" 2>&1 || true
if ((rc != 0)); then
  note "codex a échoué"
  grep -qsiE 'not logged in|401 Unauthorized|login required' "${log}" "${jsonl}" &&
    note "AUTH à faire par le propriétaire : codex login (abonnement ChatGPT)"
  exit 1
fi
