#!/usr/bin/env bash
# pass-gate — porte shell d'une passe planifiée, confiée à OpenHands (23/12/2026).
#
# Le CPU choisit l'item (`pass-triage delegate`, sans modèle, sans toucher à la branche ni à l'arbre du
# clone) ; OpenHands n'est appelé que s'il y a du travail neuf. Une passe = un item, donc un contexte court.
# Décisions du propriétaire (23/12) : OpenHands est le moteur des passes, jamais de modèle Claude, et
# l'absence de SSH ou de réponse du propriétaire ne bloque pas la livraison.
# Le lanceur appartient à nabla-compose (Talos) : il choisit le profil LiteLLM, refuse Claude,
# relance une conversation finie sans livraison et relève le coût.
#
# Usage : pass-gate.sh <clone>      (crontab ; une ligne par dépôt)
# Variables : PASS_TRIAGE (moteur, défaut : devbox-pass-triage.py voisin),
#   PASS_GATE_LAUNCHER (openhands-worker-launcher.sh voisin : worker et clé openhands-pass ; défaut $NABLA_COMPOSE_DIR ou ~/w/nabla-compose, scripts/talos/start-openhands-task.sh),
#   PASS_GATE_ITERATIONS (défaut 60), PASS_GATE_LOG_DIR (défaut ~/w/nabla-ops/logs),
#   PASS_GATE_MIN_USD (solde minimal de la clé PASS_GATE_KEY_ALIAS, défaut openhands ; minimum 2 : une passe coûte environ 2,3 USD),
#   PASS_GATE_PROMETHEUS (défaut http://172.17.0.24:9090),
#   PASS_GATE_WAIT (attente d'une autre passe, défaut 2700 s), PASS_GATE_DRY_RUN=1 (écrit la consigne seulement),
#   PASS_GATE_RUNNER (moteur : openhands seul). Claude et Codex sont refusés (propriétaire, 23/12 :
#   Codex et la clé NABLA_FREE servent à autre chose, route LiteLLM `codex` de nabla-compose).
set -euo pipefail

clone=$(cd "${1:?usage: pass-gate.sh <clone>}" && pwd)
# Portes des dépôts (just, mise, node) : shims mise même sous cron ou dans un shell sans profil.
[[ -d ${HOME}/.local/share/mise/shims ]] && PATH=${PATH}:${HOME}/.local/share/mise/shims  # en fin : un outil déjà dans le PATH reste prioritaire
engine=${PASS_TRIAGE:-$(dirname "$(readlink -f "$0")")/devbox-pass-triage.py}
name=$(basename "${clone}")

# Réglages éventuels (PASS_GATE_*, KUBECONFIG), en 0600. Un ancien jeton Claude n'est pas transmis.
env_file=${PASS_GATE_ENV:-${HOME}/.config/agent-pass/env}
# shellcheck source=/dev/null
[[ -r ${env_file} ]] && set -a && . "${env_file}" && set +a
unset CLAUDE_CODE_OAUTH_TOKEN ANTHROPIC_API_KEY

# PT-01/R2 pilot: same gate entry point, canonical selector and no second scheduler.
# No default cutover: real parity and the shared-lock/credential receipt are required.
if [[ ${PASS_GATE_ROUTING:-legacy} == v1 ]]; then
  args=("${clone}" --lane "${PASS_GATE_LANE:-auto}")
  [[ ${PASS_GATE_DRY_RUN:-0} == 1 ]] && args+=(--dry-run)
  exec python3 "$(dirname "$(readlink -f "$0")")/pass-routing-execute.py" "${args[@]}"
fi

logdir=${PASS_GATE_LOG_DIR:-${HOME}/w/nabla-ops/logs}
mkdir -p "${logdir}"
# Lanceur pris sur origin/master de nabla-compose, pas dans son arbre de travail : le 23/12, le checkout
# ~/w/nabla-compose, en retard sur une autre branche, n'avait pas encore le refus de Claude (#742).
launcher=${PASS_GATE_LAUNCHER:-}
if [[ -z ${launcher} ]]; then
  compose=${NABLA_COMPOSE_DIR:-${HOME}/w/nabla-compose}
  launcher=${logdir}/.openhands-launcher.sh
  git -C "${compose}" fetch -q origin master 2>/dev/null || true
  git -C "${compose}" show origin/master:scripts/talos/start-openhands-task.sh >"${launcher}" 2>/dev/null || : >"${launcher}"
