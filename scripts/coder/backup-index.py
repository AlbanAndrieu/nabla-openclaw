#!/usr/bin/env python3
"""Index des sauvegardes de passes non publiées, pour une reprise par Claude sur la Workstation.

Lecture seule (gh authentifié) : pour chaque branche `openclaw/backup/*` des dépôts de l'agent,
compare la sauvegarde à master et aux PR ouvertes, puis propose une action :
- INTÉGRÉE : rien d'avance sur master, ou mêmes contenus que master : supprimable (par le propriétaire) ;
- DOUBLON <branche> : mêmes fichiers au même contenu qu'une sauvegarde plus récente ;
- DOC_SEULE : documentation seule ; ne pas reprendre, relancer la passe si l'item reste utile ;
- RELANCER : la fiche dit la porte non verte ; corriger le blocage et relancer la passe ;
- CHEVAUCHE #n : touche des fichiers d'une PR ouverte, reprendre dans cette PR ;
- REPRISE_PROBABLE : tous ses fichiers ont changé sur master depuis, comparer avant de reprendre ;
- À_REPRENDRE : travail unique, à rebaser sur master dans une PR Draft.

22/12 : la reprise des passes bloquées par le proxy egress a pris des heures de comparaisons
manuelles (37 branches pour une dizaine d'états). Rien n'est écrit sur GitHub.
Bilan du 23/12 : 364 appels d'outils de reprise pour 28 % des lignes reprises telles quelles,
80 % de documentation ; une passe relancée coûte ~3 USD. Seul un état avec du code et des tests
uniques vaut une reprise.
"""

from __future__ import annotations

import json
import subprocess
import sys

REPOS = ("nabla-compose", "fastapi-sample", "nabla-site-alban", "nabla-site-bababou", "nabla-yubikey")
OWNER = "AlbanAndrieu"
TRAILER = "Openclaw-"


def gh(*args):
    out = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=120, check=True).stdout
    return json.loads(out or "null")


def fiche(message):
    """Trailers `Openclaw-*` de la fiche de reprise posée par le moteur ; l'item vaut le sujet sans fiche."""
    lines = message.splitlines()
    out = {k.removeprefix(TRAILER): v.strip() for k, _, v in (l.partition(":") for l in lines)
           if k.startswith(TRAILER) and v}
    out.setdefault("Item", lines[0] if lines else "")
    return out


def collect(repo):
    refs = gh("api", f"repos/{OWNER}/{repo}/git/matching-refs/heads/openclaw/backup/", "--paginate") or []
    tree = gh("api", f"repos/{OWNER}/{repo}/git/trees/master?recursive=1")
    # Arbre tronqué (gros dépôt) : pas de comparaison de contenu, plutôt qu'une fausse INTÉGRÉE.
    master = None if tree.get("truncated") else {t["path"]: t["sha"] for t in tree["tree"] if t["type"] == "blob"}
    rows = []
    for r in refs:
        sha = r["object"]["sha"]
        cmp = gh("api", f"repos/{OWNER}/{repo}/compare/master...{sha}")
        since = gh("api", f"repos/{OWNER}/{repo}/compare/{sha}...master", "--jq", "[.files[]?.filename]")
        last = (cmp.get("commits") or [{}])[-1].get("commit") or {}
        note = fiche(last.get("message", ""))
        rows.append({"repo": repo, "branch": r["ref"].removeprefix("refs/heads/"), "sha": sha,
                     "date": (last.get("committer") or {}).get("date", ""), "ahead": cmp["ahead_by"],
                     "behind": cmp["behind_by"], "item": note["Item"], "blocker": note.get("Blocker", "?"), "gate": note.get("Gate", ""),
                     "files": {f["filename"]: None if f["status"] == "removed" else f.get("sha")
                               for f in cmp.get("files") or []},
                     "master": master, "since": set(since or [])})
    prs = gh("pr", "list", "--repo", f"{OWNER}/{repo}", "--state", "open", "--json", "number,files") or []
    return rows, [{"number": p["number"], "files": {f["path"] for f in p.get("files") or []}} for p in prs]


def doc_only(files):
    """Fichiers de documentation seulement (Markdown, docs/, openspec/)."""
    return bool(files) and all(f.endswith((".md", ".mdx", ".txt")) or f.startswith(("docs/", "openspec/"))
                               for f in files)


def classify(rows, prs):
    """Ajoute `action` à chaque ligne ; les plus récentes d'abord, un doublon renvoie à la plus récente."""
    seen = {}
    for row in sorted(rows, key=lambda r: r["date"], reverse=True):
        key = tuple(sorted(row["files"].items()))
        overlap = sorted(p["number"] for p in prs if p["files"] & row["files"].keys())
        master = row.get("master")
        if not row["ahead"] or not row["files"] or (
                master is not None and all(master.get(f) == blob for f, blob in row["files"].items())):
            row["action"] = "INTÉGRÉE"
        elif key in seen:
            row["action"] = f"DOUBLON {seen[key]}"
        elif doc_only(row["files"]):
            row["action"] = "DOC_SEULE"
        elif row.get("gate") and not row["gate"].startswith("PASS"):
            row["action"] = "RELANCER"
        elif overlap:
            row["action"] = "CHEVAUCHE " + ", ".join(f"#{n}" for n in overlap)
        elif row["files"].keys() <= row.get("since", set()):
            row["action"] = "REPRISE_PROBABLE"
        else:
            row["action"] = "À_REPRENDRE"
        seen.setdefault(key, row["branch"])
    return sorted(rows, key=lambda r: r["date"], reverse=True)


def render(rows):
    out = ["| Dépôt | Sauvegarde | Date | Avance/retard | Fichiers | Item | Blocage | Action |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        files = ", ".join(sorted(r["files"])[:3]) + (f" (+{len(r['files']) - 3})" if len(r["files"]) > 3 else "")
        out.append(f"| {r['repo']} | `{r['branch']}` | {r['date'][:16]} | +{r['ahead']}/-{r['behind']} "
                   f"| {files.replace('|', '/')} | {r['item'][:80].replace('|', '/')} "
                   f"| {r.get('blocker', '?')[:120].replace('|', '/')} | {r['action']} |")
    return "\n".join(out)


def main(argv):
    repos = argv[1:] or REPOS
    unknown = [r for r in repos if r not in REPOS]
    if unknown:
        print(f"backup-index : dépôt hors agent : {', '.join(unknown)}", file=sys.stderr)
        return 2
    rows = []
    for repo in repos:
        found, prs = collect(repo)
        rows += classify(found, prs)
    print(render(rows) if rows else "Aucune sauvegarde openclaw/backup/*.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
