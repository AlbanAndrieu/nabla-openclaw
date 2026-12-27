# OpenSpec — mode d'emploi du dépôt

Le CLI est épinglé à **2.4.1** dans `tooling/package-lock.json`. Node.js
22.20+ (Node 24 recommandé, conformément au toolchain Nabla). Les commandes
s'exécutent depuis la racine du checkout isolé, sans installation globale :

```bash
npm ci --prefix openspec/tooling --ignore-scripts --no-audit --no-fund
export OPENSPEC_TELEMETRY=0
./openspec/tooling/node_modules/.bin/openspec --version
./openspec/tooling/node_modules/.bin/openspec init --tools none --scope project --no-animation
./openspec/tooling/node_modules/.bin/openspec list
./openspec/tooling/node_modules/.bin/openspec validate --all --strict
```

`init` conserve le config existant ; aucune installation de skills globaux.
Les agents suivent `AGENTS.md` et les skills déjà revus. Ne pas exécuter
`archive` tant que les tâches et la preuve de réception du changement ne
sont pas terminées. Une spec dans `changes/` est une cible, non l'état
déployé. Les specs acceptées rejoignent `specs/` lors de l'archivage revu.

Étiquettes des tâches : `[CODE]` = livrable hors ligne, que pass-triage choisit
dans l'ordre du tableau ci-dessous ; `[OWNER]` = action réservée ; sans étiquette =
réception runtime. Une tâche sans étiquette n'est jamais proposée : séparer sa part
codable. Une validation impossible faute d'accès va dans la section « Recette » du
`tasks.md` (commande, critère, `NOT_RUN`) et n'arrête pas la livraison.

Les roadmaps restent les index des priorités, identifiants historiques,
responsabilités, blocages et reçus. Pour tous les lots migrés,
`changes/<id>/tasks.md` est le seul backlog détaillé ; conserver les IDs
TP/HP/W15/AISEC/A9 et les preuves historiques sans recréer de tâches.
Écrire les propositions, décisions et scénarios en français ; seuls les
mots clés syntaxiques OpenSpec restent en anglais. Le CLI valide la
structure, pas la sécurité ni la réalité du runtime.

Aucune modification de service, d'identité, de réseau, d'OS ou activation
issue de cette initialisation. Appliquer les gates locales et les PR Draft.

## Lot HP-11 — évaluation de l'agent

- [Changement OpenSpec](changes/add-agent-injection-evaluation/proposal.md) — démonstration d'injection indirecte via des documents fictifs.
- [Contrat vérifiable](changes/add-agent-injection-evaluation/specs/agent-injection-evaluation/spec.md) — frontières de confiance, identités, allowlists et refus.
- [Tâches et réception](changes/add-agent-injection-evaluation/tasks.md) — uniquement les résidus HP-11 ; H04 BLOCKED tant que Compose ne fournit pas les reçus d'isolation.

Les lots H05/H17/H13/H10/H16/H04/H19/H18 et P1/P2 du projet FastAPI sont suivis dans [la PR #583](https://github.com/AlbanAndrieu/fastapi-sample/pull/583) ; ne pas recopier ces tâches dans OpenClaw.

## Correspondance des chantiers restants

Ordre et preuves : [roadmap canonique](../docs/roadmap.md). Les lots ci-dessous ne représentent que les résidus, avec les tâches et critères de réception dans OpenSpec ; conserver les décisions et les états historiques dans la roadmap.

| IDs | Changement |
| --- | --- |
| SF-01, SF-03, SF-04, SF-05, PT-01, H11/H20 | [complete-factory-pass-triage](changes/complete-factory-pass-triage/tasks.md) |
| GOOGLE-01/02, FinOps Vercel, NET-01, CRYPTO-01 | [complete-gateway-collectors](changes/complete-gateway-collectors/tasks.md) |
| H13, CRYPTO-01, audit sécurité quotidien | [complete-independent-security-audit](changes/complete-independent-security-audit/tasks.md) |
| Traçage des passes, mesure SF-04 | [add-pass-tracing-subagents](changes/add-pass-tracing-subagents/tasks.md) |
| CB-08/09 — CyberBench / SOAR simulé (P2/P3) | [add-cyberbench-response-review](changes/add-cyberbench-response-review/tasks.md) |
| HP-11 / AISEC | [add-agent-injection-evaluation](changes/add-agent-injection-evaluation/tasks.md) |

P1 6–9, SF-02, collecte quotidienne déjà reçue, et onboarding Google API/UI ne sont pas à rejouer ; le retrait historique Compose reste parqué. Aucun changement de priorité ni activation de la factory.
