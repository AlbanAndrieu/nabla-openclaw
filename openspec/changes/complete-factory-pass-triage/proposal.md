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

## Évolution PT-01 — routage des passes (25/12/2026)

Le moteur commun doit séparer triage déterministe, entretien documentaire et livraison de code. GPT-4.1 via LiteLLM est réservé à la réconciliation documentaire ; Astra n'est admissible que pour le code et les tests. Le formatage mécanique reste sans LLM. OpenHands est l'exécutant de référence, y compris pour la devbox ; OpenClaw orchestre, sans second writer. Les six consommateurs gardent les gates, leur ordre de priorité et les faits de leur dépôt. Cette extension des exigences existantes ne réouvre aucun acquis ni n'autorise une activation connectée.
