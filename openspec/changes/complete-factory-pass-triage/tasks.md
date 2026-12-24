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
