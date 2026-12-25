# Tâches — Traçage des passes et sous-agents OpenHands

## 1. Identité et journal des passes

- [x] 1.1 [CODE] `start` calcule `PASS_ID`, `report` le cite ; chaque item de `issued` garde préfixe, début et issue (test hermétique). CODED/TESTED le 24/12 ; passe devbox réelle : voir « Recette ».
- [x] 1.2 [CODE] La devbox publie un état de passe expurgé (sans chemin privé ni contenu) lisible par la Workstation. CODED/TESTED le 24/12 : `~/.pass-triage/<dépôt>/passes.jsonl`, une ligne par passe, liste positive de champs ; lecture réelle : voir « Recette ».

## 2. Export Langfuse (Workstation)

- [ ] 2.1 Créer la clé Langfuse dédiée au projet des passes par script (nabla-compose `scripts/langfuse/provision-pass-project.py`, décision du propriétaire du 24/12 : tout en IaC) : CODED, apply NOT_RUN (accès TrueNAS).
- [x] 2.2 [CODE] `pr-scorecard.py --langfuse` : trace par passe, span par item, coût et modèle des SpendLogs, identifiants dérivés du `PASS_ID` (export idempotent, tests sans réseau). CODED/TESTED le 24/12 : `just pass-langfuse`.
- [x] 2.3 [CODE] Scores `confidence`, `efficiency`, `usd_per_point` par PR et score d'issue par item ; expurgation des champs suspects. CODED/TESTED le 24/12.
- [ ] 2.4 Réception : une semaine de passes visible par dépôt, modèle et type d'item ; comparaison avec le scorecard.

## 2bis. Mesure des routes PT-01/R2

- [ ] 2.5 [CODE] Étendre le schéma expurgé existant et ses lecteurs pour file/type/tâche, modèle demandé/attesté, skills effectivement chargés, tokens/coût/durée mesurés ou NOT_RUN, SHA/gates et progrès. Fixtures : modèle différent, absence de métrique, docs seules pour CODE et export idempotent ; ne pas créer un second journal et ne jamais exporter de contenu privé. **R2 CODED/TESTED (25/12)** : métadonnées route, modèles observés, coût/token mesurés ou NOT_RUN, score functional_delivery distinct, pas d'imputation SpendLogs devbox ; test de non-régression. Reste collecte réelle des skills et qualification de backend LiteLLM.
  - [x] 2.5.1 [CODE] Champ route, métriques attestées ou NOT_RUN, score de livraison séparé ; tests hermétiques.
- [ ] 2.6 Recevoir une comparaison mesurée CPU/GPT-4.1/Astra sur les trois catégories, à budget autorisé et au SHA exact ; vérifier que Langfuse ne compte pas une maintenance comme progrès fonctionnel. Recette réelle NOT_RUN.

## 3. Sous-agents OpenHands

- [x] 3.1 Sonde du 20/12 : sous-agents de projet chargés depuis `.agents/agents/*.md`, `task_tool_set` absent des outils par défaut, critic par service dédié seulement.
- [x] 3.2 Sous-agents versionnés `pass-explorer` (lecture seule) et `pass-verifier` (porte et critère, sans écriture) dans `deploy/openhands/agents/`.
- [ ] 3.3 Profil Agent Canvas `pass` (nabla-compose) : `task_tool_set` déclaré, `tool_concurrency_limit: 2`, `critic_enabled: false`, script `check` puis `apply` versionné.
- [ ] 3.4 Export OTLP d'OpenHands vers le Langfuse TrueNAS (variables du déploiement Talos, clé lue dans Vaultwarden).
- [ ] 3.5 Réception : une tâche de passe déléguant à `pass-verifier`, conversation enfant visible dans Langfuse sous la session parente, aucun appel critic externe.

## 4. Recette

Validations impossibles sans SSH TrueNAS (indisponible depuis le 23/12), à rejouer au retour de l'accès.

| Tâche | Commande | Critère | Reçu |
| --- | --- | --- | --- |
| 1.1 | après déploiement du moteur et une passe devbox : `ssh -o BatchMode=yes truenas 'sudo -n docker exec openclaw-gateway node openclaw.mjs cron list --json --timeout 60000'` pour situer la passe, puis lire son compte rendu | une ligne `PASS_ID : <dépôt>-<AAAAMMJJ>-<sha7>`, une issue par item | NOT_RUN |
| 1.2 | après la même passe : `ssh -o BatchMode=yes truenas 'sudo -n tail -n 1 /mnt/cpool/openclaw-devbox/home/.pass-triage/<dépôt>/passes.jsonl'` | même `pass_id` que le compte rendu, une entrée par item, aucun chemin ni texte d'item | NOT_RUN |
| 2.2 | clé 2.1 créée : `bw-session run just pass-langfuse`, deux fois de suite | 1er envoi : une trace par passe, un span par item, coût lu ; 2e : « aucune passe terminée à exporter » | NOT_RUN |
| 2.3 | `just pass-scorecard`, puis la commande de 2.2 | un score `outcome` par item, `confidence`, `efficiency` et `usd_per_point` sur la dernière passe de chaque PR close | NOT_RUN |

Décision du 24/12 (2.3) : une PR n'est notée qu'une fois close, sa note ne change plus. La raison d'un parquage
est du texte d'item : elle reste dans la PR, le span n'en porte que l'issue (`parqué` ou `bloqué`).

Deux passes du même jour parties du même HEAD ont le même `PASS_ID` : l'état publié les distingue par `started`,
et l'export (2.2) dérive l'identifiant de trace des deux. Une passe coupée avant `report` n'y figure pas.

Décision contestée le 23/12 : la clé Langfuse (2.1) est un secret, donc réservée au propriétaire, mais elle
ne bloque que l'export réel (2.4). Variables attendues : `LANGFUSE_PASS_PUBLIC_KEY` et `LANGFUSE_PASS_SECRET_KEY`. 2.2 et 2.3 se codent et se testent sans réseau, clé lue dans l'environnement.

La roadmap conserve la priorité et les preuves ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
