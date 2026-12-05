# Pass-triage — contrat cible des extensions (05/12/2026)

**Décision opérateur :** un moteur principal, pas de moteurs concurrents. Ce
document est une spécification de migration : l'ABI des extensions n'est pas
implémentée par le protocole 2. Le code de référence est
[`scripts/coder/devbox-pass-triage.py`](../scripts/coder/devbox-pass-triage.py)
([source stable](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/scripts/coder/devbox-pass-triage.py)), maintenu par nabla-openclaw.
Le [déploiement local contrôlé](pass-triage-local.md) reste le mode cible
jusqu'à ce que l'extension soit réceptionnée.

## Responsabilités

| Composant | Autorité |
| --- | --- |
| Moteur principal | PR existante d'abord, base/HEAD/arbre propre, références protégées, registre de profils/extensions explicites, sélection unique de l'ITEM, délai et reprise idempotente, cache Git par SHA, CI, blocages, icône, statuts et droit au silence |
| Extension d'un dépôt | Collecte de faits métier, sources spécifiques déclarées, candidats d'ITEM et contrôles locaux complémentaires ; règles métier et tests maintenus par le dépôt propriétaire |
| Modèle | Jugement : correction/refactor/revue, puis recopie des faits du rapport principal |
| Propriétaire | Revue des changements, installation, autorisations runtime, validation et merge |

Ne pas recopier le registre/sélecteur/rapport dans chaque dépôt. Un profil
sans besoin métier particulier réutilise le moteur et ses gates existantes,
sans extension artificielle. Les hooks/quality gates restent propriété du dépôt.

## Interface à implémenter dans le moteur (proposition v1)

- Registre central explicite des extensions approuvées : repository, version
  d'interface, identifiant d'extension, chemin relatif et provenance révisée
  (commit/empreinte). Pas d'auto-découverte depuis HOME, pas de pip, curl ou
  téléchargement/exécution depuis un prompt. L'extension d'un dépôt
  professionnel n'est pas autorisée par le registre personnel.
- Extension stdlib, ou adaptateur vers un outil déjà installé, exécutée en
  sous-processus depuis la racine Git explicite, à délai et taille de sortie
  bornés ; entrées JSON avec `schema: pass-triage-plugin/v1`, repo, phase,
  HEAD, base et mode offline. Les entrées sont des faits, jamais un prompt
  libre ni des secrets. Une extension n'est pas une barrière d'isolation :
  seuls les artefacts approuvés peuvent être exécutés ; garder le sandbox
  Devbox et les restrictions existantes. Ne pas exécuter un plugin modifié
  dans le worktree tant que sa nouvelle version n'a pas été revue.
- Hooks de faits **proposés** : `collect` (sources et candidats ordonnables),
  `validate` (contrôles métier), `evidence` (preuves bornées à agréger).
  Résultats JSON validés : identifiants, état PASS/FAIL/NOT_RUN/BLOCKED,
  SHA/base, références de preuve expurgées et IDs de commandes autorisées.
  Pas de commande shell arbitraire issue de JSON, pas d'accès à un secret.
  Le moteur résout les commandes par le registre et les gates du dépôt.
- Aucun hook de publication : ni push, merge, CI dispatch, deploy, apply,
  sudo ou accès matériel/LAN implicite. L'extension ne peut ni remplacer
  les résultats CI/gate, ni abaisser la priorité d'un défaut bloquant,
  ni produire directement une icône verte ou du silence.
- Échec de chargement, version incompatible, timeout, résultat malformé,
  SHA/base divergent ou contrôle obligatoire absent : fail closed ; preuve
  NOT_RUN/BLOCKED ou FAIL selon le fait, jamais PASS. Les résultats
  d'extension sont liés à la provenance de l'adaptateur ainsi qu'au SHA de
  HEAD, à la base et à la version du moteur. Reprise et compte rendu passent
  uniquement par les commandes du moteur.

## Point d'entrée commun

Après installation explicite du protocole 2 à un SHA approuvé, depuis la
racine d'un clone personnel isolé et propre (voir [procédure](pass-triage-local.md)) :

```bash
root="$(git rev-parse --show-toplevel)"
pass-triage start --root "$root"
pass-triage check --root "$root"
pass-triage report --root "$root"
```

Traiter l'unique ITEM entre start et check ; committer le lot avant check.
En cas de EN_COURS, relancer la même commande. Les extensions futures ne
changent pas cette CLI. Les moteurs locaux historiques restent autoritaires
pour leurs contrôles supplémentaires jusqu'à réception de leur remplacement.

## Migration et réception

1. **Nabla-openclaw** : définir puis tester le registre, le schéma et les
   hooks, versionner l'interface et publier une version révisable du moteur.
2. **FastAPI, Compose, Bababou** : inventorier les règles des moteurs locaux,
   extraire uniquement les contrôles spécifiques en extensions et faire
   tourner les mêmes fixtures via ancien et nouveau points d'entrée.
   Ne pas supprimer l'ancien CLI avant parité des verdicts, priorités,
   preuves et garde-fous ; ensuite le transformer en simple wrapper ou le
   retirer, sans duplication de logique.
3. **Site Alban, YubiKey, Workstation et Dotfiles** : profils existants et
   adaptateurs minces seulement si besoin spécifique ; garder les gates
   natives. L'exécution sur HOME actif est interdite : clone isolé.
4. **Réception transverse** : tests hermétiques (faux gh/uv/just/mise,
   origin Git local, GIT_CONFIG_GLOBAL vide), scénarios version incompatible,
   plugin absent/malformé, tentative d'affaiblissement, timeout/reprise,
   cache SHA/base/provenance, CI rouge et aucune sortie verte/silence invalide.
   Comparer les trois modèles sur une tâche et SHA identiques (durée, coût,
   résultat, verdict du moteur). Exécuter les gates existantes de chaque
   dépôt au SHA livré ; sur workstation, vérifier l'installation au SHA
   approuvé, sans toucher aux services ni au HOME de production. Une
   migration non exécutée reste NOT_RUN, jamais DEPLOYED/ACCEPTED par Git.

**Ordre :** moteur et contrat d'abord, parité par dépôt ensuite, bascule
versionnée (PR Draft) puis réception explicite. Pas de changement des
priorités métier existantes ni activation automatique des jobs.
