# Intentionally offline until TrueNAS image, dataset and models are attested.
default:
    @just --list

test:
    python3 -m unittest discover -s tests -p 'test_*.py' -v
    node --test scripts/heartbeat/*.test.mjs scripts/finops/*.test.mjs
    node --test tests/vercelUsageBudget.test.mjs tests/roadmapPassTrigger.test.mjs

# Écarts des sites avec la source commune des hooks (policies/sites/common.json), lecture seule.
site-parity *clones:
    /usr/bin/python3 scripts/sites/check_common.py {{clones}}

# Diagnostic réseau hors ligne (deploy/workstation/netdiag) : image construite tant que le réseau marche.
netdiag-build:
    docker build -t nabla-netdiag:0.1.0 deploy/workstation/netdiag

# Image locale seulement : réseau de l'hôte (vraies interfaces), aucune capability, lecture seule.
netdiag *args:
    docker run --rm --pull never --network host --cap-drop ALL --security-opt no-new-privileges --read-only -v /run/systemd/resolve:/host/resolve:ro nabla-netdiag:0.1.0 {{args}}

# Comparer les preuves de Software Factory sans lancer ni déployer de worker.
factory-evaluation:
    python3 scripts/coder/evaluate-factory.py

factory-evaluation-receipt $receipt:
    python3 scripts/coder/evaluate-factory.py --receipt "$receipt"

# SF-03 : banc simulé (sans modèle ni réseau) puis évaluation ; NOT_RUN attendu (sortie 3).
factory-bench-simulated $receipt:
    python3 scripts/factory/bench_simulated.py --out "$receipt"
    python3 scripts/coder/evaluate-factory.py --receipt "$receipt"

# Préparer les requêtes natives, sans effectuer de requête HTTP ni démarrer de tâche.
factory-plan:
    python3 scripts/factory/adapters.py plan

factory-prepare $backend $task $binding:
    python3 scripts/factory/adapters.py prepare --backend "$backend" --task "$task" --binding "$binding"

factory-reconcile $backend $task $binding $observation:
    python3 scripts/factory/adapters.py reconcile --backend "$backend" --task "$task" --binding "$binding" --observation "$observation"

# SF-04 tranche 1 : GET seul via un port-forward local ; clé dans OPENHANDS_SESSION_API_KEY.
factory-observe-openhands $plan $base_url:
    python3 scripts/factory/openhands_observe.py --plan "$plan" --base-url "$base_url"

factory-cutover-check $receipt:
    python3 scripts/factory/adapters.py cutover-check --receipt "$receipt"

# TrueNAS heartbeat and morning briefing <- this checkout: collectors, heartbeat job check and scratch, cron job, no restart.
truenas-apply-heartbeat:
    scripts/heartbeat/apply-truenas.sh

plan:
    python3 scripts/check-target-contract.py

# Coder devbox and agent contract (offline, read-only): docs/coder-agent.md.
devbox-plan:
    python3 scripts/check-devbox-contract.py

# Pin the devbox base images by digest (registry API, then local tools); `--via truenas` resolves there.
devbox-pin *args:
    python3 scripts/coder/pin-devbox-images.py {{args}}

# Production path, one command: read-only preflight, or `--apply` with NABLA_RUNTIME_CHANGE_APPROVED=yes.
truenas-deploy-coder *args:
    scripts/coder/deploy-truenas.sh {{ args }}

# Préchauffe mise et pre-commit des dépôts agents dans le home persistant de la devbox (sans redémarrage).
devbox-prewarm *repos:
    bash scripts/coder/devbox-prewarm.sh {{repos}}

# Runtime egress proof of the devbox (read-only): direct route blocked, allowlist only.
devbox-egress-check:
    scripts/coder/check-devbox-egress.sh

# TrueNAS, once: devbox directories, host key, Gateway client key, known_hosts.
truenas-bootstrap-coder:
    scripts/coder/bootstrap-truenas.sh

# TrueNAS coder agent <- this checkout, no restart. Optional: CODER_TELEGRAM_GROUP_ID=-100...
truenas-apply-coder:
    scripts/coder/apply-truenas.sh

# TrueNAS coder job: fastapi-sample-daily-improvement (default), <repo>-roadmap-pass, or all.
truenas-apply-coder-cron job="fastapi-sample-daily-improvement":
    scripts/coder/apply-cron-truenas.sh {{job}}

# Score des PR de l'agent (Workstation : gh + ControlMaster TrueNAS) : historique, tendance, et
# tendance publiée dans la devbox pour le rapport de passe. footer=apply met à jour le pied de chaque PR.
pass-scorecard footer="" dir="~/w/nabla-ops/logs/openclaw-scorecard":
    mkdir -p {{dir}}
    python3 scripts/coder/pr-scorecard.py --history {{dir}}/history.jsonl --trend {{dir}}/trend.json {{ if footer == "apply" { "--apply-footer" } else { "" } }}
    ssh -o BatchMode=yes truenas "sudo -n install -o 0 -g 1001 -m 0440 /dev/stdin /mnt/cpool/openclaw-devbox/home/.openclaw-scorecard.json" < {{dir}}/trend.json

# Passes de la devbox vers Langfuse ; rejouable. À lancer par `bw-session run` : la clé, créée par nabla-compose
# (scripts/langfuse/provision-pass-project.py), est lue dans Vaultwarden et jamais affichée.
pass-langfuse dir="~/w/nabla-ops/logs/openclaw-scorecard":
    #!/usr/bin/env bash
    set -euo pipefail
    mkdir -p {{dir}}
    item=$(bw get item nabla/prod/langfuse-pass)
    field() { jq -er --arg f "$1" '.fields[] | select(.name == $f) | .value' <<<"$item"; }
    LANGFUSE_PASS_PUBLIC_KEY=$(field LANGFUSE_PASS_PUBLIC_KEY)
    LANGFUSE_PASS_SECRET_KEY=$(field LANGFUSE_PASS_SECRET_KEY)
    export LANGFUSE_PASS_PUBLIC_KEY LANGFUSE_PASS_SECRET_KEY
    ssh -o BatchMode=yes truenas "sudo -n sh -c 'cat /mnt/cpool/openclaw-devbox/home/.pass-triage/*/passes.jsonl'" > {{dir}}/passes.jsonl
    python3 scripts/coder/pr-scorecard.py --langfuse {{dir}}/passes.jsonl --history {{dir}}/history.jsonl