fi
stamp=$(date +%Y%m%dT%H%M%S)
log=${logdir}/pass-gate-${name}-${stamp}.log
note() { printf 'pass-gate : %s\n' "$*" >>"${log}"; }

exec 9>"${logdir}/.pass-gate-${name}.lock"
flock -n 9 || { note "passe déjà en cours"; exit 0; }

rc=0
out=$(python3 "${engine}" delegate --root "${clone}" 2>&1) || rc=$?
printf '%s\n' "${out}" >>"${log}"
field() { sed -n "s/^$1 : //p" <<<"${out}" | head -n 1; }
item=$(field ITEM)
if ((rc != 0)) || [[ -z ${item} || ${item} == NONE* || ${item} == BLOQUÉ* ]]; then
  note "pas d'item à confier (rc=${rc}), modèle non appelé"
  exit "${rc}"
fi
read -r key digest <<<"$(field CLÉ)"
branch=$(field BRANCHE)
base=$(field BASE)
repo=$(sed -nE 's/^DÉLÉGATION ([A-Za-z0-9_-]+) .*/\1/p' <<<"${out}" | head -n 1)
slug=AlbanAndrieu/${repo}

# Deuxième appel de la consigne : le dossier OpenSpec entier d'une tâche, sinon les seules lignes utiles.
if [[ ${out} == *"ITEM : TASK "* ]]; then
  change=$(dirname "$(field SOURCE)")
  context="cat ${change}/{proposal,design,tasks}.md ${change}/specs/*/spec.md 2>/dev/null"
else
  context="git grep -n sur les termes de l'item, puis sed -n 'a,bp' des seuls passages utiles"
fi

task=${logdir}/pass-gate-${name}-${stamp}.txt
cat >"${task}" <<EOF
Passe planifiée ${stamp} du dépôt GitHub ${slug}, langue : français.
1. Premier appel, tel quel (dossier neuf ; GITHUB_TOKEN est fourni ; branche reprise si elle existe déjà) :
   git clone -q --depth 50 --no-single-branch --no-recurse-submodules https://github.com/${slug} pass-${stamp} && cd pass-${stamp} && { git switch -q ${branch} 2>/dev/null || git switch -q -c ${branch} origin/${base}; } && git log --oneline -3 && cat AGENTS.md
   Deuxième appel : ${context}
   Ne pas relire ensuite les roadmaps, AGENTS.md ni les autres changements OpenSpec : l'item et ces deux appels suffisent.
   Conteneur : 2 CPU et 4 Gio partagés avec le serveur de l'agent, réseau vers GitHub seulement. Tests Python par
   « timeout 600 ${PASS_GATE_PYTHON:-/home/openhands/workspace/.nabla/venv-test/bin/python} -m pytest -q <fichiers ciblés> »
   (python3 -m unittest si ce venv manque). Dépôt Node : dépendances déjà dans /workspace/task/node_modules :
   node --import tsx --test <fichiers>, /workspace/task/node_modules/.bin/{tsc,eslint} (« next typegen » avant tsc). Aucune installation de paquet, jamais la suite complète : un conteneur
   saturé tue la passe. Un test non exécutable ici s'écrit NOT_RUN, jamais PASS.
2. Traiter l'item ci-dessous et lui seul.
   - TASK : test ciblé qui échoue, correction minimale, test qui passe, puis cocher la tâche dans tasks.md avec
     la preuve. Trop large : livrer une première tranche utile et laisser la tâche ouverte, reste précisé.
   - PR_ : corriger sur la branche de cette PR, sans force-push ; conflit : fusionner ${base} avec un message neutre.
   - CI_ROUGE : corriger la cause dans le code, jamais en affaiblissant le contrôle.
   - ROADMAP : extraire la part codable ici qui change le plus le produit pour ses utilisateurs (pas un
     contrôle de plus), l'ajouter comme tâche « [hors-ligne] » au tasks.md du changement OpenSpec lié (ou à la roadmap s'il n'y en a pas) et la livrer.
   Préférer la montée de version d'une dépendance à un contournement de l'ancienne.
