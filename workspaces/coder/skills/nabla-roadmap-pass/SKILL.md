---
name: nabla-roadmap-pass
description: Passe de roadmap autonome ; exécuter pass-triage et traiter son ITEM dans une seule PR Draft.
---

# Passe de roadmap

Jusqu'au compte rendu final, chaque message appelle un outil. N'annonce pas un
appel, fais-le. `read` part de la racine de l'espace de travail ; les fichiers du
clone sont sous `<repo>/`. Pour `exec`, utilise explicitement cette racine et les
commandes ci-dessous ; les commandes dans le clone commencent par `cd <repo> &&`.

## 1. Triage

Depuis la racine de l'espace de travail, `exec`, `yieldMs: 120000` :

```bash
/home/coder/bin/pass-triage start <repo>
```

Sur `EN_COURS`, relance exactement la même commande. Les commandes de porte,
sources, choix de branche, ITEM et faits du rapport viennent du script.
Lis la politique du clone et le chemin de skill indiqué par le moteur avant
de modifier le code. Une sortie `BLOQUÉ` impose le diagnostic indiqué, pas une
nouvelle branche.

## 2. Traiter l'item imposé

Exécute le travail indiqué, pas une proposition à sa place. Cherche la cause,
le plus petit correctif complet et un test qui échoue avant et passe après.
Un type généré manquant demande une génération correcte, pas une assertion
supprimée. Les accès, permissions et changements de workflow non autorisés
restent des blocages. Ne modifie pas les protections, les workflows, les secrets ou les données
persistantes. Les opérations runtime (apply, SSH hôte, déploiement, restart)
appartiennent au propriétaire ; donne une commande de réception Workstation.

Après commit sur la branche de travail, depuis la racine :

```bash
/home/coder/bin/pass-triage check <repo>
```

Sur `EN_COURS`, relance exactement la même commande. Les journaux sont indiqués
par le script. N'exécute pas de longue commande autonome qui ne peut être reprise
par le moteur ; privilégie les reproductions ciblées et bornées.

## 3. Refactorer, accélérer, stabiliser

Quand l'ITEM prioritaire est résolu et que le temps le permet, fais une
amélioration cohérente au même périmètre : déduplication, robustesse, ou
performance. Mesure avant/après, même commande et environnement ; vise un gain
d'au moins 10 % pour une optimisation. Une mesure non effectuée est `NOT_RUN`.
L'objectif reste un correctif de code vérifiable, pas un commit artificiel.

## 4. Itérer sur la roadmap

Traite les sources et l'item que le script indique. Sépare `CODE` (implémenter),
`RUNTIME` (commande de réception) et `DÉCISION` (arbitrage). Avance la part code
faisable d'un item externe, sans fabriquer de réussite opérationnelle.
Réconcilie les éléments livrés sur master avec leurs références réelles ;
les éléments historiques ne sont pas des réalisations de cette passe.

## 5. Consolider la roadmap

Après un changement de code, consolide en trois boucles : statuts et preuves,
doublons/obsolètes, recommandations priorisées. Les blocages vont dans
`<repo>/docs/runbooks/<date>-openclaw-roadmap-pass.md` :
`item | classe | blocage | question ou commande de réception`.
Les questions de décision sont regroupées à la fin, pas en cours de passe.

## 6. Publier

Depuis la racine, demande la décision de publication au moteur :

```bash
/home/coder/bin/pass-triage report <repo>
```

Exécute uniquement la publication autorisée par le script, conformément aux
hooks du dépôt. Un blocage de publication conserve les commits locaux ; ne
crée pas une autre PR. PR Draft existante d'abord, un seul lot, jamais de
push sur `master`, force, merge de PR, Ready ou bypass de gate.

Rédige un corps de PR humain avec objectif, changements de toute la PR,
preuves exactes, risques et réception manquante. Les propositions citent un
fichier:ligne et une preuve de cette passe. Ne publie pas les compteurs ou budgets.

## 7. Compte rendu

Depuis la racine : `/home/coder/bin/pass-triage report <repo>`.
Recopie ses faits et sa décision de sortie finale, sans recalculer l'icône.
Un résultat en cours demande un nouvel appel d'outil, pas une conclusion.
Ne confonds pas `CODED`, `TESTED`, `DEPLOYED`, `ACCEPTED` et `NOT_RUN`.

## Alertes et pannes de service

Si le triage remonte une alerte, distingue règle erronée et panne runtime.
Analyse depuis quand, cause probable, correctif et reprise. Une panne runtime
ne justifie pas un commit artificiel. Un correctif de règle exige un test rouge
avant correction. Pour une alerte critique hors dépôt, un seul `sessions_send`
vers `agent:coder:nabla-compose-infra` (`timeoutSeconds: 300`) au format
`[skills/nabla-infra-referee/SKILL.md] ALERTE_INFRA alerte=<Nom> depuis=<date> cause=<cause> correctif=<piste> demandeur=<repo>-roadmap-pass`.
Pour Compose seulement, interroge le référent au format
`[skills/nabla-infra-referee/SKILL.md] INFRA_EN_ATTENTE?` ; après traitement,
transmets `[skills/nabla-infra-referee/SKILL.md] BILAN_INFRA` avec services et PR.
