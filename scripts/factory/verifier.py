"""SF-04 : vérification indépendante d'un candidat du worker, non raccordée.

Le vérificateur travaille dans son propre clone, préparé par lui au SHA du
candidat : jamais le .git du worker, dont les caches et preuves ne sont pas
fiables. Il ne publie rien ; un PASS rend seulement la publication examinable.
"""

import re
import subprocess


def git(clone, *args):
    return subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True, check=False)


def verify(plan, task, clone, candidate_sha, *, run):
    """Retourner (statut, raison). run(argv) -> (code, sortie) exécute pass-triage."""
    if not re.fullmatch(r"[0-9a-f]{40}", candidate_sha or "") or candidate_sha == task["head_sha"]:
        return "REFUSED", "CANDIDAT_INVALIDE"
    if git(clone, "rev-parse", "HEAD").stdout.strip() != candidate_sha:
        return "REFUSED", "HEAD_DIFFERENT"
    if git(clone, "status", "--porcelain", "--untracked-files=all").stdout:
        return "REFUSED", "ARBRE_NON_PROPRE"
    # Le candidat doit descendre de la tête relue par l'admission, sans réécriture.
    if git(clone, "merge-base", "--is-ancestor", task["head_sha"], candidate_sha).returncode != 0:
        return "REFUSED", "HISTOIRE_REECRITE"
    output = ""
    for argv in plan["triage_argv"]:
        argv = [str(clone) if part == "/workspace" else part for part in argv]
        code, out = run(argv)
        if code != 0:
            return "FAILED", f"{argv[1].upper()}_EXIT_{code}"
        output += out
    # La porte doit avoir été prouvée sur ce SHA exact, pas sur un autre commit.
    if not re.search(r"Porte : PASS \([^)]*HEAD " + candidate_sha[:7], output):
        return "FAILED", "PORTE_NON_PROUVEE"
    return "VERIFIED_PUBLICATION_REVIEW_REQUIRED", "PORTE_PASS"
