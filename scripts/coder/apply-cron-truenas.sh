#!/usr/bin/env bash
# Declares one scheduled job of the coder agent on the TrueNAS Gateway, without
# restart. --declaration-key makes a re-run update the same job.
#   just truenas-apply-coder-cron [fastapi-sample-daily-improvement|<repo>-roadmap-pass|<repo>-openspec-pass|nabla-compose-infra-referee|security-audit-daily|all]
# The Telegram group id stays out of Git: CODER_TELEGRAM_GROUP_ID=-100..., or by
# default the group that apply-truenas.sh routed to coder in the Gateway config.
set -euo pipefail
self=$(realpath "$0")
cd "$(dirname "$self")/../.."

# Bascule factory : ne plus réinstaller la devbox depuis ce checkout.
python3 scripts/factory/adapters.py legacy-guard

name=${1:-fastapi-sample-daily-improvement}
session=isolated
model="" # job override of the coder model (coder default: litellm-coder/gpt-6-astra)
# No setup from 01:00 to 08:00: TrueNAS IO stalls 40-60 % in the nabla-compose
# night window (01:00-07:30, Mon-Sat) and the 60 s cron setup watchdog of OpenClaw
# then times out. Roadmap passes run every hour from 08:00 to 23:00, 12 min apart,
# 24 min max: at most two sandboxes at once on the 2-CPU devbox.
# 40 min depuis le 31/12 : site-alban poussait ses commits puis expirait avant son compte rendu ;
# deux dépôts par jour, donc toujours deux sandboxes au plus. Rester sous SALVAGE_MIN_AGE (45 min).
# Jamais de modèle Claude pour les passes (propriétaire, 23/12) : ni ici, ni dans la porte
# workstation (pass-gate.sh, confiée à OpenHands). Les mentions de claude-sonnet-5-5 ci-dessous sont historiques.
case $name in
  # 21:30, not 00:00 (07/12): the 00:00 recursive cpool snapshots and the 00-01 h IO peak
  # (26-31 slow SQLite/stall logs per hour, 0 at 21-22 h) timed out a Gateway worker at 623 s.
  # Ends by 21:55, before the 23:00 pass.
  # claude-sonnet-5-5 (owner, 07/12): on gpt-4.1 the 21:30 run skipped the runner and made up its summary.
  # Chaîne de nuit séquentielle (propriétaire, 21/12) : audit 21:30-21:55, OpenSpec 22:00-22:24,
  # arbitre 22:30-22:45, amélioration 22:50-23:20, une après l'autre et après la dernière passe roadmap
  # (20:48-21:12). Le pré-triage des passes de jour garde le budget de ces quatre jobs.
  security-audit-daily) schedule="30 21 * * *" timeout=1500 model=litellm-coder/gpt-6-astra ;;
  # Persistent session (not isolated), primed before the passes: they ask it, by
  # sessions_send, whether a failing probe comes from fastapi-sample or nabla-compose.
  # claude-sonnet-5-5 (15/12): on gpt-4.1 every run since 09/12 lasted 9-27 s with 43 output
  # tokens and no cache read, repeating the REFEREE_READY of SHA d620ee0b from its session.
  nabla-compose-infra-referee) schedule="30 22 * * *" timeout=900 model=litellm-coder/gpt-6-astra session=session:nabla-compose-infra ;;
  # Dernier de la chaîne de nuit, après l'arbitre ; jamais en même temps que la passe fastapi-sample.
  # gpt-4.1 (owner, 05/12): no gpt-5.3-codex credit left. Also a deliberate weaker-model run, to keep
  # the improvement skill working on a model less capable than the passes' Claude (owner wants to
  # check that compatibility; gpt-4.1 skipped written rules in roadmap passes that day, see below).
  fastapi-sample-daily-improvement) schedule="50 22 * * *" timeout=1800 model=litellm-coder/gpt-4.1 ;;
  # Every 3 h (owner, 05/12): hourly passes cost 22-28 USD/day and drained the 90 USD/7 days key.
  # gpt-5.3-codex (owner, 05/12): gpt-4.1 skipped written rules in three passes that day (NOT_RUN
  # too early, NO_REPLY on red CI, red master test filed as a proposal). LiteLLM falls back
  # from it to gpt-5.3-codex-plus, then claude-sonnet-5-5, then gpt-4.1 (nabla-compose).
  # claude-sonnet-5-5 (owner, 05/12 15:10): no gpt-5.3-codex budget left; NABLA_FREE was already
  # exhausted and PLUS hit its 20 USD/7 days cap at 14:49, mid-pass.
  # gpt-6-astra (owner, 20/12): Claude no longer answers on the relay; these jobs already ran on
  # Astra through its fallback (45 requests, 3.36 USD on 19-20/12). Same for the audit and the referee.
  # Twice a day (owner, 20/12): scorecard efficiency over 7 days 0.7 (compose), 2.4 (fastapi-sample)
  # and 3.1 (bababou), mostly parking PRs; alban and yubikey keep every 3 h.
  # gpt-5.3-codex (propriétaire, 20/12 : plus de crédit Anthropic) : meilleur rapport mesuré par le
  # scorecard (efficacité 9,8 pour 3,16 USD/PR, Astra 10 pour 6,42 USD/PR et 0,076 USD/requête).
  # LiteLLM bascule ensuite sur codex-plus, Astra, puis gpt-4.1 (nabla-compose #694). Astra reste
  # le modèle de l'audit et de l'arbitre.
  # Semaine répartie (propriétaire, 21/12) : 112 passes par semaine coûtaient 50 USD par jour sur
  # Astra (repli sans crédit codex). Deux dépôts par jour, deux passes chacun à 10 h et 15 h :
  # lun alban+compose, mar fastapi+yubikey, mer alban+bababou, jeu compose+yubikey,
  # ven alban+fastapi, sam compose+yubikey, dim fastapi+bababou (28 passes par semaine).
  # gpt-6-astra (propriétaire, 22/12) : gpt-5.3-codex et codex-plus n'ont rien servi en 7 jours (sans crédit) ;
  # chaque requête échouait puis passait sur Astra, avec la fenêtre de 272k de codex au lieu de 128k.
  nabla-compose-roadmap-pass) schedule="0 10,15 * * 1,4,6" timeout=2400 model=litellm-coder/gpt-6-astra ;;
  fastapi-sample-roadmap-pass) schedule="12 10,15 * * 0,2,5" timeout=2400 model=litellm-coder/gpt-6-astra ;;
  nabla-site-alban-roadmap-pass) schedule="24 10,15 * * 1,3,5" timeout=2400 model=litellm-coder/gpt-6-astra ;;
  nabla-site-bababou-roadmap-pass) schedule="36 10,15 * * 0,3" timeout=2400 model=litellm-coder/gpt-6-astra ;;
  nabla-yubikey-roadmap-pass) schedule="48 10,15 * * 2,4,6" timeout=2400 model=litellm-coder/gpt-6-astra ;;
  # Passe OpenSpec (propriétaire, 20/12), pilote sur fastapi-sample : gpt-4.1 choisi
  # explicitement, tâche documentaire vérifiée (chaque scénario cite un test existant).
  # 22:00, après l'audit de 21:30 (chaîne de nuit, 21/12).
  fastapi-sample-openspec-pass) schedule="0 22 * * *" timeout=1440 model=litellm-coder/gpt-4.1 ;;
  all)
    for job in security-audit-daily nabla-compose-infra-referee fastapi-sample-daily-improvement nabla-compose-roadmap-pass fastapi-sample-roadmap-pass \
               nabla-site-alban-roadmap-pass nabla-site-bababou-roadmap-pass nabla-yubikey-roadmap-pass \
               fastapi-sample-openspec-pass; do
      "$self" "$job"
    done
    exit 0 ;;
  *) echo "coder_cron=unknown job $name"; exit 2 ;;
