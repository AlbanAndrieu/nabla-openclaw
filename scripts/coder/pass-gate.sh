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
#   PASS_GATE_DRY_RUN=1 (n'appelle aucun modèle).
# Moteur (décision du propriétaire du 23/12 : « Le moteur doit etre openhands ») :
#   PASS_GATE_RUNNER=openhands (défaut) : openhands-pass.py, LLM LiteLLM, ni Claude ni Sonnet ; puis
#   porte de qualité locale (CPU) sur la tête de la PR livrée, verdict commenté sur la PR.
#   PASS_GATE_QUALITY_CMD (défaut : mise run agent-pre-push, sinon just test), PASS_GATE_QUALITY_TIMEOUT (2400 s).
#   PASS_GATE_RUNNER=claude : ancien moteur, sur demande explicite seulement.
set -euo pipefail

clone=$(cd "${1:?usage: pass-gate.sh <clone>}" && pwd)
# Portes des dépôts (just, mise, node) : shims mise même sous cron ou dans un shell sans profil.
[[ -d ${HOME}/.local/share/mise/shims ]] && PATH=${PATH}:${HOME}/.local/share/mise/shims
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

# Porte complète du dépôt sur le CPU local (gratuit) pour la tête d'une PR : le pod OpenHands ne
# fait que des tests ciblés. Verdict commenté sur la PR avec le SHA ; une tête déjà jugée est sautée.
local_gate() {
  local pr=$1 head back sha quality qrc verdict seen
  [[ -z $(git -C "${clone}" status --porcelain) ]] || { note "porte locale sautée : clone non propre"; return 0; }
  head=$(gh pr view "${pr}" --json headRefName --jq .headRefName)
  back=$(git -C "${clone}" symbolic-ref --quiet --short HEAD || git -C "${clone}" rev-parse HEAD)
  git -C "${clone}" fetch -q origin "${head}" || return 0
  sha=$(git -C "${clone}" rev-parse --short FETCH_HEAD)
  seen=${logdir}/.pass-gate-${repo}.judged
  grep -qx "${sha}" "${seen}" 2>/dev/null && return 0
  git -C "${clone}" switch -q --detach FETCH_HEAD
  quality=${PASS_GATE_QUALITY_CMD:-}
  if [[ -z ${quality} ]]; then
    if (cd "${clone}" && mise tasks ls 2>/dev/null | grep -q '^agent-pre-push'); then quality="mise run agent-pre-push"
    elif [[ -f ${clone}/justfile ]]; then quality="just test"; fi
  fi
  qrc=0
  (cd "${clone}" && timeout "${PASS_GATE_QUALITY_TIMEOUT:-2400}" bash -c "${quality:-true}") >"${log%.log}.quality.log" 2>&1 || qrc=$?
  git -C "${clone}" switch -q "${back}" 2>/dev/null || git -C "${clone}" switch -q --detach "${back}"
  verdict=PASS; ((qrc == 0)) || verdict="FAIL (rc=${qrc})"
  note "porte locale ${verdict} sur ${sha} : ${quality:-aucune} (${pr})"
  echo "${sha}" >>"${seen}"
  gh pr comment "${pr}" --body "Porte locale de la workstation \`${quality:-aucune}\` : **${verdict}** sur \`${sha}\`.
$( ((qrc == 0)) || { echo; echo '```'; grep -E 'FAIL|Error|error:|❌' "${log%.log}.quality.log" | head -15; echo '```'; })" >/dev/null 2>>"${log}" || true
}

# Planificateur unique = automatisation OpenHands (openhands-automation.py) : la crontab ne fait que
# la porte locale des PR openhands/* (aucun modèle, CPU seul).
if [[ ${PASS_GATE_RUNNER:-openhands} == gate ]]; then
  slug=$(git -C "${clone}" remote get-url origin 2>/dev/null | sed -E 's#^.*github\.com[:/]##; s#\.git$##' || true)
  for pr in $(gh pr list --repo "${slug}" --state open --json url,headRefName \
                --jq '.[] | select(.headRefName | startswith("openhands/")) | .url' 2>>"${log}"); do
    local_gate "${pr}"
  done
  exit 0
fi

# Dépôts suivis par les devbox : même pré-triage (master et PR inchangés depuis une passe à vide).
pre=$(python3 "${engine}" precheck "${repo}" 2>/dev/null || true)
[[ -n ${pre} ]] && note "${pre}"
if [[ ${pre} == "PRECHECK : IDLE"* ]]; then
  note "modèle non appelé"
  exit 0
fi

# Moteur OpenHands : le clone local ne sert qu'au triage (l'agent travaille dans son propre clone).
# S'il est propre, le recaler sur une branche locale de triage à la base, jamais poussée.
if [[ ${PASS_GATE_RUNNER:-openhands} == openhands && -z $(git -C "${clone}" status --porcelain 2>/dev/null) ]] &&
  git -C "${clone}" fetch -q --prune origin 2>>"${log}"; then
  default=$(git -C "${clone}" symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null || echo origin/master)
  git -C "${clone}" switch -q -C "pass-triage/${repo}" "${default}" 2>>"${log}" || true
fi
out=$(python3 "${engine}" start --root "${clone}" 2>&1) || true
printf '%s\n' "${out}" >>"${log}"
item=$(grep -m1 '^ITEM : ' <<<"${out}" || true)
# Bloqué (arbre non commité, cache, branche protégée), triage en cours ou sans ITEM : le journal suffit.
if [[ -z ${item} || ${item} == "ITEM : BLOQUÉ"* || ${item} == "ITEM : BLOCAGE_CACHE"* ]]; then
  note "pas d'ITEM exploitable, modèle non appelé"
  exit 0
