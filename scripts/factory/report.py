"""SF-03 : rendu du compte rendu Telegram d'une tâche factory, sans envoi ni réseau.

Tout vient de preuves structurées (reçu du publieur, contrôles, roadmap), jamais
d'un texte du worker. Une preuve incohérente ou sans motif lève ValueError : mieux
vaut aucun message qu'un message qui invente un succès.
"""

OWNER = "AlbanAndrieu"
ICONS = {"PASS": "✅", "FAIL": "❌", "NOT_RUN": "⏸️"}


def _why(roadmap, item):
    """Ligne de la roadmap qui porte l'item : le motif n'est jamais reformulé par le worker."""
    line = next((text for text in roadmap.splitlines() if f"[{item}]" in text), None)
    if not line:
        raise ValueError("ITEM_HORS_ROADMAP")
    return line.split(f"[{item}]", 1)[1].strip()


def render(receipt, publication, *, item, roadmap, checks, pending, secret):
    """Rendre le message en français.

    receipt : reçu scellé du vérificateur ; publication : statut du publieur.
    checks : (contrôle, PASS|FAIL|NOT_RUN, motif) ; motif exigé hors PASS.
    pending : (action, responsable, motif) des actions reportées.
    secret : motif partagé pass-triage SECRET_LINE ; chaque valeur trouvée est masquée.
    """
    if not checks or any(status not in ICONS or (status != "PASS" and not why) for _, status, why in checks):
        raise ValueError("CONTROLE_SANS_STATUT_OU_MOTIF")
    if any(not (action and who and why) for action, who, why in pending):
        raise ValueError("SUITE_SANS_RESPONSABLE_OU_MOTIF")
    states = {status for _, status, _ in checks}
    published = publication == "PUBLISHED_DRAFT"
    # Un échec prime sur une preuve absente, qui prime sur le succès.
    if "FAIL" in states:
        icon, verdict = ICONS["FAIL"], "échec"
    elif "NOT_RUN" in states or not published:
        icon, verdict = ICONS["NOT_RUN"], "preuves incomplètes"
    else:
        icon, verdict = ICONS["PASS"], "vérifié"
    outcome = {"PUBLISHED_DRAFT": "publié sur la PR Draft",
               "AMBIGUOUS_REVIEW_REQUIRED": "publication non confirmée, à relire"}.get(publication, "non publié")
    lines = [f"{icon} {receipt['repository']} · {item} : {verdict}",
             f"Pourquoi : {_why(roadmap, item)}",
             # Le SHA vérifié reste dans le lien : illisible pour un humain (propriétaire, 24/12).
             f"Résultat : {outcome} · [PR {receipt['pr']}](https://github.com/{OWNER}/{receipt['repository']}"
             f"/pull/{receipt['pr']}/commits/{receipt['candidate_sha']})",
             "Vérifications :",
             *(f"{ICONS[status]} {name} : {status}" + (f" ({why})" if why else "") for name, status, why in checks),
             *(["Reste :"] if pending else ["Reste : rien"]),
             *(f"• {action} → {who} ({why})" for action, who, why in pending)]
    return secret.sub("[masqué]", "\n".join(lines))