# Point de départ de toute reprise par Claude (Workstation, gh, lecture seule) :
# sauvegardes openclaw/backup/* des passes non publiées et action recommandée.
coder-backups *repos:
    python3 scripts/coder/backup-index.py {{repos}}

# Diagnostic d'un job coder en timeout (Workstation, lecture seule) : saturation TrueNAS,
# repli local, appel bloqué avant le relais. Commande donnée par l'alerte du heartbeat.
coder-timeout-diag start minutes="30":
    python3 scripts/coder/job-timeout-diag.py --start "{{start}}" --minutes {{minutes}}

# TrueNAS Gateway restart between coder passes only: check (read-only, default) or apply.
truenas-restart-gateway mode="check":
    scripts/coder/restart-gateway-truenas.sh {{mode}}

# Explicit: delete the coder agent (prunes its sessions), its provider and group; stop the devbox.
truenas-rollback-coder:
    scripts/coder/rollback-truenas.sh

# Workstation Gateway <- this repository (read-only: hashes and states only).
workstation-plan:
    python3 scripts/workstation/openclaw-workstation-gitops.py plan

# Strict: non-zero unless the live Gateway matches this repository.
workstation-check:
    python3 scripts/workstation/openclaw-workstation-gitops.py check

# Explicit, merged config only: private 0600 backup, atomic replace, no restart.
workstation-apply-heartbeat:
    python3 scripts/workstation/openclaw-workstation-gitops.py apply-heartbeat

# Explicit: existing digest job only; pass runtime_message_sha256 from workstation-plan.
workstation-apply-digest $expected_sha:
    python3 scripts/workstation/openclaw-workstation-gitops.py apply-digest --expected-message-sha "$expected_sha"

# Manual and read-only: Vercel CLI must be authenticated on this workstation.
# NEVER run this from the OpenClaw heartbeat or public Next.js functions.
vercel-finops:
    node scripts/finops/check-vercel-team.mjs --live --strict

# Offline analysis of a private export (file is never committed).
vercel-finops-file file:
    node scripts/finops/check-vercel-team.mjs --input "{{file}}" --strict

# Manual, read-only FinOps diagnostics. Never run automatically by OpenClaw.
vercel-finops-test:
    node --test tests/vercelUsageBudget.test.mjs scripts/finops/check-vercel-team.test.mjs scripts/heartbeat/vercelFinops.test.mjs scripts/heartbeat/vercel-finops.test.mjs

# Manual end-to-end CPU sample: authenticated workstation -> sanitized NAS report.
# The hourly heartbeat itself never invokes Vercel or copies credentials.
vercel-finops-refresh:
    bash scripts/heartbeat/collect-publish-vercel-finops.sh

# Publish an already-sanitized private report from the workstation.
truenas-publish-vercel-finops file:
    bash scripts/heartbeat/publish-vercel-finops.sh "{{file}}"

# Owner: private client of the active TrueNAS Gateway. No local Gateway start.
workstation-openclaw-tunnel:
    ssh -N -T -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=yes -L 127.0.0.1:18789:127.0.0.1:18789 truenas

# Owner/operator only: statuses, never mailbox/calendar contents. Needs existing SSH/sudo.
workstation-google-check:
    scripts/workstation/check-google-truenas.sh

# Explicit approved deploy, merged source only: no restart, no cron edits.
truenas-apply-google-workspace:
    scripts/heartbeat/apply-google-truenas.sh

# Owner: isolated CLI profile; health/tui own a fresh SSH tunnel for this invocation.
workstation-openclaw-client $action:
    python3 scripts/workstation/openclaw-remote-client.py "$action"
