# Proposition — Revue des propositions cyber et SOAR simulé (CB-08/09)

## Why

Une recommandation IA de FastAPI ne constitue pas un incident confirmé ni une autorisation de remédiation. Préparer l'étape SOAR de la roadmap CyberBench tout en conservant les alertes et le briefing déterministes.

## What Changes

P2 : projection privée de recommandations needs_validation, simulation de workflows avec preuves, approbation et rollback ; P3 : étude des écarts XDR/Deception avec Compose, sans activation.

## Capabilities

### New Capabilities

- `cyberbench-response-review` : revue et simulation contrôlée des recommandations cyber.

### Modified Capabilities

Aucune. Préserver `complete-independent-security-audit`, `complete-factory-pass-triage`, HP-11 et le contrat Compose `define-intrusion-alerting`.

## Impact

OpenClaw possède Gateway, revue des propositions et orchestration simulée ; FastAPI possède les findings et suggestions, Compose les sources et états d'alertes. Aucun nouveau cron, agent privilégié, connecteur, notification réelle ou modèle installé.
