# Proposition — Réception Software Factory et moteur commun

## Why

Migrer les résidus SF-01, SF-03, SF-04, SF-05, PT-01, H11/H20 depuis la [roadmap canonique](../../../docs/roadmap.md) sans refaire les acquis ni transformer les décisions en installations.

## What Changes

- SF-01 : Retours PR et Telegram traçables.
- PT-01 : Parité des extensions.
- SF-04 : Admission, transport et vérification.
- SF-05/SF-03 : Pilote et benchmark indépendant.

## Capabilities

### New Capabilities

- `factory-pass-triage` : Réception Software Factory et moteur commun.

### Modified Capabilities

Aucune ; HP-11/AISEC garde son changement distinct `add-agent-injection-evaluation`.

## Impact

Contrats et tâches, sans modification implicite du runtime. OpenClaw possède Gateway, agents, triage et collecteurs ; Compose/Workstation possèdent l'infrastructure et les accès. Les références et décisions restent dans la roadmap.
