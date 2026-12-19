# Proposition — Réception des collecteurs et outils propriétaires

## Why

Migrer les résidus GOOGLE-01/02, FinOps Vercel, NET-01, CRYPTO-01 depuis la [roadmap canonique](../../../docs/roadmap.md) sans refaire les acquis ni transformer les décisions en installations.

## What Changes

- GOOGLE-01/02 : CLI propriétaire sans nouveau connecteur.
- FinOps : Relevé et alertes Vercel.
- NET-01/CRYPTO-01 : Diagnostic et transports.

## Capabilities

### New Capabilities

- `gateway-collectors` : Réception des collecteurs et outils propriétaires.

### Modified Capabilities

Aucune ; HP-11/AISEC garde son changement distinct `add-agent-injection-evaluation`.

## Impact

Contrats et tâches, sans modification implicite du runtime. OpenClaw possède Gateway, agents, triage et collecteurs ; Compose/Workstation possèdent l'infrastructure et les accès. Les références et décisions restent dans la roadmap.
