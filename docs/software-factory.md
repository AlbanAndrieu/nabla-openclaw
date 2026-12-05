# Vers une Software Factory Nabla — roadmap validée (05/12/2026)

> Décision du propriétaire (05/12) : gratuit, open source et auto-hébergé.
> La roadmap est acceptée ; le choix du moteur et le déploiement restent
> soumis aux preuves. Voir [évaluation et architecture homelab](factory-evaluation.md).
> Fabro est le premier candidat libre, OpenHands le deuxième ; Symphony et
> Temporal sont des références/fallbacks. Pas d'orchestrateur maison avant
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

```mermaid
flowchart TD
    TG[Telegram : conversation opérateur] --> I[Admission authentifiée et périmètre]
    GH[GitHub : PR / roadmap / CI] --> I
    C[Cron : échéances] --> I
    I --> Q[(File durable de tâches et preuves)]
    Q --> O[Orchestrateur déterministe]
    O --> P[pass-triage : un moteur commun et extensions]
    P --> W[Worker de code isolé : devbox]
    W --> V[Tests indépendants et revue du diff]
    V -->|Échec ou incomplet| Q
    V -->|Preuves suffisantes| R[Publication Draft à SHA exact]
    R --> Q
    Q --> N[Compte rendu français PR + Telegram]
    Q --> A[Attente d'autorisation ou réception Workstation]
    A -->|Retour authentifié| I
```

OpenClaw reste la passerelle conversationnelle, pas le seul orchestrateur.
La devbox reste un worker sans accès aux secrets, au LAN privé hors lecture
déjà autorisée, au socket Docker, aux cartes ni au HOME de la Workstation.
Le contrôleur de publication doit à terme être distinct du worker (GitHub
App à jetons éphémères, rulesets, une Draft par périmètre, pas de merge).
Les tests d'acceptation indépendants restent non modifiables par le worker.
Aucun abonnement supplémentaire, port, secret, accès ou nouvel orchestrateur
n'est activé par ce document.

## Alternatives étudiées

| Solution | Rôle | Avis |
| --- | --- | --- |
| [OpenClaw sessions et sous-agents](https://docs.openclaw.ai/concepts/session-tool) / [cron](https://docs.openclaw.ai/cli/cron) | Entrées conversationnelles et déclenchement | Conserver. Les capacités et autorisations de sessions sont distinctes ; vérifier la compatibilité avec la version déployée avant toute évolution. |
| [StrongDM Software Factory](https://factory.strongdm.ai/) / [Attractor](https://github.com/strongdm/attractor) | Spécifications, scénarios indépendants et développement non interactif | Inspiration pour séparer planification, implémentation et validation. Ne pas adopter la suppression de revue humaine dans un homelab de sécurité. Attractor est une spécification, pas un service de production prêt à installer. |
| [Temporal](https://docs.temporal.io/durable-execution) | Orchestration durable, activités, reprises, signaux | Candidat si le prototype minimal justifie le coût opérationnel. L'idempotence des effets GitHub reste à coder. |
| [OpenHands Software Agent SDK](https://github.com/OpenHands/software-agent-sdk) | Worker de code programmable derrière API | Comparer au worker OpenClaw ; isoler sur Workstation, aucun accès Docker depuis le Gateway. |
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
de chaque livrable distinctement. Clé d'idempotence dépôt+PR+source+version ;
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

Après revue et merge humain, vérifier le pin de nabla-compose ; depuis une
Workstation autorisée, consulter docs/coder-agent.md et appliquer le skill
et le moteur avec `just truenas-apply-coder` hors passe active. Réappliquer
les messages versionnés avec `just truenas-apply-coder-cron all` si le plan
de déploiement est approuvé. Ouvrir un nouveau sujet Telegram (les anciens
gardent la copie du skill). Vérifier un seul job de test autorisé, le reçu
de commentaire et le SHA, puis le passage suivant. Rollback : réinstaller le
pin précédent, ne pas redémarrer pendant une passe et conserver les preuves.
DEPLOYED / ACCEPTED : NOT_RUN.
