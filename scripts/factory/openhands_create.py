"""SF-04 : création vide et réservation durable, sans transport actif."""

import json
import os
import re
import stat


def empty_request(plan):
    """Dériver la création vide d'un plan canonique, jamais envoyer l'objectif."""
    if (plan.get("backend") != "openhands"
            or plan.get("status") != "PREPARED_NOT_RUN"
            or plan.get("start_authorized") is not False
            or plan.get("publication_authorized") is not False):
        raise ValueError("PLAN_INVALIDE")
    create = plan["create"]
    body = create["json"]
    cid = body["conversation_id"]
    if (create["method"] != "POST" or create["path"] != "/api/conversations"
            or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", cid)
            or plan["lookup"]["path"] != f"/api/conversations/{cid}"
            or body["workspace"] != {"kind": "LocalWorkspace", "working_dir": "/workspace"}
            or body["worktree"] is not False
            or body["tags"] != {"nablataskid": plan["task_id"], "nablatasksha256": plan["task_sha256"]}):
        raise ValueError("PLAN_INVALIDE")
    # Liste positive : aucun initial_message, run, hook, plugin ou outil client.
    return {"method": "POST", "path": "/api/conversations", "json": {
        **{key: body[key] for key in ("conversation_id", "agent_profile_id", "workspace",
                                     "worktree", "max_iterations", "tags")},
        "initial_message": None,
    }}


def reserve(directory, repository, plan):
    """Marqueur durable exclusif, sur disque local privé, sans expiration."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", repository):
        raise ValueError("DEPOT_INVALIDE")
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("REPERTOIRE_NON_PRIVE")
        try:
            marker = os.open(repository + ".pending", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=fd)
        except FileExistsError:
            return False
        with os.fdopen(marker, "w", encoding="utf-8") as stream:
            json.dump({"task_id": plan["task_id"], "task_sha256": plan["task_sha256"]}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(fd)
        return True
    finally:
        os.close(fd)


def attempt(plan, repository, directory, *, authorize, lookup, reconcile, submit):
    """Contrôleur injectable : pas de CLI, ni réseau, ni autorisation intégrée.

    Les callbacks appartiennent au contrôleur de confiance. authorize doit
    vérifier l'admission, le dépôt/SHA, le profil, l'isolation et l'exclusivité
    du writer ; un booléen dans un JSON n'est jamais une preuve. La réservation
    locale n'est pas un verrou distribué et ne doit pas être partagée via NFS.
    """
    request = empty_request(plan)
    if authorize(repository, plan, request) is not True:
        return "ADMISSION_REFUSED"
    if not reserve(directory, repository, plan):
        return "RESERVATION_REVIEW_REQUIRED"
    # Le marqueur reste même après une erreur ou un crash. Aucun retry/effacement.
    try:
        before = reconcile(plan, lookup(plan))["status"]
        if before != "ABSENT_REVIEW_REQUIRED":
            return before
        submit(request)
        after = reconcile(plan, lookup(plan))["status"]
    except (OSError, ValueError, KeyError, TypeError):
        return "AMBIGUOUS_REVIEW_REQUIRED"
    if after == "MATCHED_NATIVE_RUN":
        return "CREATION_OBSERVED_REVIEW_REQUIRED"
    return "AMBIGUOUS_REVIEW_REQUIRED"
