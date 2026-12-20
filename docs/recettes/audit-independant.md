# Recette — vérification indépendante de l'audit sécurité quotidien

## Item
Audit complet indépendant, `docs/roadmap.md` (H13) ; OpenSpec
`complete-independent-security-audit`, tâche 1.1. Code livré : sous-commande
`security-audit-run.py verify` et sous-agent OpenHands
`deploy/openhands/agents/audit-verifier.md`.

## Préconditions
- Un run scellé (`summary.json` présent) avec au moins un `needs_validation`
  dans `/home/coder/security-audit-skill/<dépôt>/run-<date>` de la devbox.
- OpenHands Agent Canvas joignable depuis la Workstation
  (`~/w/nabla-ops/scripts/oh-api.sh`), sous-agents de projet chargés depuis
  `.agents/agents/`, worker sans egress ni secrets.
- Les hypothèses restent dans le homelab : copie 0600 hors Git, supprimée
  après la recette.

## Commandes
```bash
# 1. Copier findings.json du run (lecture seule) et lancer audit-verifier sur
#    le checkout au source_ref du run ; récupérer verified-findings.json.
# 2. Rattacher les verdicts au run, sur la devbox :
python3 scripts/coder/security-audit-run.py verify --day <date> \
  --skill <compose>/.agents/skills/security-audit \
  --verified verified-findings.json --verifier openhands:audit-verifier
# 3. Contrôler le reçu sans afficher les constats :
jq '{independent_verification, confirmed_findings, rejected_findings, needs_validation_findings}' \
  /home/coder/security-audit-skill/<dépôt>/run-<date>/verification-summary.json
```

## Critères d'acceptation
- `verify` sort 0 avec `independent_verification: PASS`, un verdict par
  empreinte scellée ; `manifest.json` inchangé.
- La conversation OpenHands ne montre ni appel réseau sortant ni secret.
- Un second `verify` sur le même run est refusé (`AUDIT_CONTENT_INVALID`).
- L'export DefectDojo des verdicts (`verified=true` pour `confirmed`) reste à
  câbler dans `export-security-audit-findings.py` de nabla-compose : hors de
  cette recette.

## Reçu
NOT_RUN