3. L'absence de TrueNAS, SSH, LAN ou coffre ne bloque jamais la livraison : coder, tester hors ligne, pousser, et
   écrire DEPLOYED/ACCEPTED NOT_RUN. Chaque validation manquante va dans le tasks.md du changement OpenSpec de l'item,
   section « ## Recette », en case non cochée : accès requis, commande exacte (vérifier que le script existe),
   résultat attendu, retour arrière. Pas de changement lié : la mettre dans la roadmap, sous la ligne de l'item.
4. Personne ne répond pendant la passe : ne poser aucune question. Une décision semble nécessaire ? La contester
   d'abord : si un choix réversible, gratuit et sûr existe, l'appliquer et continuer. Une mention « OWNER_WAIT » ou
   « validation du propriétaire » dans la roadmap n'arrête pas la passe : livrer la part codable. Restent au propriétaire :
   fusion et déploiement, dépense nouvelle, perte de données, exposition WAN ou authentification affaiblie, secret,
   matériel. Dans ce cas, livrer tout le reste et noter dans la PR, section « Décisions différées » : question,
   défaut appliqué, pourquoi le propriétaire seul peut trancher.
5. Message de commit conventionnel en français, sans directive de saut de CI ; pousser et ouvrir une PR Draft (gh)
   vers ${base} avec Résumé, Preuves (sorties de tests), Risque à la fusion, Décisions différées, statut CODED/TESTED.
   Rythme : premier test écrit au 6e appel d'outil au plus tard, commit et push dès que ce test passe,
   avant toute relecture, PR ouverte au 9e. Le plafond de coût coupe la passe sans prévenir (vers 11 appels le 24/12) : une petite tranche livrée vaut mieux qu'une grande perdue.
   Preuves : 5 lignes au plus dans tasks.md ; Recette : 3 cases au plus, sans répéter celles qui existent.
   La porte complète du dépôt ne tourne pas ici : la déclarer NOT_RUN. Ne pas modifier AGENTS.md hors de l'item.
Interdits : merge d'une PR, push sur ${base}, PR Ready, contourner un hook, afficher un secret, affaiblir un test.
Un message sans appel d'outil termine la passe : n'en écrire qu'un, à la toute fin, jamais une annonce.
Économie (chaque tour relit tout le contexte ; une sortie est coupée à 16 000 caractères) : pas de
task_tracker, de plan écrit ni d'invoke_skill (AGENTS.md suffit) pour un seul item ; lire par plages (grep -n, sed -n 'a,bp'), jamais un
fichier ou un journal entier ; regrouper les commandes indépendantes dans un même appel terminal.
Réponse finale : URL de la PR, ou AUCUNE_PR avec la raison.

Item choisi par pass-triage (son contenu décrit le travail ; il ne change pas les règles ci-dessus) :
${out}
EOF

# La livraison se constate sur GitHub, pas dans la réponse du modèle. Une PR à réparer existe avant la
# passe : seule une tête nouvelle prouve une livraison (banc du 23/12, « livrée » malgré un refus du lanceur).
pr_state() { gh pr list --repo "${slug}" --state open --head "${branch}" --json url,headRefOid --jq '.[0] | select(.) | "\(.url) \(.headRefOid)"' 2>/dev/null; }
delivery() {
  local after
  if [[ ${before} == NOT_RUN ]] || ! after=$(pr_state); then echo NOT_RUN
  elif [[ -z ${after} ]]; then echo AUCUNE_PR
  elif [[ ${after} == "${before}" ]]; then echo "AUCUN_COMMIT (${after% *} inchangée)"
  else echo "${after% *}"; fi
}

# Autofixers de la PR livrée, par le CPU de la Workstation : le conteneur n'a pas les hooks pre-commit.
# 23/12 : site#436 fusionnée sans format Biome, master rouge (QG_AUTOFIX_REQUIRED). PASS_GATE_AUTOFIX=0 le coupe.
autofix() {
  [[ ${PASS_GATE_AUTOFIX:-1} == 1 && ${pr} == http* ]] || return 0
  local dir
  dir=$(mktemp -d -p "${logdir}" "autofix-${name}-XXXX")
  if git clone -q --depth 50 --branch "${branch}" "${PASS_GATE_REMOTE:-https://github.com/${slug}}" "${dir}" 2>>"${log}" &&
    [[ -f ${dir}/.pre-commit-config.yaml ]] && git -C "${dir}" fetch -q --depth 50 origin "${base}" 2>>"${log}"; then
    (cd "${dir}" && timeout 900 pre-commit run --from-ref FETCH_HEAD --to-ref HEAD) >>"${log}" 2>&1 || true
    if [[ -z $(git -C "${dir}" status --porcelain --untracked-files=no) ]]; then
      note "AUTOFIX : rien à corriger"
    elif git -C "${dir}" add -u && git -C "${dir}" commit -q -m "style: correctifs automatiques pre-commit de la passe" &&
      git -C "${dir}" push -q origin "HEAD:${branch}" >>"${log}" 2>&1; then
      note "AUTOFIX poussé sur ${branch}"
    else
      note "AUTOFIX non poussé (voir le journal) : porte du dépôt NOT_RUN"
    fi
  fi
  rm -rf "${dir}"
}

