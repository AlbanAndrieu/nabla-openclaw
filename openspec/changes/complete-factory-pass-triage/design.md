# Conception — Réception Software Factory et moteur commun

## Contexte et décisions

SF-01, SF-03, SF-04, SF-05, PT-01, H11/H20 : conserver les preuves historiques et réutiliser les scripts, services et contrats existants. La première tâche non cochée compatible avec la priorité est le point d'entrée ; une preuve manquante reste NOT_RUN, jamais DOWN ou ACCEPTED.

## Responsabilités et dépendances

- **SF-01** — Recetter sélection d'un ITEM, identifiants durables des commentaires GitHub, réception Telegram et statut NOT_RUN distinct de FAIL. Vérifier un seul accusé sur correction au SHA prouvé.
- **PT-01** — Recevoir les extensions FastAPI, Compose, Site/Bababou et autres profils autorisés au même SHA, avec reçus et portes L1/L2/L3 réelles. Conserver six dépôts en mode local, tests hermétiques et parité #93 ; corriger seulement les écarts. Ne pas installer automatiquement ni déplacer le scheduler.
- **SF-04** — Terminer câblage admission/transport de #90 et bundle natif, runner et vérificateur indépendant ; contrôler identité de tâche, non-réémission, rollback testé et scopes GitHub App dédiés. Slack F18 en sortie seule, secrets non exportés. Aucun double cron, writer ou élargissement de dépôt.
- **SF-05/SF-03** — Recevoir les 13 scénarios (modèle simulé puis Ollama local-only via LiteLLM, modèles cloud uniquement selon autorisation/budget), CPU/RAM/disque, coûts, latence, sauvegarde PV et retour arrière avec Compose H11 et Workstation W16. Vérifier trois jobs spécialisés et un seul ordonnanceur avant bascule, sans HOME, socket hôte, accès admin ni GPU implicite.

## Risques et rollback

Conserver le contrôle de l'arbre Git propre, les gates natives, le moindre privilège et les preuves privées expurgées. Aucun nouveau cron, token réel en Git, accès admin, installation de skill externe ou déploiement implicite. Avant toute recette connectée : accord opérateur, sauvegarde et retour arrière documentés ; ne pas retirer un ancien chemin avant parité et réception. Les mesures d'un autre SHA ne prouvent pas le HEAD.

## PT-01/R2 — architecture cible et arbre de décision

État source au 25/12 : le chemin historique `choose_item/code_task` et le chemin OpenHands `delegate/offline_tasks` divergent (indentation, fallback roadmap, Ready). Le cron direct Gateway (`apply-cron-truenas.sh`), la gate Workstation (`pass-gate.sh`) et l'automation Canvas (`openhands-automation.py`) ne constituent pas encore un ordonnanceur unique. Un profil Canvas actif n'est pas une preuve du modèle demandé. Ce sont des constats du code, pas de l'installation.

```mermaid
flowchart TD
    T[Déclencheur planifié] --> G{Admission, verrous, quota et GitHub lisibles ?}
    G -->|Non| N[NOT_RUN / BLOCKED — aucun modèle]
    G -->|Oui| S[Triage commun, sans modèle]
    S --> L{File}
    L -->|Maintenance| M[Retours PR Draft / CI reproductible / format / docs]
    L -->|Livraison| C[Première tâche CODE libre selon le dépôt]
    M --> K{Nature de l'item}
    C --> K
    K -->|Ready, réservé, runtime, décision| P[Lecture seule / parquer / prochain item indépendant]
    P --> S
    K -->|Aucun item admissible| I[IDLE — aucun modèle]
    K -->|Format mécanique| F[CPU — outils natifs]
    K -->|Docs seules| D[OpenHands — GPT-4.1 via LiteLLM]
    K -->|Code ou tests| A[OpenHands — Astra via LiteLLM]
    F --> V{Diff autorisé et gates au SHA exact ?}
    D --> V
    A --> V
    V -->|Non| B[Refus de publication / reçu]
    V -->|Oui| R[Draft uniquement / reçu commun]
    R --> Q[Recette runtime séparée / NOT_RUN si inaccessible]
```

| Couche | Propriétaire | Contrat |
| --- | --- | --- |
| Triage, verrous, files, routage, skill, publication | nabla-openclaw | Une sélection commune pour `start` et `delegate`, résultat typé et déterministe ; aucune logique métier dupliquée dans un prompt |
| Exécution | OpenHands via devbox/worker Talos | Modèle explicite par conversation ; aucun changement de profil actif global |
| Modèles, clés scoped, worker, scheduler déployé | nabla-compose | Alias LiteLLM revus et plafonnés, H11/H20 ; aucun secret dans le dépôt |
| Capacité et isolation hôte | ansible-workstation | W16 CPU, pas de HOME, USB, GPU ou socket hôte, pas de nouveau cron local |
| Faits et gates projet | FastAPI, sites, Compose, Workstation, YubiKey | Extensions contrôlées/épinglées ou profils existants, pas de second moteur |
| Reçus et mesure | OpenClaw, Langfuse local | Journal existant `passes.jsonl`, corrélation à la preuve de gate et au coût réel ; [lot traçage](../add-pass-tracing-subagents/tasks.md) |

### Contrat de routage à implémenter : pass-routing/v1

