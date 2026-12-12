---
name: pr
description: Rédiger en français le corps d'une PR (résumé visuel, preuves avant/après, risque de fusion, statuts). À utiliser pour toute création ou mise à jour de corps de PR.
metadata:
  source: "mattpocock-skills:pr (MIT), adaptation française, voir CREDITS.md"
---

# Corps de PR

Écris le corps en **français**, sans préambule, en prose brève, avec le
vocabulaire du dépôt (`GLOSSARY.md` s'il existe). Les identifiants, chemins et
commandes restent tels quels. Passe le corps par fichier
(`gh pr create --draft --body-file <fichier>`), jamais en ligne de commande.

```markdown
## Résumé

<schéma, esquisse de diff ou arbre>

## Preuves (SHA <sha court>)

- **Avant :** <capture, sortie ou test qui échoue>
  **Après :** <capture, sortie ou test qui passe>

## Risque de fusion

**Porte :** <aller simple ou aller-retour>

<facultatif : description>

**Rayon d'impact :** <un mot>

<facultatif : conséquences possibles de la fusion>

## Statuts

| Statut | État |
|---|---|
| CODED / TESTED | ... |
| DEPLOYED | ... ou NOT_RUN avec la raison |
| ACCEPTED | ... ou NOT_RUN avec la réception attendue |
```

## Résumé

Choisis la vue la plus petite qui rend le point clair :

- logique ou algorithme : pseudo-code ;
- flux d'exécution : arbre d'appels ;
- interface : arbre de composants, avec l'état et les frontières de modules utiles ;
- responsabilités de fichiers ou refactorisation large : arbre de fichiers peu profond ;
- interactions, flux de contrôle ou de données : diagramme Mermaid ;
- ce qui change dans une forme existante : bloc `diff` à la forme du sujet
  (composants, arborescence, pile d'appels, état) ;
- bloc complet seulement si l'essentiel est nouveau, si le contexte omis
  cacherait l'ordre ou la propriété, ou si une forme cible copiable est utile.

```diff
 on(save)
-  write content
+  if content is unchanged
+    return cached result
+  write new content
```

Place chaque visuel à côté du court texte qu'il illustre. Garde seulement les
appels, fichiers, props, états et frontières nécessaires. Un ou deux visuels
suffisent en général : ne noie pas le relecteur.

## Preuves

Preuve concrète que le changement marche, avec un avant et un après, au SHA
exact publié. Une capture d'écran est la meilleure preuve quand le changement
est visuel et que l'environnement le permet. Sinon, preuve d'exécution : le test
précis qui échouait et qui passe (en pseudo-code si utile), la sortie de la
commande ou de la gate. Une preuve absente s'écrit `NOT_RUN` avec sa raison,
jamais un PASS supposé.

## Risque de fusion

**Porte** : une porte aller-retour se repasse (revert simple, peu risqué) ; une
porte aller simple ne se repasse pas (suppression de données, migration,
publication externe, rotation de secret). Dis laquelle.

**Rayon d'impact** : portée possible du changement (consommateurs cassés,
déploiement, sécurité, coûts, mise en page, mobile…). Envisage tous les cas.

## Statuts

Sépare `CODED`, `TESTED`, `DEPLOYED` et `ACCEPTED`. Ce qui n'a pas tourné est
`NOT_RUN`, avec la réception à faire et son responsable. Ne publie ni secret, ni
jeton, ni compteur ou budget interne.
