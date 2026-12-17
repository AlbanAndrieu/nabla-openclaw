"""SF-04 : admission d'une demande Telegram en tâche factory, sans réseau ni raccordement.

La Gateway OpenClaw remet un événement expurgé (expéditeur authentifié par
Telegram, type de conversation, identifiant du message, dépôt, PR, objectif).
L'admission vérifie l'expéditeur contre la liste du propriétaire fournie par
l'opérateur, jamais par la demande, puis relit la PR par un callback du
contrôleur : les SHA et la branche viennent de GitHub, pas du texte reçu.
"""

import hashlib
import hmac

EVENT_FIELDS = {"channel", "sender_id", "chat_type", "message_id", "repository", "pr", "objective"}
# Borne du profil pilote (docs/factory-adapters.md) : 1800 s, 100 itérations.
MAX_SECONDS, MAX_ITERATIONS = 1800, 100


class AdmissionError(ValueError):
    """Code fixe, sans donnée fournie par le demandeur."""


def require(condition, reason):
    if not condition:
        raise AdmissionError(reason)


def source_id(salt, sender_id, message_id):
    """Identifiant opaque et stable du message ; ne révèle pas l'identifiant Telegram."""
    mac = hmac.new(salt, f"telegram:{sender_id}:{message_id}".encode(), hashlib.sha256)
    return "tg-" + mac.hexdigest()[:40]


def admit(event, *, owner_ids, salt, policy, read_pr):
    """Retourner la tâche admise ou lever AdmissionError ; n'autorise ni démarrage ni publication.

    owner_ids et salt viennent de la configuration privée de l'opérateur.
    read_pr(repository, pr) relit GitHub et rend state, draft, head_sha,
    base_sha, head_ref et base_ref.
    """
    require(isinstance(event, dict) and set(event) == EVENT_FIELDS, "EVENEMENT_INVALIDE")
    require(isinstance(salt, bytes) and len(salt) >= 32, "SEL_INVALIDE")
    require(event["channel"] == "telegram" and event["chat_type"] == "private", "CANAL_NON_AUTORISE")
    sender, message = event["sender_id"], event["message_id"]
    require(type(sender) is int and type(message) is int and sender > 0 and message > 0, "EVENEMENT_INVALIDE")
    require(sender in owner_ids, "EXPEDITEUR_NON_AUTORISE")
    repository, pr = event["repository"], event["pr"]
    require(repository in policy["repositories"], "DEPOT_NON_AUTORISE")
    # shortcut: seul le retour sur une Draft existante est admis ; une nouvelle
    # branche factory/ exige de relire la branche par défaut, à ajouter avec son cas.
    require(type(pr) is int and 0 < pr <= 2147483647, "PR_REQUISE")
    info = read_pr(repository, pr)
    require(isinstance(info, dict) and info.get("state") == "open" and info.get("draft") is True, "PR_NON_DRAFT")
    require(info.get("base_ref") in ("master", "main"), "BASE_INATTENDUE")
    return {
        "version": 1, "repository": repository,
        "base_sha": info.get("base_sha"), "head_sha": info.get("head_sha"),
        "branch": info.get("head_ref"), "pr": pr,
        "source_id": source_id(salt, sender, message),
        "objective": event["objective"],
        "max_seconds": MAX_SECONDS, "max_iterations": MAX_ITERATIONS,
    }
