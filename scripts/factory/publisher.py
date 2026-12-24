"""SF-04 : publieur indépendant d'un candidat vérifié, non raccordé.

Il avance la branche d'une Draft déjà ouverte, et rien d'autre : ses deux seuls
accès à GitHub sont les callbacks read_pr et push du contrôleur. Il n'a aucun
moyen de fusionner, de passer en Ready, de forcer un push ou de créer une branche.
"""

import hashlib
import hmac
import json

VERIFIED = "VERIFIED_PUBLICATION_REVIEW_REQUIRED"
TASK_KEYS = ("repository", "pr", "branch", "base_sha", "head_sha", "source_id")


def _mac(key, body):
    if not isinstance(key, bytes) or len(key) < 32:
        raise ValueError("CLE_INVALIDE")
    return hmac.new(key, json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def seal(task, candidate_sha, status, *, key):
    """Reçu du vérificateur, scellé par une clé que le worker n'a jamais."""
    body = {**{name: task[name] for name in TASK_KEYS}, "candidate_sha": candidate_sha, "status": status}
    return {**body, "mac": _mac(key, body)}


def publish(receipt, task, directory, *, key, repositories, read_pr, push, reserve):
    """Retourner (statut, raison) ; au plus un push par candidat, jamais rejoué.

    read_pr(repository, pr) relit GitHub comme pour l'admission.
    push(repository, branch, expected_sha, candidate_sha) fait un seul push en
    avance rapide et lève une erreur si la branche distante n'est plus à expected_sha.
    reserve est openhands_create.reserve : un marqueur durable par candidat.
    """
    body = {name: value for name, value in receipt.items() if name != "mac"}
    if not hmac.compare_digest(_mac(key, body), str(receipt.get("mac"))):
        return "REFUSED", "RECU_NON_AUTHENTIQUE"
    if body["status"] != VERIFIED:
        return "REFUSED", "CANDIDAT_NON_VERIFIE"
    if any(body[name] != task[name] for name in TASK_KEYS):
        return "REFUSED", "RECU_D_UNE_AUTRE_TACHE"
    repository, branch, candidate = body["repository"], body["branch"], body["candidate_sha"]
    if repository not in repositories:
        return "REFUSED", "DEPOT_NON_AUTORISE"
    # shortcut: comme l'admission, seule une Draft existante est servie ; ouvrir
    # une nouvelle Draft viendra avec l'admission des branches factory/.
    if body["pr"] is None:
        return "REFUSED", "PR_REQUISE"

    def draft_at(sha):
        info = read_pr(repository, body["pr"])
        return (info.get("state") == "open" and info.get("draft") is True and info.get("head_sha") == sha
                and info.get("head_ref") == branch and info.get("base_sha") == body["base_sha"]
                and info.get("base_ref") in ("master", "main") and branch != info.get("base_ref"))

    if not draft_at(body["head_sha"]):
        return "REFUSED", "PR_MODIFIEE_DEPUIS_LA_VERIFICATION"
    if not reserve(directory, "publish-" + candidate, {"task_id": body["source_id"], "task_sha256": receipt["mac"]}):
        return "REFUSED", "DEJA_TENTE"
    # Le marqueur reste même après une erreur : l'issue d'un push perdu se relit, ne se rejoue pas.
    try:
        push(repository, branch, body["head_sha"], candidate)
        published = draft_at(candidate)
    except (OSError, ValueError):
        published = False
    return ("PUBLISHED_DRAFT", "TETE_RELUE") if published else ("AMBIGUOUS_REVIEW_REQUIRED", "TETE_NON_CONFIRMEE")
