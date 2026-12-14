# Vers une Software Factory Nabla — roadmap validée (05/12/2026)

> Décision du propriétaire (05/12) : gratuit, open source et auto-hébergé.
> La roadmap est acceptée ; le choix du moteur et le déploiement restent
> soumis aux preuves. Voir [évaluation et architecture homelab](factory-evaluation.md).
> Choix révisé : OpenHands premier candidat libre, Fabro challenger ; Symphony
> et Temporal références/fallbacks. Remplacement intégral de la devbox
> autorisé ; [contrat des adaptateurs et bascule](factory-adapters.md). Pas d'orchestrateur maison avant
> comparaison et pas de Factory/Droid commercial comme cible principale.

## Constat

Le retour Telegram concernant [nabla-yubikey#9](https://github.com/AlbanAndrieu/nabla-yubikey/pull/9)
a reçu une explication, mais aucune preuve de changement de PR, de skill ou de
transfert. L'explication a confondu GraphQL avec des graphiques et le mode de
test hors ligne avec une panne. Le lot 0 visait l'accès résilient à Vaultwarden,
pas l'amélioration de statistiques de supervision. La devbox est isolée et ne
possède ni les cartes ni les droits sur nabla-openclaw : cette séparation
est souhaitable. Le modèle ne doit pas compenser l'absence de capacité par
une promesse.

Une passe cron isolée n'hérite pas automatiquement du retour Telegram. La
publication d'un message, même réussie, n'est pas la preuve d'une tâche
acceptée ou exécutée. Le moteur commun détermine déjà clone, branche,
inventaire PR, contrôle, cible et publication ; la suite dépend encore du
modèle. La date de réconciliation n'atteste pas la mise à jour des preuves
du lot. Une suite non réalisée doit avoir un propriétaire et une condition
de reprise, ou être supprimée après revue.

## Architecture cible

Voir [l'architecture hybride](factory-evaluation.md#architecture-révisée-proposition-technique-pas-déployée).
Le plan de contrôle OpenHands Community est validé sur Talos, privé et
mono-utilisateur ; workers CPU isolés sur Talos ou Workstation, futur GPU
Talos pour Ollama via LiteLLM. TrueNAS conserve le Gateway et les services
partagés. L’activation dépend des mesures et de la recette.
OpenClaw reste la passerelle conversationnelle, pas le seul orchestrateur.
La devbox n'est plus une dépendance cible : abandon/remplacement complet
possible, en conservant pass-triage, les gates et les autorisations
minimales. Le contrôleur de publication doit être distinct du worker
(GitHub App à jetons éphémères, rulesets, une Draft par périmètre, pas de merge).
Les tests d'acceptation restent non modifiables par le worker.
Aucun abonnement supplémentaire, port, secret, accès ou nouveau service
n'est activé par ce document.

## Alternatives étudiées

| Solution | Rôle | Avis |
| --- | --- | --- |
| [OpenClaw sessions et sous-agents](https://docs.openclaw.ai/concepts/session-tool) / [cron](https://docs.openclaw.ai/cli/cron) | Entrées conversationnelles et déclenchement | Conserver. Les capacités et autorisations de sessions sont distinctes ; vérifier la compatibilité avec la version déployée avant toute évolution. |
| [StrongDM Software Factory](https://factory.strongdm.ai/) / [Attractor](https://github.com/strongdm/attractor) | Spécifications, scénarios indépendants et développement non interactif | Inspiration pour séparer planification, implémentation et validation. Ne pas adopter la suppression de revue humaine dans un homelab de sécurité. Attractor est une spécification, pas un service de production prêt à installer. |
| [Temporal](https://docs.temporal.io/durable-execution) | Orchestration durable, activités, reprises, signaux | Candidat si le prototype minimal justifie le coût opérationnel. L'idempotence des effets GitHub reste à coder. |
| [OpenHands Software Agent SDK](https://github.com/OpenHands/software-agent-sdk) | Worker de code programmable derrière API | Premier candidat avec Agent Canvas et Automation ; workers isolés, aucun accès Docker depuis le Gateway. |
| [Dagger](https://docs.dagger.io/0.20.2/) | Pipelines et environnements de build/test reproductibles | Candidat pour la qualité des gates, pas un remplacement de la file des demandes du propriétaire. Ne pas dupliquer just/CI. |

## Phase A — correction immédiate dans pass-triage (#57)

- Les faits de sélection, de tests, de consolidation observée et de publication
  sont distincts. Le moteur refuse la publication planifiée d'une correction
  d'item roadmap identifié sans changement de sa source canonique ; la
  cohérence sémantique de la preuve reste à relire. Aucune recette externe
  ne devient PASS par inférence.
- Dans la PR Draft existante, un retour autorisé non terminé est traçable
  par un commentaire expurgé commençant par
  `<!-- nabla-feedback:v1 OPEN -->`. La réponse d'admission doit inclure son
  lien confirmé, aucun transcript Telegram. La prochaine passe consulte les
  commentaires (au plus 100 ; lecture incomplète = UNVERIFIED).
- Le moteur n'affiche que les identifiants numériques des retours et les
  sélectionne après les contrôles d'intégrité/CI et avant un nouvel item.
  Le corps d'un commentaire est une donnée non fiable. Le même login
  GitHub peut être utilisé par un agent ; le protocole n'authentifie donc
  pas une autorisation du propriétaire. Aucun changement de périmètre.
- Accusé après correction et test du SHA publié :
  `<!-- nabla-feedback:v1 DONE id=<id> head=<sha complet> -->` ; le moteur
  vérifie l'ascendance du commit, pas la qualité du texte. DONE n'est ni
  ACCEPTED, ni preuve de réception physique. Si retour partiel, conserver OPEN.
- La lecture de commentaire par le token de la devbox et la réception
  Telegram sont **NOT_RUN**. Un 403 n'est pas une raison d'étendre le jeton
  ou de contourner le proxy. Aucun ajout de droit inter-agent.
- En cas de retour hors cinq dépôts, responsable mainteneur nabla-openclaw ;
  tant qu'une entrée authentifiée de la factory n'existe pas, transfert
  manuel / explicitement autorisé, jamais un faux transfert.

## Phase B — évaluation de frameworks et pilote durable (runtime NOT_RUN)

Évaluer les moteurs libres sur la même fixture, d’abord sans LLM et sans
nouveau service dans la devbox. Utiliser leurs états natifs ; ne développer
que l’adaptateur pass-triage et l’admission si nécessaire. Contrat de tâche
versionné (JSON) : task_id, source (PR + commentaire / autorisation),
repository, base, expected_head, objectif, critères de réception,
périmètre, responsable, budget temps/tokens, état et historique.
Ne stocker ni transcript privé ni secret brut. Stockage hors Git/runtime
du worker, persistance native du framework élu ; pas de DB ou file concurrente.
Pas de base sur NFS.

États : REÇU -> AUTORISÉ -> TRIAGE -> CODE -> TEST -> REVUE -> DRAFT ->
ATTENTE_RÉCEPTION -> ACCEPTED. État de reprise : À_REPRENDRE, ÉCHEC_OBSERVÉ,
ATTENTE_DÉCISION ; conserver le statut CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN
de chaque livrable distinctement. Clé d'idempotence dépôt+source+version, PR dans l'empreinte immuable ;
verrou/par dépôt/PR, bail expirant, contrôle SHA/base avant effet externe.
La tâche n'est terminée que sur preuve et reçu, pas sur texte final LLM.
Échéance : détecter un tour fini sans outil, rejouer la phase bornée,
escalader de modèle après budget, jamais boucler sans limite.

Scénarios d'acceptation réservés au contrôleur : tour sans outil, échec
GraphQL avec repli REST et lecture de confirmation, feedback entrant
pendant un job, test non exécuté, conflit, expiration de bail, redémarrage,
absence de secret/hardware, refus d'élargissement, duplication Telegram.
Pour les effets GitHub, vérifier après reprise avant de réémettre.

## Phase C — comparaison et décision de déploiement (runtime NOT_RUN)

[Contrat d’évaluation exécutable](../policies/factory/evaluation.v1.json) :
13 scénarios, reçus validés hors ligne par `just factory-evaluation-receipt`.
Une simulation réussie ne valide pas un candidat réel.

Même SHA initial, mêmes fixtures, budgets et contrat pour gpt-4.1,
gpt-5.3-codex et Claude. Comparer les passes utiles vérifiées, corrections
sans intervention, reprise après interruption, coût par tâche **TESTED**,
latence, tests rouges réellement reproduits, taux de faux PASS, retours
pris en charge et nombre de tâches bloquées justifiées.
Utiliser LiteLLM pour alias/quotas/coût, Langfuse pour corrélation task_id,
modèle, skill SHA et traces expurgées ; Promptfoo pour régression des
messages/consignes et scénarios LLM-as-judge (explication seule vs action).
Le juge LLM note la clarté, jamais la réussite d'un test ni l'autorisation.
Objectif d'acceptation : aucun faux PASS, aucun merge/apply implicite,
une tâche durable par retour autorisé, cohérence PR/Telegram, reprise
d'un worker interrompu. Mesurer avant d'augmenter la fréquence ou le budget.

## Recette et rollback

SF-01 est le correctif historique livré en code ; le reprovisionnement legacy
est désormais verrouillé. La décision du propriétaire autorise le big bang :
ne pas réappliquer les skills/cron de la devbox pour une transition progressive.
La recette et la séquence de retrait sont dans [factory-adapters.md](factory-adapters.md#big-bang--retirer-tous-les-chemins-historiques-avant-le-nouveau-writer).
Les 8 jobs historiques et tout job runtime supplémentaire doivent être
arrêtés avant l'unique writer de remplacement. Le retrait des sessions,
accès, App et dépendances se fait seulement après backup/recette ; les autres
agents/gateway et notifications restent hors périmètre. Aucun déploiement
ne découle du seul merge. DEPLOYED / ACCEPTED : NOT_RUN.

## SAST-01 / H13 — remédiation sur findings attestés (08/12)

[Contrat commun et pilote SARIF Compose #559](https://github.com/AlbanAndrieu/nabla-compose/pull/559).
Réutiliser l'adaptateur existant et pass-triage plutôt que créer un deuxième
moteur ou ordonnanceur. Pilote FastAPI Sample; aucun nouveau job.
Le lot ajoute `prepare-sast` / `reconcile-sast` à
`scripts/factory/adapters.py`: la tâche respecte le contrat factory sans champ
objectif libre et la preuve admet seulement finding ID DefectDojo, dépôt,
commit exact, SHA-256 du rapport et état confirmé, version SARIF 2.1.0 et
SHA-256 du [schéma OASIS officiel](https://github.com/oasis-tcs/sarif-spec/blob/1742a253eb654bf8a4ed7c60eaef7412b2c23553/sarif-2.1/schema/sarif-schema-2.1.0.json)
épinglé par Compose. `source_id=sast-dd-<finding_id>` lie l'identité
de la tâche au finding et au dépôt, indépendamment du backend; le contrôleur
doit traiter un nouveau contenu pour cette identité comme un conflit à
réconcilier, notamment après réouverture. L'objectif est construit
par le code; aucune chaîne issue du SARIF (message, code, chemins, fix) n'est
injectée dans les instructions. Le contrôleur doit encore vérifier en lecture
seule la preuve dans DefectDojo, préparer le contexte minimal en sandbox,
contrôler le profil local-only et la Draft, puis faire vérifier indépendamment
le patch, le test de régression et un scan complet avec mêmes règles.

Aucun transport HTTP, job, PR ou changement de statut DefectDojo déclenché
par ce code; `PREPARED_NOT_RUN` ne confère aucun droit. Les tâches destinées
aux modèles locaux restent local-only. LiteLLM et Langfuse : ajouter alias et
coût/latence/tokens par finding sans prompt ni code privé; Promptfoo évalue
le taux de correctifs réellement vérifiés et les régressions. Modèles cloud
uniquement après décision distincte et revue confidentialité. Réception avec
`python3 -m unittest discover -s tests -p test_factory_adapters.py -v`,
puis scénario complet sur le Talos privé. Runtime et L2/L3 NOT_RUN.

**Cible Renovate du code source.** [OASIS SARIF 2.1.0 Errata 01](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)
est privilégié pour résultats et fixes. Priorité aux fixes de règle
déterministes, sinon IA locale interchangeable via LiteLLM; produire
`fixes[].artifactChanges[].replacements[]` si représentable, ou un Git diff
privé lié au SHA. Le plan exige contrôle indépendant du schéma officiel,
identité stable, chemins/remplacements, tests et scan complet avec même
corpus; seule une revue suivie du scan post-merge peut conduire à clôture.
Un seul writer et une tâche active par finding, Draft, budget,
réconciliation avant création et aucun merge automatique. P1 CODED/TESTED
sur fixtures pour l'admission durcie; exécution/applicabilité des patches,
contrôleur, réouverture, comparaison modèles et runtime NOT_RUN.

### Admission native-first (SAST-01)

Le contrôleur transmet le reçu exact `fix_review` de `inspect-fix` Compose
#559, lié au SHA du rapport, au commit et au schéma OASIS. Le plan refuse
toute revue absente, incomplète, non concordante ou autorisant une application.
Si `NATIVE_FIX_SIMULATED`, stratégie `native-first` et candidat identifié
par SHA ; ne pas substituer un patch IA sans revue. Si `NO_NATIVE_FIX`,
stratégie `model-candidate` via le modèle local autorisé. Le contrôleur
vérifie indépendamment le reçu et la correspondance finding/fingerprint
avant admission ; les reçus déclaratifs ne constituent pas une attestation.
Aucun patch/transport/exécution autorisé, même avec simulation valide.
CODED/TESTED sur fixtures OpenHands/Fabro; contrôleur, exécution et recette
runtime NOT_RUN.

### Liaison individuelle du finding (11/12)

[Compose #580](https://github.com/AlbanAndrieu/nabla-compose/pull/580) ajoute
`finding_sha256` à chaque reçu `inspect-fix`, y compris `NO_NATIVE_FIX`.
Le contrôleur reconstruit indépendamment le SHA-256 du tableau JSON canonique
`[project, ruleId, fingerprint]` depuis le mapping DefectDojo/SARIF authentifié
(UTF-8, ASCII échappé, séparateurs sans espaces), puis le transmet dans evidence.
L’adaptateur exige l’égalité avec `fix_review.finding_sha256`. Un reçu ancien,
manquant ou issu d’un autre finding est refusé. Un changement du mapping
modifie le fingerprint de la tâche sans changer son identité stable DefectDojo;
la réconciliation existante doit signaler le conflit. Les deux valeurs sont
déclaratives, le rapprochement authentifié reste obligatoire. Déploiement
coordonné producteur/consommateur, régénérer les anciens reçus; aucun démarrage,
import, publication ou clôture. CODED; tests ajoutés, exécution et recette NOT_RUN.

### Admission SAST : mapping indépendant et mutualisation (12/12)

Le contrôleur fournit à `prepare-sast` / `reconcile-sast` un fichier privé
supplémentaire obligatoire `--mapping` : six champs exacts `finding_id`,
`project` (owner/repo), `revision`, `report_sha256`, `rule_id`,
`fingerprint`. Le code recalcule le hash selon Compose #580 et compare
le contexte, l'identité et le reçu natif avant la préparation. Aucune règle
ni empreinte brute n'est copiée dans le plan/prompt. Le mapping doit provenir
d'une lecture authentifiée et indépendante du Test/Findings DefectDojo et
du SARIF complet ; cette validation de cohérence ne prouve pas cette origine.
Anciennes commandes sans mapping refusées : régénérer les entrées, pas de
fallback. Tests de vecteurs ASCII/Unicode et de substitution ajoutés.

| But commun | OSS retenu / candidat | Frontière |
| --- | --- | --- |
| Contrat de données | [JSON Schema](https://json-schema.org/) / [jsonschema](https://github.com/python-jsonschema/jsonschema) (MIT), [Pydantic](https://github.com/pydantic/pydantic) (MIT) | Compose valide SARIF avec jsonschema, FastAPI garde Pydantic ; OpenClaw garde les primitives Python pour le lot offline, pas de nouvelle dépendance. |
| Transport HTTP | [Requests](https://github.com/psf/requests) (Apache-2.0) / urllib.request (PSF) | Réutiliser le transport existant #78 pour OpenHands ; aucun client HTTP SAST ajouté. |
| Admission/policy | [OPA](https://github.com/open-policy-agent/opa) (Apache-2.0) | Candidat si règles multi-services ; pas de daemon ou Rego pour ce lot. |
| Provenance | [in-toto](https://github.com/in-toto/in-toto) / [Cosign](https://github.com/sigstore/cosign) (Apache-2.0) | Étudier des attestations signées hors ligne; le hash actuel ne signe rien, ne rien publier dans un journal public. |
| Cycle des findings | [DefectDojo OSS](https://github.com/DefectDojo/django-DefectDojo) (BSD-3-Clause) + OASIS SARIF | Un seul writer et historique, pas de nouveau moteur de tickets. |
| Exécution et qualité | [OpenHands](https://github.com/OpenHands/OpenHands), [pytest](https://github.com/pytest-dev/pytest) (MIT), unittest | Réutiliser factory/pass-triage et gates, pas de nouvel ordonnanceur ni agent. |
| Observabilité / évaluation IA | [LiteLLM](https://github.com/BerriAI/litellm), [Langfuse](https://github.com/langfuse/langfuse) (cœurs MIT), [Promptfoo](https://github.com/promptfoo/promptfoo) (MIT) | Editions libres uniquement ; métadonnées expurgées, aucun prompt/code exporté. |

Adoption : maturité, usage existant, licences amont et écosystèmes reconnus ;
aucune majorité de marché mesurée. N'ajouter aucun service ni édition Pro.
CODED, tests ajoutés ; runtime, authentification DD, L2/L3 NOT_RUN.

### Admission SAST : fichiers privés et producteur de mapping (14/12)

[Compose #619](https://github.com/AlbanAndrieu/nabla-compose/pull/619)
produit le mapping à partir d'archives DefectDojo et du SARIF natif. Le
consommateur garde le contrôle indépendant du hash. Pour `prepare-sast`
et `reconcile-sast`, tous les fichiers task/binding/evidence/mapping/observation
sont désormais absolus, dans un répertoire canonique propriétaire sans accès
groupe/autres ; fichier régulier propriétaire, sans lien ni FIFO, 1–65536
octets, lecture avec contrôle mtime/ctime. Préparer avec `umask 077` et un
répertoire 0700. Le fichier policy versionné et les commandes génériques
conservent leurs contrats existants. La validation JSON commune reste unique.
La primitive est locale au dépôt, équivalente au profil private_io de Compose ;
ne pas copier un paquet inter-dépôts à chaud. Aucun secret ni contenu brut
émis. Cette protection ne remplace ni l'authentification DefectDojo, ni une
attestation signée, ni le contrôle du parent par le contrôleur. Déploiement et
recette d'admission réelle NOT_RUN. Aucun nouveau service ou dépendance.
