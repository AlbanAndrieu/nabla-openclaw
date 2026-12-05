# Pass-triage — contrat cible des extensions (05/12/2026)

**Décision opérateur :** un moteur principal, pas de moteurs concurrents.
Le [moteur de référence](../scripts/coder/devbox-pass-triage.py)
([source stable](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/scripts/coder/devbox-pass-triage.py))
implémente le protocole 3 et l'interface v1 en **pilote local opt-in**.
Le déploiement/activation et la parité complète demeurent NOT_RUN. Le mode
Devbox et les cinq jobs planifiés existants ne sont pas modifiés au runtime ;
le [remplacement intégral](factory-adapters.md) verrouille leur reprovisionnement.
Les gates natives restent inchangées.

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

## Interface v1 — implémentation pilote

- Registre central `PLUGINS` dans le moteur : dépôt, identifiant, chemin
  relatif, SHA-256 des octets approuvés, sources et IDs métier autorisés,
  contrôles obligatoires par hook. Pas d'auto-découverte depuis HOME, pas
  d'import de module du worktree, pip, curl ou téléchargement implicite.
- Sélection explicite : `--plugin fastapi-roadmap-v1` uniquement en mode
  local sur FastAPI. Les autres profils ne chargent aucune extension.
  `pass-triage plugins` liste la provenance attendue.
- Le moteur lit avec Git les blobs réguliers au HEAD exact, sans replace
  objects ; la source du plugin doit correspondre à l'empreinte approuvée.
  Un fichier absent, non suivi, modifié ou symbolique est refusé. Il exécute
  exactement ces octets via Python stdlib (`-I -S -B`), depuis le clone
  explicite, environnement réduit, HOME temporaire, sans héritage des
  variables de secrets. **Ce n'est pas un sandbox OS** : seuls les
  artefacts approuvés sont exécutés. Le premier adaptateur ne fait aucune
  opération de fichier, réseau ou sous-processus : il traite stdin/JSON.
- Requête JSON : `schema: pass-triage-plugin/v1`, `plugin`, `repo`,
  `phase`, `head`, `base`, `mode: offline`, `sources` (contenu des
  seules sources de roadmap autorisées, lu au HEAD). Limites :
  code 32 KiB, requête 64 KiB, sortie 8 KiB, 10 s par sous-processus ;
  groupe de processus arrêté à l'expiration, stderr non publié.
- Réponse JSON : mêmes identifiants (`schema, plugin, repo, phase, head,
  base`), `status` (PASS/FAIL/NOT_RUN/BLOCKED), `candidates`, `checks`.
  Un PASS `collect` doit fournir un seul candidat enregistré avec
  `id, source, line, command_id` ; le seul ID de commande v1 est
  `inspect-roadmap` (référence à lire, aucun shell fourni/exécuté).
  PASS `validate` et `evidence` exigent les contrôles nommés du registre,
  chacun `id, status, source, line` ; preuve ancrée dans la ligne du
  candidat. Un état non PASS ne fournit pas de candidats/contrôles.
  Clés supplémentaires ou dupliquées, SHA/base/version discordants,
  sources/IDs hors registre, preuve manquante ou sortie tronquée :
  NOT_RUN, jamais PASS.
- Le moteur exécute les trois hooks dans le check au SHA courant, conserve
  le résultat séparé de la gate native, puis applique d'abord les priorités
  communes (branche, gate, tests rouges, PR, CI, feedback). Le candidat
  métier intervient après celles-ci. Un item parqué reste en attente.
  Un plugin absent/invalide bloque la preuve agrégée, la publication et
  le silence ; un plugin PASS ne transforme jamais une gate/CI rouge en
  verte. Aucune commande de publication, runtime ou matériel dans l'ABI.
- Cache Git privé : HEAD + base + identité du plugin (empreinte, schema,
  protocole et empreinte du moteur), résultats de hooks et contrôle natif.
  Le même plugin doit être spécifié à chaque appel ; une autre version/ID
  exige une nouvelle branche de passe. Un changement de HEAD exige check.
  Le mode sans plugin conserve sa CLI et ses preuves historiques.

## Pilotage FastAPI H05/H17

Le pilote extrait seulement la priorité locale à partir des deux lignes
primaires P0 de la roadmap, selon AGENTS.md FastAPI. Le portefeuille
inter-dépôts place H17 devant H05 : arbitrer le reçu exact du préflight H05
avant de changer l'ordre local. H05 précède H17 tant que la cellule de statut
de H05 n'est pas exactement ACCEPTED ; une référence historique, une
mention négative ou un résultat absent ne suffit pas. Le CLI historique
réutilise le même parseur H05/H17. Le moteur commun exige désormais les
deux workflows exacts `Python package` et `Production Smoke` au SHA de
master, à start et report. Il conserve les autres contrôles CI connus :
un workflow manquant, ignoré ou en échec ne prouve pas une CI verte.
Pour une Draft existante ou un HEAD modifié, il route L1 selon les
chemins (documentation seule, UI ou gate générale), puis lance L2 natif
et L3 natif dans cet ordre. Après une réécriture L2, tout reçu est invalidé
jusqu'au prochain commit propre ; aucune publication automatique.
Une Draft vérifiée reste prioritaire sur H05/H17. Les tests hermétiques
couvrent ces contrats ; le CLI historique reste actif jusqu'à comparaison
complète des reçus, CI et exécution réelle L1/L2/L3 (NOT_RUN). Les critères
runtime Cloud/TrueNAS ne sont pas remplacés. Rejouer les sept scénarios
comparatifs avec les octets Git des deux clones explicitement approuvés :

```bash
# Depuis la racine du clone OpenClaw, vers un clone FastAPI propre.
FASTAPI_PARITY_ROOT=/chemin/absolu/fastapi-sample \
  python3 -m unittest discover -s tests -p test_pass_triage_fastapi_parity.py -v
```

Le test utilise un origin Git local, faux gh/just, stubs L2/L3 ; il compare
les décisions et reçus simulés, pas les vraies portes ni le runtime.

## Point d'entrée commun

Après revue/merge et installation explicite du protocole 3 et de l'adaptateur
FastAPI (voir [procédure](pass-triage-local.md)), depuis la racine d'un
clone FastAPI personnel isolé et propre :

```bash
root="$(git rev-parse --show-toplevel)"
pass-triage start --root "$root" --plugin fastapi-roadmap-v1
# Traiter l’ITEM puis committer les changements intentionnels.
pass-triage check --root "$root" --plugin fastapi-roadmap-v1
pass-triage report --root "$root" --plugin fastapi-roadmap-v1
```

Traiter l'unique ITEM entre start et check ; committer le lot avant check.
En cas de EN_COURS, relancer la même commande. Les extensions ne changent pas les trois actions ni leur reprise. Les moteurs locaux historiques restent autoritaires
pour leurs contrôles supplémentaires jusqu'à réception de leur remplacement.

## Migration et réception

1. **Nabla-openclaw** : registre, schéma, hooks et protocole 3 CODED ;
   réception au SHA précis dans la PR. Activation réelle NOT_RUN.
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
