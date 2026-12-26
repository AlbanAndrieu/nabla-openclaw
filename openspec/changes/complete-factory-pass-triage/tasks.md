# Tâches — Réception Software Factory et moteur commun

## 1. Résidus à réceptionner

- [ ] 1.1 [SF-01] Recetter sélection d'un ITEM, identifiants durables des commentaires GitHub, réception Telegram et statut NOT_RUN distinct de FAIL. Vérifier un seul accusé sur correction au SHA prouvé.
- [ ] 1.2 [PT-01] Recevoir les extensions FastAPI, Compose, Site/Bababou et autres profils autorisés au même SHA, avec reçus et portes L1/L2/L3 réelles. Conserver six dépôts en mode local, tests hermétiques et parité #93 ; corriger seulement les écarts. Ne pas installer automatiquement ni déplacer le scheduler.
  Compose (décision du 23/12) : `pass-triage delegate` et `pass-gate.sh` vers OpenHands CODED, parité hermétique TESTED ; reste une passe réelle, la bascule de la crontab, puis le retrait de `agent-pass-gate.sh` et `agent-pass-triage.py` dans nabla-compose.
- [ ] 1.3 [SF-04] Terminer câblage admission/transport de #90 et bundle natif, runner et vérificateur indépendant ; contrôler identité de tâche, non-réémission, rollback testé et scopes GitHub App dédiés. Slack F18 en sortie seule, secrets non exportés. Aucun double cron, writer ou élargissement de dépôt.
- [ ] 1.4 [SF-05/SF-03] Recevoir les 13 scénarios (modèle simulé puis Ollama local-only via LiteLLM, modèles cloud uniquement selon autorisation/budget), CPU/RAM/disque, coûts, latence, sauvegarde PV et retour arrière avec Compose H11 et Workstation W16. Vérifier trois jobs spécialisés et un seul ordonnanceur avant bascule, sans HOME, socket hôte, accès admin ni GPU implicite.
- [x] 1.5 [CODE] [SF-04] Coût par exécutant dans `pr-scorecard.py` : lire aussi la clé LiteLLM `openhands`, chaque PR n'étant imputée qu'à la clé de son exécutant (la qualification compare aujourd'hui sans coût OpenHands) ; test hermétique de la requête et de l'imputation.
- [x] 1.6 [CODE] [SF-04/SF-03] Publieur indépendant hermétique : n'accepte qu'un reçu du vérificateur au SHA exact, refuse rejeu, base ou dépôt différents, ne sait créer qu'une Draft ; simuler SF-E11 dans `bench_simulated.py`. Aucun CLI ni job raccordé.
- [x] 1.7 [CODE] [SF-03] Rendu hermétique du rapport Telegram (SF-E12) : statuts NOT_RUN et FAIL distincts, SHA et lien, aucun secret ; l'envoi réel reste en recette.

## 1bis. PT-01/R2 — implémentation du triage et des routes

- [ ] 1.8 [CODE] Unifier les parseurs et la sélection `code_task/offline_tasks`, `choose_item/delegate` : indentation, IDs, ordre, dépendances, claims par tâche/change, Ready lecture seule, files maintenance/livraison et arrêt IDLE. Fixtures positives/négatives des six profils, régression FastAPI HP-07/DAST ; aucun fallback runtime. **R2 CODED/TESTED (25/12, pilote)** : parseur commun, labels/claims, Ready lecture seule, start/delegate explicites identiques, files et arrêt ; reste la parité complète des adaptateurs et la bascule des chemins historiques.
  - [x] 1.8.1 [CODE] Parseur commun, labels/claims, Ready lecture seule et parité start/delegate explicites (tests locaux).
  - [x] 1.8.2 [CODE] Enregistrer empreinte de l’extension Compose et oracle des routes/gates pour Compose et FastAPI ; tests hermétiques. Parité runtime et activation NOT_RUN.
- [ ] 1.9 [CODE] Implémenter le contrat versionné `pass-routing/v1` et le routage FORMAT CPU / DOC GPT-4.1 / CODE Astra, choix avant lancement, allowlists de diff, timeout/réserve, quota, erreurs/alias indéterminé, reclassification sans second modèle. Tester avec lanceur simulé, aucun appel réseau. **R2 CODED/TESTED** : routes explicites, allowlist documentaire, refus hors scope et reclassification revue, quota inconnu refusé, délai/réserve ; FORMAT borné aux documents explicites. Reste raccord des formatters natifs de code et qualification des preuves documentaires.
  - [x] 1.9.1 [CODE] Route typée, formatage documentaire CPU, scope DOC, quota/délai et refus sans second modèle (tests hermétiques).
- [ ] 1.10 [CODE] Raccorder le lanceur OpenHands worker existant à la route explicite (pas de mutation globale Canvas), gate indépendante et acquittement au SHA prouvé ; tester modèle indisponible, conversation vide, FORMAT idempotent, tentative de code DOC, fallback interdit et rapport sans secret. **R2 CODED/TESTED** : route worker explicite, bundle propre, clé de lecture distincte, gate CPU et Draft au SHA ; test Git hermétique. Reste preuve scope/alias réel, réception bundle worker et adaptateur privacy Bababou.
  - [x] 1.10.1 [CODE] Contrat worker explicite, bundle local sans publication agent, gate CPU et simulation Git/Draft.
- [ ] 1.11 [CODE] Versionner la convergence des trois chemins planifiés : cron Gateway, `pass-gate.sh`, automation Canvas. Mode check/dry-run, verrou/idempotence partagés, aucune activation supplémentaire, profil explicite ou refus. Tests de dérive, double lancement, retour arrière ; laisser les jobs installés inchangés. **PARTIAL** : garde inventaire fraîcheur/unicité, lock partagé exigé, refus de double automation, check de dérive Canvas ; reste collecte connectée indépendante et convergence des déclencheurs, aucun apply.
  - [x] 1.11.1 [CODE] Contrôle inventaire scheduler, verrou partagé et refus du mode Canvas concurrent (test local).
- [ ] 1.12 [CODE] Mettre à jour le skill canonique `nabla-roadmap-pass` et les consignes générées par la porte pour ne porter que le protocole et le jugement nécessaires ; aligner avec le routeur, remplacer les politiques copiées par références/adaptateurs et test de parité/prompt budget. Ne pas modifier les skills consommateurs hors de leur périmètre. **CODED** : section protocole R2, consigne bornée générée par la porte, legacy explicitement distinct. Reste preuve de réduction des tokens et suppression des duplications après parité.
  - [x] 1.12.1 [CODE] Skill canonique : protocole pilote et consigne bornée générée.
- [ ] 1.13 [CODE] Relier les résultats au journal/reçu existant (voir [traçage](../add-pass-tracing-subagents/tasks.md)), distinguer entretien/livraison, vérifier gate SHA et clôture de la tâche ; contrat inter-projets et tests de non-régression des gates, sans nouveau journal concurrent. **CODED/TESTED** : même passes.jsonl verrouillé, reçu R2 et export coût/route attestés, score séparé functional_delivery ; métriques absentes NOT_RUN. Reste mesurer les skills et réception réelle.
  - [x] 1.13.1 [CODE] Réutilisation du journal existant, reçu expurgé et score de livraison fonctionnelle (tests locaux).
- [ ] 1.14 [PT-01/R2] Recette de parité : comparer les six profils au même SHA, au moins trois passes de livraison par profil selon PT-01, route et coûts effectivement observés, aucun Claude/Astra sur DOC, aucun double writer ; déploiement, bascule et retrait des wrappers seulement après preuve indépendante. NOT_RUN sans accès ; aucun ordre d'exécution adressé au propriétaire.

## 2. Validation et clôture

- [ ] 2.1 Valider le changement avec `openspec validate complete-factory-pass-triage --strict` (CLI local épinglé), puis gates natives au SHA exact.
- [ ] 2.2 Enregistrer les preuves/écarts et propriétaires dans la roadmap ; archiver seulement après recette indépendante et revue.

## 3. Recette

Validations impossibles sans SSH TrueNAS (indisponible depuis le 23/12), à rejouer au retour de l'accès.

| Tâche | Commande | Critère | Reçu |
| --- | --- | --- | --- |
| 1.5 | `just pass-scorecard`, puis lire `lines.qualification` dans `~/w/nabla-ops/logs/openclaw-scorecard/trend.json` | un coût `USD/PR` avec au moins une PR mesurée pour `openhands` et pour `devbox` | NOT_RUN |
| 1.6 | publieur raccordé avec l'App GitHub dédiée (1.3) sur une Draft de test, puis `gh pr view <n> -R AlbanAndrieu/<dépôt> --json isDraft,headRefOid,state` et même reçu rejoué | tête = SHA du reçu, Draft toujours ouverte, rejeu `DEJA_TENTE`, aucune autre branche écrite | NOT_RUN |
| 1.7 | rendu raccordé à la Gateway sur la Draft de test de 1.6 ; comparer le message reçu à `gh pr view <n> -R AlbanAndrieu/<dépôt> --json headRefOid,url` | un seul message, SHA et lien identiques à la PR, NOT_RUN expliqués, aucun secret | NOT_RUN |

Décision du 24/12 (1.6) : le publieur avance une Draft existante et refuse une tâche sans PR, comme l'admission ;
ouvrir une nouvelle Draft viendra avec l'admission des branches `factory/`. Clé de scellement : secret du propriétaire,
injectée par l'appelant, nécessaire seulement au raccordement.

## 4. Recette format Telegram — régression du 26/12

- [x] [CODE] Contrat texte brut commun aux rapports roadmap, quotidien et OpenSpec :
  titre sans Markdown ni lien Markdown, aucune enveloppe JSON/HTML/text_markup,
  URL HTTPS brute, une seule livraison par le scheduler. Silence exclusivement
  sur le verdict explicite de pass-triage, jamais sur une erreur.
- [ ] [RECETTE] Examiner les reçus expurgés des exécutions du 26/12 à 10:00
  (nabla-compose-roadmap-pass) et du 25/12 à 22:50 (fastapi-sample-daily-improvement),
  Europe/Paris. Distinguer gate de formatage (commande/code retour) et erreur
  de sérialisation/livraison Telegram (statut d'exécution et statut de livraison).
  Le seul libellé Cause: format ne prouve ni l'un ni l'autre.
- [ ] [RECETTE] Après revue et réconciliation du scheduler unique, relire les
  prompts installés au SHA fusionné, sans créer de cron concurrent ni désactiver
  de garde-fou. Observer la prochaine occurrence de chaque job : un rapport
  texte de 1 à 8 lignes, lien Draft brut si confirmé, aucune notification
  Cause: format, succès uniquement avec gate prouvée. Simuler également un
  format-check rouge : rapport lisible indiquant l'échec, aucune publication.
  Contrôler NO_REPLY sur passe réellement silencieuse et aucune duplication.
  Reçu runtime : NOT_RUN (Gateway inaccessible depuis l'environnement offline).
- [x] [CODE] Prévenir un format-check rouge évitable : les deux jobs appliquent
  d'abord les formatteurs natifs sur le diff autorisé via mise, inspectent
  les réécritures, puis rejouent les portes sur le SHA commité. En cas d'échec
  persistant, publication interdite, commande/code retour et première cause
  remontés sans secret. Vérification statique des consignes ; outils et
  convergence réelle du devbox NOT_RUN.