fi

if [[ ${PASS_GATE_RUNNER:-openhands} == openhands ]]; then
  slug=$(git -C "${clone}" remote get-url origin 2>/dev/null | sed -E 's#^.*github\.com[:/]##; s#\.git$##' || true)
  task=${logdir}/pass-gate-${repo}-${stamp}.task.txt
  {
    cat <<EOF
Passe ${repo} ${stamp} du dépôt GitHub ${slug}, langue : français. Personne ne répond : ne poser aucune
question, décider et finir. But : livrer du code testé, au moindre coût.
1. git clone --depth 50 --no-recurse-submodules https://github.com/${slug} (GITHUB_TOKEN) ; reprendre la
   branche de la PR visée par l'ITEM, sinon créer openhands/pass-$(date +%Y%m%d) depuis la branche par
   défaut. Lire AGENTS.md. Avant de modifier une PR, poser le label claim:openhands-${stamp} (gh pr edit
   --add-label) et sauter la PR si elle porte déjà un autre label claim: récent.
   Authentification sans jamais écrire le jeton (ni dans une URL ni dans .git/config) :
   git config user.name openhands-bot ; git config user.email openhands-bot@users.noreply.github.com ;
   git -c credential.helper='!f(){ echo username=x-access-token; echo password=\$GITHUB_TOKEN; };f' push … ;
   GH_TOKEN=\$GH_TOKEN gh … (le secret n'est fourni qu'à une commande qui le nomme).
2. Worker taloswkws : 4 CPU, 6 Gio, sortie réseau = liste blanche de la devbox (GitHub, PyPI, npm, Go).
   Tests ciblés par les outils du dépôt (timeout 900) : Python « uv run --frozen pytest -q <fichiers> »
   (uv télécharge l'interpréteur et les dépendances du lockfile), node « npm ci » puis « node --test ».
   Jamais pip install ni uv pip install (le hook refuse), ni la suite complète : la porte complète
   tourne sur la workstation après ta passe et commente la PR. Lire par plages (grep -n, sed -n),
   jamais un fichier entier de plus de 300 lignes.
3. Réception runtime (TrueNAS, SSH, déploiement, matériel) : jamais possible ici et jamais bloquante.
   Livrer le prochain pas codable (garde, test négatif, script check/apply, contrat hors ligne, fiche de
   recette docs/recettes/<id-roadmap en minuscules>-<sujet>.md avec la commande exacte) ; réception NOT_RUN.
4. Décision du propriétaire : jamais bloquante. La challenger (vraiment nécessaire ? quel défaut
   réversible ?), appliquer ce défaut s'il existe, sinon la noter dans la PR sous « Décisions
   différées » une seule fois et passer à la suite.
5. Relecture : avant de pousser, lancer une sous-conversation (start_child_conversation, isolation
   worktree) qui relit le diff, relance les tests ciblés et répond OK ou la liste des défauts ; corriger.
6. Un commit par changement, message conventionnel ; avant chaque push, git fetch origin puis git rebase
   sur la branche par défaut distante (la porte locale refuse une base en retard : QG_BASE_STALE, 23/12) ;
   pousser ; ouvrir ou compléter la PR Draft (Résumé,
   Preuves, Risque de fusion, CODED/TESTED, DEPLOYED/ACCEPTED NOT_RUN). Pousser même sans réception.
Interdits : merge, PR Ready, push sur la branche par défaut, contourner un hook, afficher un secret.
Réponse finale : URL de la PR (ou AUCUNE_PR et la raison), une ligne par élément, décisions différées.

Triage (fait sur la workstation, ne pas le relancer) :
${out}

Résultat des commandes du triage :
EOF
    # Commande en lecture seule du triage : ligne COMMAND (devbox) ou 2e champ de l'ITEM (moteur
    # local : « ITEM : TYPE : cd … && cmd ; consigne »). Aucune ligne : rien à joindre, pas d'échec.
    { grep -E '^COMMAND : ' <<<"${out}" | sed 's/^COMMAND : //'
      grep -E '^ITEM : [^:]+ : cd ' <<<"${out}" | sed -E 's/^ITEM : [^:]+ : //; s/ ; .*$//'; } |
      while IFS= read -r cmd; do
        printf -- '--- %s\n' "${cmd}" | cut -c1-200
        (cd "${clone}" && timeout 60 bash -c "${cmd}" 2>&1 | head -c 3000) || true
        printf '\n'
      done || true
  } >"${task}"
  note "passe confiée à OpenHands (${task})"
  if [[ ${PASS_GATE_DRY_RUN:-} == 1 ]]; then
    note "DRY_RUN, OpenHands non appelé"
    exit 0
  fi
  rc=0
  python3 "${PASS_GATE_OPENHANDS:-$(dirname "$(readlink -f "$0")")/openhands-pass.py}" "${task}" --tag "repo=${repo}" --tag "run=${stamp}" \
    >>"${log}" 2>&1 || rc=$?
  pr=$(grep -oE "https://github\.com/${slug}/pull/[0-9]+" "${log}" | tail -1 || true)
  [[ -n ${pr} ]] && local_gate "${pr}"
  exit "${rc}"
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