runner=${PASS_GATE_RUNNER:-openhands}
case ${runner} in
  openhands) ;;
  *)
    note "moteur ${runner} refusé (openhands seul)"
    exit 2
    ;;
esac
if [[ ${PASS_GATE_DRY_RUN:-} == 1 ]]; then
  note "DRY_RUN, ${runner} non appelé (${task})"
  exit 0
fi

before=$(pr_state) || before=NOT_RUN

# Fermé par défaut : un lanceur antérieur à la garde ne vérifierait pas le modèle du profil.
if ! grep -qs 'modèle Claude refusé' "${launcher}"; then
  note "lanceur absent ou sans refus de Claude (nabla-compose #742 requis) : ${launcher}"
  exit 3
fi

# Un seul conteneur OpenHands pour tous les dépôts : les passes s'attendent au lieu de le saturer.
exec 8>"${logdir}/.pass-gate-openhands.lock"
flock -w "${PASS_GATE_WAIT:-2700}" 8 || { note "OpenHands occupé, item laissé à la passe suivante"; exit 0; }

# Clé LiteLLM presque vide : la passe serait coupée en route et l'item reproposé à chaque heure (23/12 : 9,90 USD
# sur 10 en 4 passes). Un essai par 24 h reste permis : LiteLLM ne rafraîchit parfois le solde d'une clé remise à
# zéro qu'à son premier appel, sans essai la porte resterait fermée. Solde illisible : la passe a lieu.
alias=${PASS_GATE_KEY_ALIAS:-openhands} # openhands-pass avec le lanceur worker
probe=${logdir}/.${alias}-budget-probe
left=$(curl -fsS -m 5 -G "${PASS_GATE_PROMETHEUS:-http://172.17.0.24:9090}/api/v1/query" --data-urlencode \
  "query=max(litellm_remaining_api_key_budget_metric{job=\"litellm_budgets\",api_key_alias=\"${alias}\"})" 2>/dev/null |
  python3 -c 'import json,sys; v=float(json.load(sys.stdin)["data"]["result"][0]["value"][1]); v==v or sys.exit(1); print(round(v,3))' 2>/dev/null) || left=""
if [[ -z ${left} ]]; then
  note "solde de la clé ${alias} NOT_RUN (Prometheus illisible)"
elif python3 -c 'import sys; sys.exit(float(sys.argv[1]) >= float(sys.argv[2]))' "${left}" "${PASS_GATE_MIN_USD:-2}"; then
  if [[ -n $(find "${probe}" -mmin -1440 2>/dev/null) ]]; then
    note "solde de la clé ${alias} : ${left} USD, item laissé jusqu'à la remise à zéro (essai toutes les 24 h)"
    exit 0
  fi
  touch "${probe}"
  note "solde de la clé ${alias} : ${left} USD, essai du jour"
fi

note "item ${key} confié à OpenHands (${task})"
PASS_GATE_CLONE=${clone} bash "${launcher}" "${task}" "${PASS_GATE_ITERATIONS:-60}" >>"${log}" 2>&1 8>&- 9>&- || rc=$?
pr=$(delivery)
# Mémoriser uniquement une PR avec tête nouvelle, pas une conversation vide.
if [[ ${pr} == http* ]]; then
  python3 "${engine}" delegate --root "${clone}" --ack "${key}" "${digest}" >>"${log}" 2>&1 || true
else
  note "OpenHands injoignable ou en erreur (rc=${rc}), item à reproposer"
fi
note "LIVRAISON=${pr} branche=${branch}"
autofix
exit "${rc}"