- Entrées : dépôt/base SHA, file `maintenance|delivery|auto`, tâches OpenSpec ouvertes (y compris indentation et IDs alphanumériques), dépendances, claims actifs, état PR/CI, budget et capacité d'exécution prouvée. Sortie : identifiant stable de tâche, type `FORMAT|DOC|CODE|RUNTIME_WAIT|IDLE|BLOCKED`, file, chemin/ID OpenSpec, raison, route demandée, échéance, gates, périmètre de fichiers ; contrat versionné, fixtures communes. Les extensions fournissent uniquement des faits bornés ; un format/protocole/empreinte inconnu bloque.
- Maintenance ne monopolise pas la livraison : défaut fonctionnel ou de CI à corriger sur une Draft propre, puis formatage/réconciliation ; une file livraison réservée peut choisir un CODE indépendant malgré une Ready ou une maintenance locale. Aucune mutation Ready, aucune nouvelle branche pour une tâche déjà réclamée (tâche/change, pas seulement préfixe de branche). Conserver priorité et dépendances par dépôt ; un runtime manquant n'autorise ni fallback textuel vers sa ligne roadmap, ni nouvelle demande au propriétaire. Si aucun changement admissible, IDLE.
- FORMAT : formatter natif déterministe, exécution bornée, diff autorisé, deuxième passage idempotent et test/gate. DOC : GPT-4.1 via l'alias OpenHands explicite `litellm_proxy/gpt-4.1-code` (mapping versionné `openai/gpt-4.1`, à vérifier, pas de fallback vers Astra). DOC ne peut modifier ni code, tests, IaC, workflows, AGENTS/skills/politiques de sécurité, droits ni critères de réception ; les faits et cases cochées requièrent preuve. CODE : Astra via alias OpenHands explicite `litellm_proxy/gpt-6-astra`, code/test et docs liées ; un fallback non-Astra pour CODE n'est admissible que si explicitement autorisé et enregistré, dans le budget ; aucun fallback Claude, aucune route cloud implicite. Ne pas utiliser `coder` opaque ni l'alias de chat par défaut comme preuve de modèle.
- Si une tâche DOC/FORMAT révèle un besoin CODE, ne pas élargir le diff ni lancer un second modèle : abandon contrôlé, reclassification dans une future file livraison. Si l'alias, le quota, les capacités worker ou les données GitHub manquent : BLOQUÉ/NOT_RUN sans appel. Pour Canvas, profil explicite validé par conversation ou refus ; privilégier le lanceur worker OpenHands existant. Ne pas configurer un second runner ni muter un profil global.
- Au plus un item neuf par passe ; budget explicite et réserve de finalisation (FastAPI : 1 440 s, réserve 240 s), arrêt si délai/lock/quota. Après gate au HEAD exact : une Draft (aucun merge), acquittement uniquement d'une preuve livrée ou décision de parquage tracée, jamais de la simple existence d'une conversation. Maintenance et livraison sont comptées séparément : une doc/CI seule ne ferme pas une tâche fonctionnelle ; pour CODE, diff code/test pertinent, tâche fermée, L1 PASS sur SHA exact ; L2/L3/recette non prouvés restent NOT_RUN. Aucun skip CI, affaiblissement de gates, élargissement de scope ou exposition.
- Transition : tests hermétiques d'abord, puis pilote explicite réversible. Inventorier et vérifier les trois chemins planifiés ; un seul ordonnanceur et un seul writer actifs par dépôt, verrou partagé et idempotence inter-exécutants. Déléguer la devbox à OpenHands au lieu d'appeler Astra directement. Bascule conditionnée par la recette PT-01 existante (trois passes livrées par profil et gates comparées, absence de double exécution, rollback). Ne pas supprimer wrappers/cron avant preuve ; ne pas activer un job supplémentaire. Le rollback désactive la nouvelle route avant restauration de l'unique ancienne.

### Déclinaisons OpenSpec (contrats de parité, non copies du moteur)

| Dépôt | Lot déjà existant ou ajouté |
| --- | --- |
| fastapi-sample | [verify-integrations-agent-parity-p1](https://github.com/AlbanAndrieu/fastapi-sample/tree/master/openspec/changes/verify-integrations-agent-parity-p1) — H05/H17, files natives, reçus |
| nabla-compose | [receive-factory-governance-h11-h20](https://github.com/AlbanAndrieu/nabla-compose/tree/master/openspec/changes/receive-factory-governance-h11-h20) — worker, alias, bascule scheduler |
| nabla-site-alban | [receive-quality-agent-parity-a1-a8](https://github.com/AlbanAndrieu/nabla-site-alban/tree/master/openspec/changes/receive-quality-agent-parity-a1-a8) — gates et politique Site |
| nabla-site-bababou | [complete-agent-parity](https://github.com/AlbanAndrieu/nabla-site-bababou/tree/master/openspec/changes/complete-agent-parity) — privacy et parité Site |
| ansible-workstation | [receive-factory-capacity-w16](https://github.com/AlbanAndrieu/ansible-workstation/tree/master/openspec/changes/receive-factory-capacity-w16) — capacité, gate OS, W12 historique |
| nabla-yubikey | `receive-pass-routing-pt01` — gate hermétique et exclusion matérielle |

Aucune recette homelab n'est exigée de l'agent distant. Garder les tâches de réception NON cochées et poursuivre le CODE indépendant ; la mise en service ne sera attestée que par preuves autorisées.
