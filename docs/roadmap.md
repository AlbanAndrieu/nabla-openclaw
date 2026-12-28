# Roadmap consolidée — nabla-openclaw (26 novembre 2026)

> **Recettes en attente (Workstation)** : [roadmap de recettage](roadmap-recettage.md), à traiter avant le reste par l'agent [`nabla-recette`](../skills/nabla-recette/SKILL.md).

> Réconciliation OpenSpec du 19/12/2026 : P1 6 à 9 faits (vérifiés), 10 parqué en `DÉCISION` (vit dans nabla-compose). Les reçus et les décisions ci-dessous restent l'index canonique ; [les tâches actives](../openspec/README.md#correspondance-des-chantiers-restants) sont uniquement détaillées dans OpenSpec. Aucun acquis n'est rouvert.

**Passe du 26/11 (PR Draft #36) :** briefing et digest du 26/11 **ACCEPTED** avec le budget de 2 USD / 7 jours. Devbox saine (egress 16/16, sandbox, SSH), mais 6 jobs coder sur 7 échouaient depuis le 20/11 : cinq dépassent le délai fixe de setup d'OpenClaw (60 s) dans la saturation IO de TrueNAS de 01:15 à 07:30 (fenêtre de nuit de nabla-compose, depuis le 17/11), et la passe nabla-yubikey ne clonait pas son dépôt. Correctifs **CODED/TESTED** : jobs en vagues de deux avant minuit, clone imposé, contrôle heartbeat `coderjobs` des jobs en échec répété. Horaires coder **DEPLOYED** le 27/11 à 00:25 depuis la branche (`150369b`, accord du propriétaire) : 7 jobs redéclarés, prochains départs 21:00 à 23:30, clone présent dans les 5 messages de passe. Le collecteur `coderjobs` reste `NOT_RUN` (`just truenas-apply-heartbeat` après fusion). **ACCEPTED** `NOT_RUN` jusqu'au relevé du 28/11 au matin. **27/11, demande du propriétaire** : passes de roadmap toutes les heures de 08:00 à 23:00, décalées de 12 min par dépôt, 24 min max (skill recalée sur cette durée) ; référent à 00:30, amélioration quotidienne à 00:45. Clé `coder` relevée de 11 à 90 USD / 7 jours (80 passes par jour à environ 0,15 USD ; nabla-compose, `update-budget`, dépense conservée). Tout est **DEPLOYED** le 27/11 vers 00:36 depuis `8c360c6` : skill installée (empreinte vérifiée), 7 jobs redéclarés sans doublon, premières passes à 08:00. Relevé du 27/11 à 09:00 (lecture seule) : 7 jobs sur 7 `ok`, `consecutiveErrors` à 0, comptes rendus livrés, amélioration quotidienne `ok` à 00:45 en 105 s : le délai de setup est **ACCEPTED**. Deux passes sur cinq sont creuses : nabla-site-alban (10 s) et nabla-yubikey (8 s) décrivent un clone « PASS » sans un seul appel d'outil, et fastapi-sample rend la main au bout de 49 s sur « je poursuivrai » pendant ses tests. OpenClaw n'offre pas de `tool_choice` pour un job planifié : le message de passe reprend les rappels agentiques du guide GPT-4.1 (un seul tour, aucune valeur sans sortie d'outil, `process poll` pour les commandes longues), **CODED/TESTED**, à réappliquer par `just truenas-apply-coder-cron all`. Relevé du soir (65 runs) : ~40 passes creuses et fastapi-sample#460 hors Draft, réduite à un fichier de notes d'une ligne, roadmap toujours réconciliée au 22/11 : skill (réconciliation quotidienne, 3 propositions d'amélioration, compte rendu comme corps de PR, pas de fichier de notes) et wrapper `gh` de la devbox (`--draft` imposé, `pr ready`/`pr merge` refusés) **CODED/TESTED**, `DEPLOYED` `NOT_RUN`.

**Passe du 25/11 ([échecs Telegram](runbooks/2026-11-25-telegram-failures.md)) :** #28 à #34 fusionnées depuis le 22/11. Le Gateway relayait des échecs en série. Leurs causes : budget à vie de `openclaw-main` épuisé (heartbeat et digest bloqués), LiteLLM Workstation sans DNS dans Docker, devbox restée en 0.1.0 (le sous-module TrueNAS n'avait pas suivi le pin), contrôle `coderruns` cassé par le marqueur `OPENCLAW_CLI=1` de l'outil `exec`. Tout est **DEPLOYED** le 25/11 : budget 2 USD / 7 jours, override DNS du LiteLLM Workstation, coder `c6b3a8b` (devbox 0.2.0, egress vérifié, 7 jobs redéclarés), collecteur corrigé. Acceptation la nuit du 25 au 26/11 : **NOT_RUN**.

**Passe du 22/11 :** #26 et #27 fusionnées (devbox sur cinq dépôts, une passe de roadmap par nuit et par dépôt) ; déploiement en attente du pin nabla-compose#437 ([état de la boucle](runbooks/2026-11-21-roadmap-loop-state.md), passe 3).

**Passes du 21/11 ([état de la boucle](runbooks/2026-11-21-roadmap-loop-state.md)) :** #22 fusionnée le 16/11 ; B2 réglé par nabla-compose #427 (pin `a195898`, 20/11) ; B1 réappliqué le 21/11 (collecteur `0f52f1ea…` = `master` sur TrueNAS, relevé par la session nabla-compose, **DEPLOYED**). Passe 2 : statut x-nabla `active` du Gateway et de la devbox, lié au contrat par les deux contrôles (**TESTED**, PR #26). Aucun item restant n'avance sans le propriétaire, un secret (Vaultwarden verrouillé) ou le runtime : jetons Slack, export Vercel, création de l'App GitHub de la devbox. **Décisions du 21/11** : O1, le Slack d'OpenClaw porte les notifications du control plane FastAPI Sample (F18), en sortie seule ; O2, App GitHub dédiée pour la devbox (manifeste codé, [coder-agent.md](coder-agent.md)).

**Passe du 16/11 ([runbook](runbooks/2026-11-16-roadmap-pass-blockers.md)) :** cinq correctifs des 6-10/11 (postgres/redis, Restic, disque monté deux fois, briefing des emails, flux FreshRSS du digest) n'étaient jamais arrivés sur `master` : rapatriés et testés (**CODED/TESTED**, PR Draft #22). L'application du 11/11 depuis `master` a retiré ceux du heartbeat du Gateway TrueNAS (B1, confirmé par empreinte le 16/11 ; à réappliquer après fusion). Dans nabla-compose, #395 a ramené par erreur le pin `apps/openclaw` à `afca101` (B2).

**État vérifié (11/11 au soir) :** [PR #17](https://github.com/AlbanAndrieu/nabla-openclaw/pull/17) fusionnée et **appliquée sur TrueNAS** ; aucun relevé CPU réel validé, car le plan Hobby n'expose pas le CPU actif à la CLI. Reste : **relevé (export manuel) → activation quotidienne si un relevé automatique devient possible**.

## P0 — Rétablir l'accès Google depuis la Workstation (05/12)

> Tâches ouvertes : [complete-gateway-collectors](../openspec/changes/complete-gateway-collectors/tasks.md). Les lignes de statut et les reçus historiques restent ici.

- [ ] **GOOGLE-01 — ACCEPTED (API Gmail et Calendar, UI Workstation), client CLI NOT_RUN** : [lecteur Gmail/Calendar et client distant](google-workspace.md).
  Un seul Gateway TrueNAS, compte `openclaw` en lecture seule, skill main privée,
  sonde indépendante des deux API et profil Workstation distant séparé ;
  aucun transfert de jeton, aucun nouveau droit pour les workers.
  #59 fusionnée ; lecteur et skill **DEPLOYED** le 06/12 à 00:55 depuis `6b7589e`.
  Sonde : Gmail `verified`, Calendar `google_unverified`. Cause : gog v0.33.0 ne
  connaît pas `--timezone` (« unknown flag »). Correctif (`--days` suit `TZ`) et
  remplacement d'une version revue par son SHA-256 : #62 fusionnée, lecteur
  remplacé le 06/12 à 01:01 depuis `eedf134` (`8d4c36a4…`, identique au dépôt).
  Sonde `PASS` : Gmail et Calendar `verified` (**ACCEPTED**). UI depuis la
  Workstation **ACCEPTED** le 06/12 vers 01:10 : tunnel `just
  workstation-openclaw-tunnel`, connexion du propriétaire avec le jeton de
  `gateway.env` (celui de `openclaw gateway auth-token --show` sur la
  Workstation est l'ancien, refusé). Client CLI distant **NOT_RUN**.

- [ ] **GOOGLE-02 — CODED** : client CLI propriétaire avec setup de profil
  privé, garde Workstation/ancien Gateway, pin runtime, tunnel par invocation
  et session main distincte. Le `health` ne remplace pas la sonde Google.
  [Recette](google-workspace.md). Runtime et acceptation **NOT_RUN**.

## P0 — Audit sécurité quotidien (28/11)

> Tâches ouvertes : [complete-independent-security-audit](../openspec/changes/complete-independent-security-audit/tasks.md). Les lignes de statut et les reçus historiques restent ici.

- [x] Job dédié et archive ZFS privée : ✅ **ACCEPTED** (11/12 : runs scellés chaque nuit à 21:30 sur claude-sonnet-5-5 du 08/12 au 11/12, `manifest.json` et `summary.json` présents, rotation des dépôts). Historique :
  les 03/12 et 05/12, gpt-4.1 réserve le run puis abandonne (« sandbox inaccessible »), car
  l'outil `write` ne sort pas de l'espace de session. `finish --from audit` (écriture dans
  l'espace, recopie par le runner) **DEPLOYED** le 05/12 à 23:53 par le déploiement de
  maintenance autorisé (voir PT-01). Le 06/12 à 00:00, les six fichiers arrivent pour la
  première fois, puis une unité `planned` est refusée sans raison visible : raison renvoyée
  (`AUDIT_CONTENT_INVALID`) et fichiers gardés jusqu'au scellement, **DEPLOYED** à 00:05,
  recette au run du 07/12 00:00 : **échec** (« worker task timed out » à 623 s). Cause :
  une tâche worker de la Gateway, pas le plafond du job ; à 00-01 h (snapshots récursifs
  de cpool), les journaux montrent 26 à 31 signes de contention SQLite/IO par heure, contre
  0 à 21-22 h. Job déplacé à **21:30** (`cron edit`, horaire seul : la garde factory bloque
  `apply-cron-truenas.sh`), **DEPLOYED** le 07/12 à 20:00. Run de 21:30 : statut `ok` en
  22 s mais **faux positif** : aucun répertoire de run écrit, résumé inventé par gpt-4.1
  (modèle coder par défaut, dépôt erroné nabla-compose au lieu de fastapi-sample, « run
  scellé » inexistant). Non réceptionné ; modèle du job à décider par le propriétaire.
  [Procédure et décision Git](security-audit-daily.md).
- [ ] Audit complet indépendant dans un sandbox dédié, export privé DefectDojo/SARIF, ingestion FastAPI/CTEM. **Décision du 15/12 :** les `needs_validation` du run quotidien partent dans DefectDojo comme non vérifiés (`Info`, cron TrueNAS de nabla-compose) ; seule la vérification indépendante les confirme. **Décision du 11/12 :** l'environnement dédié est OpenHands sur Talos (SF-05), un worker sans egress ni secrets ; dépend de l'admission et du transport SF-04. **CODED/TESTED le 20/12 :** `security-audit-run.py verify` rattache au run scellé les verdicts d'un vérificateur indépendant (`openhands:audit-verifier`, sous-agent versionné), un par empreinte, sans toucher au manifeste ; recette [audit-independant](recettes/audit-independant.md) NOT_RUN, export DefectDojo `verified=true` à câbler dans nabla-compose.

## P0 — Terminer et appliquer le contrôle Vercel dans le heartbeat

> Tâches ouvertes : [complete-gateway-collectors](../openspec/changes/complete-gateway-collectors/tasks.md). Les lignes de statut et les reçus historiques restent ici.

| Ordre | Statut | Action vérifiable |
| --- | --- | --- |
| 1 — Code et seuils 50/75/90 % | ✅ Implémenté dans #17 | Lecture locale privée, alertes dédupliquées ; aucun appel Vercel depuis TrueNAS |
| 2 — Confidentialité et résilience | ✅ Implémenté dans #17 | Snapshot 0600, contrôle de fraîcheur, refus du faux OK ; dépassement précédent non résolu sans preuve |
| 3 — Transport Workstation → TrueNAS | 🟡 Préparé | CLI Vercel Workstation ; transfert SSH du seul JSON expurgé, aucun token dans le Gateway |
| 4 — Gates sur SHA exact | ✅ Passées le 11/11 après rebase | `just test`, `just vercel-finops-test` (28 tests), `bash -n`, `git diff --check` et `systemd-analyze verify` verts ; transfert relu : JSON en liste blanche validé avant tout contact SSH, écriture atomique en 0600 dans un dossier 0700 du conteneur (UID 1000). Shellcheck ne signale que du style (SC2250), comme le reste du dépôt |
| 5 — Fusion de la PR #17 | ✅ Fusionnée le 11/11 (`390c6c0`) | Fusionner après revue et tests, sans masquer les résultats non exécutés |
| 6 — Appliquer sur TrueNAS | ✅ Appliqué le 11/11 | Collecteurs `homelab-health`, `morning-briefing` et `vercel-finops` installés en 0400 (UID 1000), un seul job par nom (`heartbeat-main`, `morning-briefing`, `daily-tech-news-digest`). Commande : `just truenas-apply-heartbeat` ; contrôler les trois modules, la politique chargée et la non-duplication des jobs |
| 7 — Premier relevé CPU réel | ⬜ Non mesuré | `just vercel-finops-refresh` sur Workstation authentifiée ; 30 jours et unité CPU vérifiés, sinon NOT_MEASURED. Essai CLI du 11/11 : en Hobby, `vercel usage` n'a aucune donnée de facturation et `vercel metrics` exige Observability Plus (`billing-data-unavailable-on-plan`) ; seul un export manuel du tableau de bord Usage est analysable (`just vercel-finops-file`) |
| 8 — Prélèvement quotidien | 🟡 Timer prêt, inactif | Installer/activer le timer systemd utilisateur **après** un relevé réussi ; 08:20 Europe/Paris |
| 9 — Recette end-to-end | 🟡 Partielle (11/11) | Contrôler 0600, transitions 50/75/90 %, perte de preuve et absence de notifications répétées. Hors ligne : tests verts ; `render` ne notifie que les clés nouvelles ou résolues, donc un `NOT_MEASURED` permanent (cas Hobby) sort une seule fois, puis seulement dans le briefing du matin. Sur le Gateway, collecteur lancé avec une copie de son état : `NOT_MEASURED` sort une fois en « Nouveau », sortie `exit=0`. Les transitions 50/75/90 % attendent un relevé réel |

**Condition DONE :** commit fusionné et testé, code réellement installé sur le Gateway TrueNAS, fichier de métrique valide et récent, alerte validée et timer actif **si souhaité**. Si Hobby ne fournit que des coûts monétaires (API Billing/Observability précédemment 404), conserver le statut **NOT_MEASURED**, jamais un faux OK.

### Commandes d’application sur la workstation (après revue/merge)

```bash
cd ~/w/nabla-openclaw
git pull --ff-only
just test
bash -n scripts/heartbeat/apply-truenas.sh \
  scripts/heartbeat/collect-publish-vercel-finops.sh \
  scripts/heartbeat/publish-vercel-finops.sh

# Attention : synchronise également briefing du matin et config heartbeat.
just truenas-apply-heartbeat
# Authentification CLI Vercel et SSH TrueNAS requises.
just vercel-finops-refresh

# Optionnel après une première collecte vérifiée.
mkdir -p ~/.config/systemd/user
install -m 0644 deploy/workstation/systemd/nabla-openclaw-vercel-finops.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now nabla-openclaw-vercel-finops.timer
systemctl --user list-timers 'nabla-openclaw-vercel-finops*'
```

### P1 — Après mise en service

- [ ] Vérifier aussi **Fluid Provisioned Memory**, Function Invocations et la ventilation entre les quatre projets Vercel ; le module actuel vérifie uniquement Fluid Active CPU. **Bloqué (16/11)** : attend un export réel du tableau de bord Usage, seul moyen de connaître son format (runbook du 16/11, B4).
- [x] Reprendre les diagnostics cron/LiteLLM et la migration OpenClaw décrits plus bas, après contrôle de la réalité du Gateway ; les tableaux datés sont conservés comme historique. **Clos (21/11)** : bascule faite le 3/11, digest fiabilisé le 4/11, `/metrics` LiteLLM corrigé le 11/11 ; l'étape 10 vit dans nabla-compose ([runbook opérateur](operator-pending.md), entrée 5).
- [x] Maintenir les demandes et preuves privées Bababou **hors** des snapshots et du runtime FinOps. **Garanti par construction (16/11)** : `publish-vercel-finops.sh` reconstruit le JSON champ par champ, `--output` n'écrit que le résumé compact (testé).
- [x] **Retiré de la roadmap (décision du propriétaire, 17/12) : rotation de secret, hors périmètre des passes.** Historique : **Régénérer le jeton d'application Slack (`xapp-`)**, exposé en clair dans une conversation le 11/11 ; révoquer l'ancien et ranger le nouveau dans Vaultwarden. Réinstaller aussi l'app pour obtenir un jeton de bot `xoxb-` valide, puis activer `channels.slack` en Socket Mode ([runbook](operator-pending.md), entrée 7). Décision O1 (21/11) : ce canal est aussi celui des notifications du control plane FastAPI (F18), en sortie seule, sans approbation depuis Slack.

Documentation de déploiement : [FinOps Vercel](vercel-finops.md).

---

> **Autorité :** `nabla-openclaw` détient le Gateway cible, ses politiques non secrètes, son heartbeat et les automations, ainsi que la configuration déclarative du Gateway **Workstation** actuel (`just workstation-*`). `nabla-compose` garde LiteLLM/TrueNAS, datasets, NFS, réseau, secrets runtime et l'intégration du futur submodule. `ansible-workstation` audite l'ancien Gateway Workstation sans le redéployer. La migration est **appliquée sans Discord depuis le 3 novembre** : le Gateway tourne sur TrueNAS.

## Historique — état constaté sur GitHub aux dates indiquées

- [PR #1](https://github.com/AlbanAndrieu/nabla-openclaw/pull/1) **fusionnée** : dépôts, politiques heartbeat/cron/digest inactives, contrats TrueNAS et tests offline disponibles. **Aucun Compose Gateway de production ni image/digest validés.**
- [PR Compose #295](https://github.com/AlbanAndrieu/nabla-compose/pull/295) **fusionnée** : scripts diagnostiques Workstation/TrueNAS et 14 artefacts non secrets relocalisés temporairement dans `ops/openclaw-workstation/`. L'ancien `apps/openclaw/` contient encore **4 fichiers sandbox**, pas 18 (historique avant relocation).
- Avant le 3/11 : Gateway Workstation conservé ; les vérifications d'un runtime Gateway TrueNAS, du heartbeat natif, des agents et des quotas ne sont **pas attestées**. GPT-4.1/mini sont servis par TrueNAS depuis le 31/10 (relais vers la Workstation, voir P0.4).

## Historique de migration — gates avant transfert de runtime

| Ordre | Action | Gate de fermeture | Statut |
| --- | --- | --- | --- |
| 1 | Importer depuis Compose **par lots** les politiques, diagnostics génériques, scripts de cron/heartbeat et tests pertinents ; séparer strictement les sondes serveur | Parité des exit codes/UNKNOWN, redaction, CLI/versions, `just test` ; anciens wrappers conservés | **Partiel** : 18 fichiers historiques `apps/openclaw` et outillage GitOps Workstation importés, Gateway Workstation aligné sur ce dépôt (`just workstation-check` = 0 le 30/10 et le 01/11) ; outillage factorisé le 01/11 : `private_files.py` (fichiers privés), `openclaw_runtime.py` (pin, hôte, CLI) et l'orchestrateur `openclaw-workstation-gitops.py` derrière `just workstation-*`. Reste dans Compose : 41 scripts OpenClaw sous `scripts/workstation/` (18 retirés le 11/11, nabla-compose #348 et #349), les scripts de clés LiteLLM sous `scripts/truenas/` et 11 artefacts `ops/openclaw-workstation/`. **Import abandonné le 11/11** : ces diagnostics visent le Gateway Workstation, désactivé depuis le 3/11 ; ils sont retirés de Compose (étape 10) au lieu d'être importés |
| 2 | Attribuer les 429 (budget, RPM/TPM, upstream) et vérifier les deux LiteLLM ; corriger la provenance des clés scoped | États et coûts par agent vérifiés, aucune master key client ni génération répétée | **Partiel (31/10)** : LiteLLM Workstation sain sur 24 h (10 `chat/completions` en 200, aucun 429/budget/timeout) ; 2 `GET /v1/models` sans clé (02:00, 08:00, hôte Docker) d'origine inconnue ; export `langfuse_otel` vers TrueNAS **rétabli le 31/10** (base Langfuse vide réinitialisée par init headless, auth 200 ; nabla-compose #302/#303) ; LiteLLM TrueNAS lisible via `ssh truenas` + `sudo docker logs` (24 h : aucune complétion, 1440 × `GET /metrics` en 401 par minute). **Cause trouvée le 11/11** : LiteLLM 1.108 n'accepte sur `/metrics` qu'un admin du proxy ou une clé autorisée sur cette route ; nabla-compose #348 donne à Prometheus une clé limitée à `/metrics` (application : [runbook](operator-pending.md), entrée 4) |
| 3 | Aligner la politique de heartbeat restauré avec l'interface native OpenClaw effective | `plan → backup privé → apply manuel → verify → rollback`, pas de duplication ni activation automatique des 14 tâches | **Appliqué sur TrueNAS le 4 novembre** : seule la santé homelab est réactivée, par collecteur déterministe (voir ci-dessous) |
| 4 | Attester le proxy LiteLLM **local TrueNAS** : modèle, alias, quotas, DB PostgreSQL, deux clés main/cron séparées | Tests transport, /v1/models authentifié et budgets ; pas d'inférence avant autorisation | **Modèles attestés (31/10)** : `gpt-4.1` et `gpt-4.1-mini` servis par TrueNAS, relayés vers le LiteLLM Workstation avec la clé amont scopée ([nabla-compose #306](https://github.com/AlbanAndrieu/nabla-compose/pull/306) déployée) ; `models_allowlist=verified` ; portées des clés alignées par `--mode update-scope` (main : `workstation-qwen`, `qwen`, `gpt-4.1`, `gpt-4.1-mini` ; cron : `workstation-qwen`, `gpt-4.1-mini`), budget 2. Complétion réelle `gpt-4.1-mini` avec la clé cron via TrueNAS → Workstation : 200 (13 tokens), spend cron 6e-06 enregistré, générations visibles dans Langfuse TrueNAS (une par proxy). Le relais rend TrueNAS dépendant de la Workstation. Le faux `unhealthy` du healthcheck LiteLLM après chaque redéploiement (`start_period` 40 s pour un démarrage d'environ 100 s) est corrigé à 150 s par nabla-compose #348. Session `agent:cron:main` recréée le 31/10 (un tour minimal, `cron_main_reference=present`) |
| 5 | Définir le contrat Gateway TrueNAS : image/digest, user non-root, dataset ZFS, ACL, egress, secrets hors Git | Review de `deploy/truenas/target-contract.json`, restauration isolée, absence d'accès public | **Défini (01/11), déployé le 3/11** (contrat `active`, voir l'état au 1er novembre plus bas) : image officielle `ghcr.io/openclaw/openclaw:2026.10.7` épinglée par digest (provenance SLSA GHCR), UID/GID 1000 (`node`), `cap_drop: ALL`, `no-new-privileges` ; dataset `cpool/openclaw` (état dans `state/`) ; **état neuf**, sans restauration Workstation (canaux réappairés à la bascule) ; port publié sur `127.0.0.1` uniquement (Control UI par `ssh -L`) ; LiteLLM par le réseau `ix-litellm_default` ; secrets du Gateway parallèle dans `/mnt/cpool/secrets/runtime/openclaw/gateway.env` (3 variables, sans token de canal ; le fichier complet existant à côté, avec les tokens Discord, Telegram et Slack, sert à la bascule) ; l'ancien état `.openclaw` du dataset (app TrueNAS de septembre, UID 568) est conservé intact ; `OPENCLAW_SKIP_CRON=1` et `heartbeat.every=0m` jusqu'à la bascule. Egress non restreint (documenté). Fichiers : `deploy/truenas/compose.yml`, `deploy/truenas/openclaw.json` (validé par `openclaw config validate`) |

## P0 — fiabilité des retours Telegram et des PR (05/12)

> Tâches ouvertes : [complete-factory-pass-triage](../openspec/changes/complete-factory-pass-triage/tasks.md). Les lignes de statut et les reçus historiques restent ici.

- [ ] **SF-01 — CODED** : [correctif sur #57](https://github.com/AlbanAndrieu/nabla-openclaw/pull/57)
  pour expliciter le choix du lot, distinguer échec et recette non exécutée,
  faire les suites autorisées dans la PR, et transmettre un retour en attente
  avec un identifiant durable. Commentaires et documentation en français.
  Réception devbox, lecture effective des commentaires GitHub et réception
  Telegram **NOT_RUN** ; voir [recette Software Factory](software-factory.md).
- [x] **SF-02 — ✅ Fait** (11/12 : étude et contrat clos ; le pilote est suivi par SF-05, OpenHands sur Talos). Historique : **CODED (étude / contrat), pilote NOT_RUN** : roadmap
  validée par le propriétaire le 05/12, framework gratuit, open source,
  auto-hébergé. [Comparatif et architecture](factory-evaluation.md) : OpenHands
  communautaire MIT en premier pilote, Fabro MIT en contre-épreuve,
  Symphony Apache-2.0 / Temporal MIT seulement si nécessaire. Factory/Droid
  commercial exclu de la cible. **Ne pas réimplémenter un second moteur** ;
  conserver pass-triage/PT-01, preuve de parité et séparation worker /
  vérificateur / publication. Point critique Fabro : socket Docker seulement
  dans une VM de pilote isolée, aucun accès Docker hôte TrueNAS/Workstation.
- [ ] **SF-03 — CODED/TESTED (validateur offline), benchmark NOT_RUN** :
  [13 scénarios versionnés](../policies/factory/evaluation.v1.json), validation
  de reçus via `just factory-evaluation` / `just factory-evaluation-receipt`.
  **Banc simulé CODED/TESTED le 20/12** (`just factory-bench-simulated`) : 10/13
  scénarios PASS contre le contrôleur SF-04 (publieur E11 et compte rendu E12 le 24/12), 3 NOT_RUN ; runtime : [recette](recettes/sf-03.md).
  Commencer avec un modèle simulé puis Ollama local-only via LiteLLM,
  budget API nul et refus de fallback cloud ; comparer trois modèles cloud
  seulement sur autorisation et budget. Langfuse/Promptfoo pour traces,
  coûts et régressions. Aucun PASS runtime sans preuve indépendante ; choix
  final après matrice et mesures CPU/RAM/disque. Responsable : mainteneur
  nabla-openclaw, pilote opérateur homelab.
- [ ] **SF-04 — CODED/TESTED (préparation), runtime NOT_RUN** : le 05/12, le
  propriétaire autorise le remplacement intégral de la devbox, sans shadow
  mode. [Adaptateurs natifs offline et bascule](factory-adapters.md) : même
  identité de tâche, requêtes OpenHands/Fabro, réconciliation sans réémission,
  politique et garde anti-reprovisionnement, inventaire des 8 jobs historiques.
  Le contrat actuel ne lance aucun appel API ; implémenter admission/transport,
  bundles natifs, runner et vérificateur indépendant avant réception. Arrêt
  de tous les anciens cron/écrivains, backup et révocation avant activation,
  rollback sans coexistence. Responsable : mainteneurs OpenClaw/Compose.
  **Décision du propriétaire (23/12) :** pas de bascule tant que les passes
  OpenHands ne sont pas qualifiées au moins aussi performantes que la devbox ;
  en attendant, les deux tournent en parallèle (réservations `claim:` pour ne
  pas écrire sur la même PR). Reprise de SF-04 vers le 26/12.
- [ ] **SF-05 — pilote DEPLOYED 07/12 ; tâche de bout en bout ACCEPTED le 20/12 ([nabla-site-alban#415](https://github.com/AlbanAndrieu/nabla-site-alban/pull/415), PR Draft ouverte par OpenHands sur gpt-4.1) ; migration des jobs NOT_RUN** : [OpenHands sur Talos](https://github.com/AlbanAndrieu/nabla-compose/tree/feat/openhands-talos-20261206/kubernetes/openhands)
  installé (canvas `taloswk01`, worker `taloswk02`, deny-all, sans LLM ni GitHub) ;
  aucun job déplacé, Gateway seule factory active. Cible : OpenHands Community
  (chart Helm) sur Talos, une instance privée mono-utilisateur, workers CPU
  isolés et extension Workstation ; futur nœud Talos GPU pour Ollama.
  H11 dans nabla-compose : chart, PVC bloc RWO, accès privé, catalogue V2 et
  retrait de l’App devbox/egress ; W16/W12 dans ansible-workstation : capacité,
  VM/pods et passage GPU contrôlé. Pas d'Ingress public, pas de RBAC admin,
  pas de HOME/Job ni socket hôte. Un seul ordonnanceur natif, parité PT-01 et
  13 scénarios effectivement réussis avant activation ; fédération distante,
  séparation worker/publication et les trois jobs spécialisés à recetter.
  Fabro reste une contre-épreuve, sans second ordonnanceur. Aucun élargissement
  des 5 dépôts autorisés ; Workstation, dotfiles et OpenClaw restent opérateur
  jusqu'à décision explicite sur leurs droits. Si Workstation indisponible,
  attendre sans cloud. Le propriétaire autorise le big bang, pas de double
  cron/writer ni de retrait sans procédure de retour arrière.

- [ ] **NET-01 — diagnostic réseau hors ligne, DEPLOYED 07/12 (Workstation), ACCEPTED partiel** :
  [devbox `netdiag`](netdiag-offline.md), image locale et modèle Ollama du GPU, sans DNS ni
  TrueNAS. Réseau sain et panne Pi-hole rejouée diagnostiqués correctement ; panne réelle
  (câble, R7000, Freebox) NOT_RUN. Reste : un essai câble débranché, choix d'un modèle plus
  grand si la RTX 2060 le permet.

## P1 — moteur pass-triage et extensions par dépôt

> Tâches ouvertes : [complete-factory-pass-triage](../openspec/changes/complete-factory-pass-triage/tasks.md). Les lignes de statut et les reçus historiques restent ici.

- [ ] **PT-01 — interface commune** (décision 05/12) : le moteur
  [principal](../scripts/coder/devbox-pass-triage.py) reste l'unique propriétaire
  du triage, du cache et du rapport. [Contrat d'extensions](pass-triage-plugins.md) :
  protocole 3, registre explicite, empreinte SHA-256, JSON strict, hooks bornés
  et pilote H05/H17 FastAPI **CODED** ; tests hermétiques et recette au SHA de
  la PR. FastAPI : CI obligatoire, routage L1, L2/L3, Draft prioritaire et
  invalidation du reçu si arbre modifié **CODED** ; contrôles hermétiques à
  vérifier au SHA de la PR. Parité exhaustive des reçus et recette réelle
  L1/L2/L3, Compose/Bababou, autres profils, installation Workstation et
  comparaison trois modèles : **NOT_RUN**.
  **19/12 (BB-10) :** pilote `bababou-roadmap-v1` **CODED** (extension, Quality master sur
  deux SHA distincts, tests de politique, confidentialité, icône ❌) ; parité hermétique et
  parité contre l'ancien `pass_triage.py` au SHA `165afc43` **TESTED** (voir
  [le contrat](pass-triage-plugins.md)). Copie de l'adaptateur dans nabla-site-bababou,
  vraies portes `just p0`/Quality, wrapper ou retrait de l'ancien script : **NOT_RUN**.
  **23/12 (Compose, OpenHands par défaut) :** `pass-triage delegate` et `pass-gate.sh` sans
  Claude **CODED**, parité hermétique avec le triage natif de Compose **TESTED** ; passe réelle,
  bascule de la crontab et retrait des scripts natifs : **NOT_RUN** ([recette](recettes/pt-01.md)).
  **11/12 :** mode local en service sur six dépôts (nabla-openclaw, nabla-yubikey,
  ansible-workstation, dotfiles en clone isolé, nabla-compose, fastapi-sample) avec
  porte et L3 au SHA ; le moteur lit désormais les cases à cocher (#76), parque
  les items sans code (#74) et ignore les journaux datés. Restent la parité
  exhaustive des reçus et la comparaison trois modèles.
  **Relevé du 05/12 au soir :** #56 à #58 étaient fusionnées mais non déployées,
  car `legacy_provisioning=false` (SF-04) fait refuser `apply-truenas.sh` et
  `apply-cron-truenas.sh`. Sur autorisation du propriétaire (05/12, 23:50), un
  déploiement de maintenance les installe à 23:54 depuis `ec406f4`, avec le
  drapeau levé dans un clone jetable seulement (la garde reste dans Git) :
  empreintes et 8 messages identiques au dépôt, **DEPLOYED**, recette aux
  passes de 08:00 ([état de boucle](runbooks/2026-12-05-roadmap-loop-state.md)).
  Avant ce déploiement, le périmètre #55 sur Claude est **ACCEPTED** : créneaux de 17:00 et 20:00 à 0,84 et 0,86 USD (5 passes
  chacun, 90 et 91 % du prompt en cache), soit environ 0,15 USD par passe et
  31 USD sur 7 jours, sous le plafond de 50 USD. La passe fastapi-sample de
  23:12 a perdu LiteLLM pendant son redémarrage de 23:14 (`ECONNREFUSED`).
  Garder tous les contrôles historiques jusqu'à parité. Aucune activation,
  priorité métier modifiée ou extension des permissions Devbox.

## P1 — intégration et bascule progressive

| Ordre | Action | Gate de fermeture |
| --- | --- | --- |
| 6 | ✅ **Fait** (01/11, nabla-compose #314 ; vérifié le 11/12 : `apps/openclaw` est un sous-module) — Retirer de l'index Compose les 4 fichiers sandbox, déjà importés à la racine de ce dépôt (chemins `apps/openclaw/*` conservés : plus de déplacement vers `apps/openclaw-sandbox/`) | Parité octet vérifiée (hors source de `catalog-info.yaml`) ; checkout TrueNAS avec `git submodule update --init apps/openclaw` ; aucun redéploiement implicite ; `git ls-files -- apps/openclaw` vide avant gitlink |
| 7 | ✅ **Fait** (pin suivi par nabla-compose, `83ef215` au 11/12) — Ajouter le submodule piné `nabla-openclaw` **directement** à `nabla-compose/apps/openclaw` | SHA déterministe testé ; `git submodule status` vérifié ; aucune dépendance runtime à `~/.openclaw` |
| 8 | ✅ **Fait** (03/11 : App TrueNAS `openclaw-gateway`, `/readyz` 200) — Déployer un Gateway TrueNAS parallèle **sans automations/heartbeat/connecteurs actifs** | Readiness privé, persistance/permissions, audit réseau, aucune double exécution |
| 9 | ✅ **Fait** (03/11 sans Discord ; `openclaw-gateway.service` Workstation `disabled` au 11/12) — Basculer manuellement **cron**, puis **main** et le heartbeat léger, un à un | Une instance exécute chaque cron ; coût/observabilité, smoke autorisé, rollback Workstation testé |
| 10 | ✅ **Fait** (23/12, fusionnée, [nabla-compose#744](https://github.com/AlbanAndrieu/nabla-compose/pull/744) : dernier consommateur, la sonde `openclaw` de `agent-diagnostics.py`, retiré ; aucune autre référence à `openclaw-gateway.service`, `~/.openclaw` ou 18789 dans `scripts/`, `justfile`, `apps/`) — Déprécier les anciens chemins et scripts Workstation dans Compose | Parité totale, documentation à jour, retrait après vérification des consommateurs |

**État au 1er novembre (soir)** :

- **6-7 faits** : `apps/openclaw` est le sous-module `nabla-openclaw` ([nabla-compose #314](https://github.com/AlbanAndrieu/nabla-compose/pull/314), pin `836ae53`). Le checkout TrueNAS l'initialise ; son ancien `.env` non suivi a été déplacé en `0600` dans `/mnt/cpool/openclaw/legacy-sandbox-20260704.env`. Le catalogue Compose ignore les descripteurs des sous-modules.
- **8 attesté puis arrêté** : l'App TrueNAS `openclaw-gateway` (état neuf) a atteint `/readyz` 200 en loopback, sans canal et avec le cron désactivé ; les clés main et cron ont lu `/v1/models` dans leur portée. Le démarrage est lent : environ 5 minutes, dont 97 s de boucle d'événements bloquée pendant les plugins. L'App est **STOPPED** depuis le rollback.
- **9 tenté puis annulé** : la Workstation a été arrêtée, puis l'App relancée avec le fichier de secrets complet des canaux. Le `doctor` du point d'entrée a activé les plugins brave, discord, searxng et tavily, puis il est resté bloqué en état `D` (`cv_timedwait_common`, attente ZFS) plus de 35 minutes, et de nouveau après un redémarrage. Le pool était sain et peu chargé. **Rollback appliqué** après environ 1 h d'interruption : Workstation réactivée (Discord, Telegram, WhatsApp et cron revenus), App TrueNAS arrêtée, contrat remis en `not_deployed`.
- **Reproduction du 3 novembre, hors bascule** : `openclaw doctor --fix --non-interactive` dans l'image épinglée, avec le marqueur d'activation absent, sur deux copies de `state/` dans `cpool/openclaw` et avec `.env.secrets`, mais de faux tokens Discord et Telegram. Sans réseau : code 0 en 8 min 30. Avec réseau et installation npm des 4 plugins (environ 1 min 40) : code 0 en 5 min 50. **Blocage non reproduit.** L'état `D` (`cv_timedwait_common`) signale des E/S lentes, pas un interblocage : sur 19 échantillons, 14 sont des `zfs_read` de la couche d'image (overlay sur `cpool/ix-apps/docker`, raidz2 de disques durs sans SLOG) et 3 des `fsync`. L'ARC est réduit à 2,4-3,8 Go (`arc_no_grow=1`) : 55 Go sur 61 sont pris par les VM et les Apps.
- **Écart avec le 1er novembre** : la capture `state/tmp/plugin-captures/8e853dfd…` contient 27 500 fichiers, dont 4 builds de plugins et 26 admissions natives du module `davey` de Discord (deux vagues, à 22:17 et 22:40), ainsi qu'un `owner.sqlite` vide avec son journal. Ce chemin ne se déclenche pas avec un faux token Discord. Le `tmpfs` sur `/tmp` efface aussi le marqueur d'activation : chaque redémarrage refait la capture complète. Les copies de test et cette capture ont été supprimées le 3 novembre.
- **9 fait le 3 novembre, sans Discord** : `openclaw-gateway.service` est arrêté et désactivé sur la Workstation. L'App TrueNAS est redéployée sur `c600e9d`, avec le sous-module TrueNAS détaché hors pin Compose. Dans la config d'état (sauvegarde `openclaw.json.pre-cutover-20261103`), les blocs Telegram et WhatsApp et `commands.ownerAllowFrom` sont repris de la Workstation, l'owner Telegram en `allowFrom`, et Discord est désactivé. La session WhatsApp est copiée dans `state/credentials/whatsapp`. Le premier démarrage a pris 23 min, dont 19 pour le `doctor` (installation du plugin WhatsApp) : `/readyz` 200, Telegram (polling) et WhatsApp connectés, heartbeat `main` toutes les 30 min, cron *dreaming* créé par `memory-core`, cron `daily-tech-news-digest` recréé depuis `policies/cron/` avec une livraison Telegram au lieu de Discord.
- **Chemin modèle rétabli le 4 novembre** : le `postgres` de `nabla-compose`, recréé le 3 novembre au soir, ne publie plus que `127.0.0.1:5432`, si bien que le LiteLLM Workstation, vers lequel relaie le LiteLLM TrueNAS, ne joignait plus sa base sur `172.17.0.57:5432` (503, puis arrêt en `P1001`). Son `DATABASE_URL` (`~/.litellm/.env`, sauvegarde `.bak-20261104`) vise désormais `postgres:5432` par le réseau `intranet`. Complétion `gpt-4.1-mini` depuis le Gateway : 200 en 2,5 s ; tour d'agent `main` : réponse `OK`.
- **Clôture le 4 novembre** : [nabla-compose #323](https://github.com/AlbanAndrieu/nabla-compose/pull/323) pine `afca101` (fusion de #9), et le checkout TrueNAS y est aligné sans redéploiement, puisque `deploy/` n'a pas changé depuis `c600e9d`. Run manuel du digest : **livré sur Telegram**, mais en erreur au bout de 35 s, car `gpt-4.1-mini` appelle le skill comme un outil. Python 3 et le skill sont pourtant présents dans le conteneur. Cette instabilité précède la migration : sur la Workstation, le digest était en erreur les 1er, 2 et 3 novembre (script introuvable, timeouts), et son dernier succès date du 31 octobre.
- **Digest fiabilisé le 4 novembre** : la cause est le message du cron, pas l'environnement. « Exécute le skill installé » laissait `gpt-4.1-mini` reconstruire le pipeline à partir de `SKILL.md` (536 lignes) et du template. Sur 10 runs Workstation (24/10-03/11), 2 succès seulement : le modèle appelle d'abord `tool_call` avec l'id du skill (Tool Search, actif par défaut), puis invente des chemins relatifs, des scripts (`format-discord.py`, `render-template.py`) ou des options (`summarize-merged.py --output`, `--top 3-5`). Sur TrueNAS, il abandonne dès l'erreur de `tool_call`. Twitter aggrave les timeouts : l'API X répond `402 Payment Required` pour les 48 comptes, soit 87 s pour 0 article. Le message de `policies/cron/` donne désormais la commande exacte, en un seul `exec` (`yieldMs` 240 s, collecte sans Twitter, puis `summarize-merged.py --top 5`), le format Telegram et la règle de livraison : la réponse finale est le digest, que le planificateur livre. Le job TrueNAS `27d71377…` est réglé à l'identique (`toolsAllow` `exec,process`, `lightContext`, `timeoutSeconds` 300 ; sauvegarde privée dans `state/backups/cron/`). Pipeline seul : 262 articles fusionnés, la source la plus lente hors Twitter (Web) prenant 29 s. Run manuel : **`ok` en 51 s, digest réel en français livré sur Telegram.**
- **Digest corrigé le 4 novembre au soir** : le run planifié de 9 h est `ok` en 86 s et livré, mais ses sections portaient l'id du topic avec un emoji deviné (`🪙 crypto`) et une liste « top 5 » les précédait en doublon. Le message fixe désormais les titres de section (emoji et libellé de `tech-news-digest-topics.json`) et interdit toute liste hors section. La même commande écrit les titres retenus dans `archive/tech-news-digest/daily-<date>.md`, au format `- [Titre]` que `merge-sources.py` relit sur 14 jours pour retirer 5 points aux articles déjà publiés. Sur un test, 19 titres sur 20 sont reconnus : `summarize-merged.py` tronque les titres à 100 caractères. Un second run le même jour pénalise aussi les articles du premier. Job TrueNAS mis à jour (sha `7d5c5ea0…`, sauvegarde privée) ; run manuel : **`ok` en 54 s, livré, sections conformes, archive écrite.**
- **Briefing du matin le 5 novembre** : aucun briefing ne tournait, ni sur TrueNAS ni sur la Workstation ; seul le modèle `MORNING_BRIEFING.md` existait, Gmail y étant en « réauth requise ». Le job `morning-briefing` (8 h, clé cron, `gpt-4.1-mini`) exécute `scripts/heartbeat/morning-briefing.mjs` : synthèse des emails Gmail de 24 h via `gog --readonly` (binaire et trousseau fichier dans le dataset), messages Slack si le canal est actif, anomalies en cours regroupées par hôte (les sondes Gatus en échec tiennent sur une ligne), état des canaux. Le heartbeat ne fait plus de récapitulatif quotidien. Le plugin `@openclaw/slack` est installé et configuré en mode socket, mais **désactivé** : le jeton du bot repris de la Workstation est révoqué (`invalid_auth`).
- **Digest sur FreshRSS le 6 novembre** : les flux RSS du digest viennent désormais des catégories `LLM`, `AI Agent`, `Crypto` et `Frontier Tech` du FreshRSS TrueNAS (utilisateur `nabla`, port 30108), où les 76 flux du skill ont été importés (27, 4, 10 et 35). Avant chaque run, `scripts/cron/freshrss-sources.py` (installé par `scripts/cron/apply-truenas.sh`) lit l'OPML de ces catégories et réécrit l'overlay `tech-news-digest-sources.json` : une source par flux FreshRSS, les flux intégrés au skill désactivés, GitHub, Reddit et Web inchangés. Si FreshRSS ne répond pas, l'overlay précédent reste en place. Le skill lit chaque flux lui-même, car il plafonne à 20 articles par flux : les 4 flux de catégorie n'auraient donné qu'environ 80 candidats. Le jeton de lecture RSS de `nabla`, créé pour l'occasion, est dans `state/credentials/freshrss-rss-token` (`0600`), jamais dans le message ni dans Git. Job TrueNAS mis à jour (sha `1cac6df1…`, sauvegarde privée) ; run manuel : **`ok` en 210 s, livré, 272 articles RSS**, dont 73 s de pipeline.
- **Digest ancré le 23 novembre** : les 20 et 23/11, le run de 9 h finit `ok` en 12,7 s et 9,3 s, sans archive du jour (elle manque aussi le 18/11, cause non vérifiée) : `gpt-4.1-mini` n'appelle pas `exec` et livre un digest inventé, avec des liens `arxiv.org/abs/xxxxxxx`. Le job passe à `litellm-main/gpt-4.1`, la clé cron ne servant que `gpt-4.1-mini`. Le message exige une vraie sortie d'`exec`, recopie chaque lien depuis sa ligne `Link:` et prend le total de `Total articles:`. Le contrôle `digest` de `homelab-health` signale l'absence de `daily-<date>.md` après 9 h 10. Job TrueNAS mis à jour (sha `9183c02a…`, sauvegarde privée), collecteur installé et contrôle exécuté dans le conteneur (il signale bien le 23/11) ; run du 24/11 **ACCEPTED** (`ok` en 66 s, archive de 20 titres). Le 25/11, le digest échoue sur le budget à vie de `openclaw-main`, passé à 2 USD / 7 jours le soir même ([runbook](runbooks/2026-11-25-telegram-failures.md)).
- **Reste hors bascule** : régénérer les jetons Slack puis activer `channels.slack` ; réactiver Discord après un `doctor` attesté avec le vrai token ; étape 10 (retirer les anciens scripts Workstation de Compose).
- **Agent `coder` déployé sur TrueNAS le 10 novembre** : agent dédié à `fastapi-sample`, sandbox `ssh` vers la devbox `openclaw-devbox` (réseau interne, egress squid GitHub/PyPI en IPv4 et IPv6), clé LiteLLM `openclaw-coder` sur `gpt-4.1` (11 USD / 7 jours ≈ 10 €/semaine, SecretRef `file`, sans redémarrage), groupe Telegram forum `fastapi-sample` routé par sujet ; `just test-local-first` passe dans la devbox (`UV_PYTHON` système, `TMPDIR` exécutable dans le home). Le test de fumée depuis Telegram passe : le contrat `deploy/truenas/devbox/contract.json` est en `active` ([runbook](coder-agent.md)). Discord viendra avec sa réactivation.
- **Actions en attente du propriétaire** (ruleset `fastapi-sample`, retrait DNS de `postgres`, `401` sur `/metrics` LiteLLM, étape 10, guillemets des secrets) : [runbook opérateur](operator-pending.md).

## Commandes sans mutation

```bash
# Sur le dépôt nabla-openclaw
just test
just plan

# Sur la Workstation dans nabla-openclaw (ancien Gateway, désactivé depuis le 3/11)
just workstation-plan

# Sur la Workstation dans nabla-compose actualisé
just openclaw-migration-evidence-tests
just openclaw-migration-evidence-check
just openclaw-litellm-dual-logs-check
just openclaw-truenas-model-keys-check
just openclaw-truenas-tunnel-check

# Sur TrueNAS avec le dépôt Compose synchronisé
just openclaw-truenas-virtual-keys-status
just openclaw-truenas-virtual-keys-quota
just litellm-workstation-upstream-auth-check
```

**Stop :** ne pas lancer l'ancien sandbox comme Gateway de production, appliquer de template Node25 Ansible, migrer SQLite ou des sessions sans snapshot/restauration privés, créer/régénérer des clés pour satisfaire un `401`, lever les budgets pour masquer un `429`, ni démarrer deux heartbeat/cron à la fois.

**DONE OpenClaw** : nouveau Gateway TrueNAS attesté avec LiteLLM TrueNAS, modèles et clé scoped par agent ; heartbeat natif maîtrisé ; stores/sessions/automations restaurés de façon sécurisée ; rollback Workstation éprouvé ; submodule piné ; absence de doubles owners dans Compose. Tests unitaires seuls = **code prêt**, jamais **migration terminée**.

Voir [runbook de migration](migration.md) et [contrat cible](../deploy/truenas/target-contract.json).

## CRYPTO-01 / H13 — crypto-agilité
- Tunnel Workstation explicite : maintenir host-key strict et refuser CBC/RC4/3DES, DSA, RSA-SHA1 et KEX SHA1 ; garder FIDO/Ed25519 et négociation hybride selon serveur. Recette réelle du tunnel Google et rollback NOT_RUN.
- Consommer uniquement compteurs et états expurgés des reçus [Compose H13](https://github.com/AlbanAndrieu/nabla-compose/pull/542) en notification ; alerter sur échec de gate/refus/stale, jamais envoyer clés, empreintes ou rapport brut. Factory Talos sans HOME/agent/clé/accès admin ; aucun nouveau cron ni scanner réseau autonome. Recette et intégration notifications NOT_RUN.

## H04 / HP-11 — évaluation synthétique des agents

- [ ] **HP-11 / AISEC — CODED (fixture #94, banc hermétique `scripts/aisec/injection_eval.py`), recette NOT_RUN** : [add-agent-injection-evaluation](../openspec/changes/add-agent-injection-evaluation/tasks.md). Backlog détaillé migré ; dépendance Compose H04 et runner de confiance, aucun vrai connecteur ni changement de Gateway. Distinct du benchmark factory SF-03. Les preuves runtime ne sont pas inférées du merge.

## CB-08/09 — CyberBench / SOAR simulé (27/12/2026)

P2 : revue et simulation des recommandations cyber ; P3 : contribution à l'étude XDR/Deception. SPECIFIED, runtime NOT_RUN. [OpenSpec — seul backlog des tâches](../openspec/changes/add-cyberbench-response-review/tasks.md). Dépendances CB-01/05/06/07 et audit H13 ; H04 pour le lab connecté. Aucun agent, notification, action réelle ni planificateur additionnel ; contrat de briefing d'intrusion Compose et HP-11 préservés.