esac

group=${CODER_TELEGRAM_GROUP_ID:-$(ssh -o BatchMode=yes truenas \
  "sudo -n docker exec openclaw-gateway node openclaw.mjs config get channels.telegram.groups --json" \
  | node -e 'const g = JSON.parse(require("fs").readFileSync(0));
console.log(Object.keys(g).find((id) => g[id]?.topics?.["*"]?.agentId === "coder") ?? "")')}
[[ "$group" =~ ^-100[0-9]{6,}$ ]] || { echo "telegram_group_id=invalid"; exit 2; }
# Un sujet de forum par dépôt (20/12 : toutes les passes arrivaient dans « General »).
# CODER_TELEGRAM_THREADS="nabla-compose=12 fastapi-sample=34" (identifiants hors Git) ;
# un job sans sujet de son dépôt garde CODER_TELEGRAM_THREAD_ID, ou le sujet par défaut.
thread_id=${CODER_TELEGRAM_THREAD_ID:-}
for pair in ${CODER_TELEGRAM_THREADS:-}; do
  [[ $name == "${pair%%=*}"-* ]] && thread_id=${pair#*=}
done
thread=""
if [ -n "$thread_id" ]; then
  [[ "$thread_id" =~ ^[0-9]+$ ]] || { echo "telegram_thread_id=invalid"; exit 2; }
  thread="--thread-id $thread_id"
fi

# Install only the reviewed runner from this checkout, as the unprivileged coder.
# Atomic replacement in the existing ZFS-backed home; no new mount or egress.
if [[ $name == security-audit-daily ]]; then
  install_cmd=$(cat <<'REMOTE'
sudo -n docker exec -i -u 1001:1001 openclaw-devbox python3 -c '
import os, sys, tempfile
from pathlib import Path
home = Path("/home/coder")
with tempfile.NamedTemporaryFile(dir=home, prefix=".audit-runner-", delete=False) as f:
    f.write(sys.stdin.buffer.read())
    f.flush()
    os.fchmod(f.fileno(), 0o700)
    os.fsync(f.fileno())
os.replace(f.name, home / ".nabla-security-audit-run.py")
'
REMOTE
)
  ssh -o BatchMode=yes truenas "$install_cmd" < scripts/coder/security-audit-run.py

  # OpenGrep épinglé par nabla-compose (pins jamais redéfinis ici). Le runner reste
  # hors réseau : le binaire est téléchargé ici, vérifié, puis installé comme le runner.
  pins=${NABLA_COMPOSE_DIR:-$HOME/w/nabla-compose}/config/security/opengrep-pins.json
  if [[ -f $pins ]]; then
    read -r og_version og_sha og_url < <(python3 -c 'import json, sys
s = json.load(open(sys.argv[1]))["scanner"]
print(s["version"], s["sha256"], s["url"])' "$pins")
    # Valeurs interpolées dans la commande distante : forme stricte obligatoire.
    [[ $og_version =~ ^v?[0-9]+(\.[0-9]+){1,3}$ && $og_sha =~ ^[0-9a-f]{64}$ ]] \
      || { echo "opengrep_pins=invalid"; exit 2; }
    og_bin=$(mktemp)
    trap 'rm -f "$og_bin"' EXIT
    curl -fsSL --proto '=https' --tlsv1.2 -o "$og_bin" "$og_url"
    echo "$og_sha  $og_bin" | sha256sum -c --quiet - || { echo "opengrep_sha=mismatch"; exit 2; }
    og_cmd=$(cat <<'REMOTE'
sudo -n docker exec -i -u 1001:1001 openclaw-devbox python3 -c '
import hashlib, os, sys, tempfile
from pathlib import Path
data = sys.stdin.buffer.read()
if hashlib.sha256(data).hexdigest() != sys.argv[2]:
    sys.exit("opengrep_sha=mismatch")
home = Path("/home/coder/.local/opengrep") / sys.argv[1]
home.mkdir(parents=True, exist_ok=True)
with tempfile.NamedTemporaryFile(dir=home, prefix=".opengrep-", delete=False) as f:
    f.write(data)
    f.flush()
    os.fchmod(f.fileno(), 0o755)
    os.fsync(f.fileno())
os.replace(f.name, home / "opengrep")
'
REMOTE
)
    ssh -o BatchMode=yes truenas "$og_cmd $og_version $og_sha" < "$og_bin"
    echo "opengrep=$og_version installed"
  else
    echo "opengrep=NOT_PROVISIONED (no nabla-compose pins)"
  fi
fi

# gpt-5.3-codex without reasoning (05/12 13:43): 71 output tokens for a whole pass, NO_REPLY after
# the clone without running step 1. LiteLLM maps reasoning_effort for the fallbacks (Claude:
# adaptive thinking; gpt-4.1: dropped by drop_params).
thinking=""
[[ $model == */gpt-5.3-codex || $model == */gpt-6-astra ]] && thinking=medium
# Pré-triage sans modèle (20/12) : une passe roadmap ne réveille le modèle que si
# `pass-triage precheck` répond FIRE. Le script de condition est copié dans la Gateway ;
# le message garde stdin.
trigger=""
if [[ $name == *-roadmap-pass ]]; then
  trigger_path=/home/node/.openclaw/cron-triggers/$name.js
  ssh -o BatchMode=yes truenas "sudo -n docker exec -i openclaw-gateway sh -c 'mkdir -p /home/node/.openclaw/cron-triggers && cat > $trigger_path'" \
    < <(sed "s/<repo>/${name%-roadmap-pass}/g" policies/cron/roadmap-pass.trigger.js)
  trigger="--trigger-script $trigger_path"
fi
# The message goes through stdin: it holds quotes and backticks.
ssh -o BatchMode=yes truenas "sudo -n docker exec -i openclaw-gateway sh -c 'node openclaw.mjs cron add \
  --declaration-key $name --name $name --agent coder --session $session \
  --cron \"$schedule\" --tz Europe/Paris --timeout-seconds $timeout ${model:+--model $model} ${thinking:+--thinking $thinking} $trigger \
  --announce --channel telegram --to $group $thread \
  --message \"\$(cat)\"'" < <(if [[ $name == *-roadmap-pass ]]; then
    sed "s/<repo>/${name%-roadmap-pass}/g" policies/cron/roadmap-pass.message.md
  elif [[ $name == *-openspec-pass ]]; then
    sed "s/<repo>/${name%-openspec-pass}/g" policies/cron/openspec-pass.message.md
  else
    cat "policies/cron/$name.message.md"
  fi)
echo "coder_cron=$name declared ($schedule Europe/Paris, ${timeout}s max, $session${model:+, $model}${thinking:+, thinking $thinking}${trigger:+, pré-triage})"
