#!/usr/bin/env python3
"""Score de confiance et d'efficacité des PR de l'agent coder, suivi dans le temps.

Tourne sur la Workstation (gh authentifié, ControlMaster TrueNAS ouvert), jamais dans la devbox :
1. liste les PR `openclaw/*` (devbox) et `openhands/*` des dépôts de l'agent, avec leur exécutant,
   pour comparer les deux avant la bascule SF-04 ;
2. lit dans les SpendLogs LiteLLM de TrueNAS (clé de l'exécutant : `KEYS`) le modèle réellement servi et
   le coût des 30 minutes qui précèdent la création de chaque PR (une passe dure 24 min au plus) ;
3. calcule deux scores sur 10 (grilles ci-dessous) et le coût par point d'efficacité ;
4. `--history F` : ajoute un relevé daté par PR (JSONL), pour suivre l'évolution ;
5. `--trend F` : écrit la tendance 7 j / 7 j précédents par modèle et par job (JSON) ;
6. `--apply-footer` : remplace ou ajoute, à la fin du corps de chaque PR, un bloc balisé
   `<!-- openclaw-scorecard -->` ; sans ce drapeau, rien n'est écrit sur GitHub.

`--langfuse F` est un mode à part : il exporte les passes publiées par la devbox (`passes.jsonl`)
vers le Langfuse du homelab, une trace par passe et un span par item, avec le coût des SpendLogs,
puis les scores : issue de chaque item, et notes des PR closes lues dans `--history`.

Lecture seule partout ailleurs. Aucun secret affiché : l'URL de base reste dans le conteneur et
passe par un tube, comme pour les autres lectures de SpendLogs.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPOS = ("nabla-compose", "fastapi-sample", "nabla-site-alban", "nabla-site-bababou", "nabla-yubikey")
OWNER = "AlbanAndrieu"
MARK = "<!-- openclaw-scorecard -->"
END = "<!-- /openclaw-scorecard -->"
WINDOW = timedelta(minutes=30)
# Alias LiteLLM de chaque exécutant : une PR n'est imputée qu'à la clé du sien.
KEYS = {"devbox": "openclaw-pass", "openhands": "openhands"}
FIELDS = "number,title,headRefName,createdAt,mergedAt,state,additions,deletions,statusCheckRollup,body,files"


def is_code(path: str) -> bool:
    return not (path.endswith((".md", ".txt")) or path.startswith("docs/") or path in ("AGENTS.md", "CLAUDE.md", "LICENSE"))


def is_test(path: str) -> bool:
    return bool(re.search(r"(^|/)tests?/|(^|/)test_|_test\.|\.test\.|\.spec\.|__tests__/", path))


def executor_of(head: str) -> str:
    """Exécutant de la passe, déduit de la branche : critère de qualification SF-04."""
    return "openhands" if head.startswith(("openhands/", "openclaw/openhands-")) else "devbox"


def job_of(repo: str, head: str) -> str:
    if head.startswith("openclaw/daily-"):
        return "fastapi-sample-daily-improvement"
    if head.startswith(("openclaw/roadmap-pass-", "openclaw/fix-pr-", "openhands/roadmap-pass-")):
        return f"{repo}-roadmap-pass"
    return "autre"


def ci_of(rollup: list[dict]) -> str:
    states = [(c.get("conclusion") or c.get("state") or "") for c in rollup or []]
    if not states:
        return "aucune"
    if any(s in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT") for s in states):
        return "rouge"
    return "en cours" if any(s in ("PENDING", "IN_PROGRESS", "QUEUED", "") for s in states) else "vert"


def score(pr: dict) -> dict:
    """Deux grilles sur 10, annoncées dans le pied de PR.

    Confiance (la PR est-elle sûre à fusionner ?) : fusionnée 4, CI verte 3, pas fermée sans fusion 1,
    pas reprise par Claude Code 1, diff relisible (< 600 lignes) 1.
    Efficacité (apporte-t-elle au homelab ?) : code 3, tests 2, feature ou fix dans le code 2,
    avance un item de roadmap 1, diff utile (> 20 lignes de code) 2 ; docs seules plafonnées à 3.
    """
    files = [f["path"] for f in pr.get("files") or []]
    code = any(is_code(f) for f in files)
    tests = any(is_test(f) for f in files)
    text = f"{pr['title']} {pr.get('body') or ''}"
    roadmap = any(re.search(r"(^|/)roadmap|openspec/", f, re.I) for f in files) or bool(
        re.search(r"\b(H\d{2}|W\d{2}|BB-\d{2}|F\d{2}|SF-?\d{2})\b", text))
    feat_fix = bool(re.match(r"(feat|fix)", pr["title"], re.I)) and code
    size = pr.get("additions", 0) + pr.get("deletions", 0)
    ci = ci_of(pr.get("statusCheckRollup"))
    merged = pr["state"] == "MERGED"
    takeover = "Claude Code" in (pr.get("body") or "").split(MARK)[0]
    confidence = 4 * merged + 3 * (ci == "vert") + (pr["state"] != "CLOSED") + (not takeover) + (0 < size < 600)
    efficiency = 3 * code + 2 * tests + 2 * feat_fix + roadmap + 2 * (code and size > 20)
    if files and not code:
        efficiency = min(efficiency, 3)
    return {"confidence": confidence, "efficiency": efficiency, "code": code, "tests": tests,
            "roadmap": roadmap, "docs_only": bool(files) and not code, "ci": ci, "takeover": takeover, "size": size}


def window_query(values: str) -> str:
    """Une requête SQL : modèles, requêtes, jetons et coût de chaque fenêtre (id, début, fin, clé)."""
    return (
        "with w(id, t0, t1, k) as (values " + values + ") "
        "select w.id, s.model_group, count(*), coalesce(sum(s.prompt_tokens),0), coalesce(sum(s.completion_tokens),0), "
        "round(coalesce(sum(s.spend),0)::numeric, 4) "
        "from w join \"LiteLLM_SpendLogs\" s on s.\"startTime\" between w.t0 and w.t1 "
        "join \"LiteLLM_VerificationToken\" v on v.token = s.api_key and v.key_alias = w.k "
        "group by 1, 2 order by 1, 3 desc;\n")


def spend_query(prs: list[dict]) -> str:
    """Fenêtre de chaque PR : les 30 minutes qui précèdent sa création, sur la clé de son exécutant."""
    return window_query(",".join(
        f"('{p['repo']}#{p['number']}', timestamptz '{p['createdAt']}' - interval '30 minutes', "
        f"timestamptz '{p['createdAt']}', '{KEYS[executor_of(p['headRefName'])]}')" for p in prs))


def read_spend(query: str, ssh: str = "truenas") -> dict:
    url = subprocess.run(["ssh", "-o", "BatchMode=yes", ssh, "sudo -n docker exec litellm sh -c 'printf \"%s\\n\" \"$DATABASE_URL\"'"],
                         capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, check=True).stdout
    out = subprocess.run(
        ["docker", "run", "--rm", "-i", "--network", "host", "postgres:18", "sh", "-c",
         'read -r U; psql "${U%%\\?*}" -X -q -A -F "|" -t -f -'],
        input=url + query, capture_output=True, text=True, timeout=300, check=True).stdout
    return parse_spend(out)


def parse_spend(out: str) -> dict:
    """Garde, par fenêtre, le modèle le plus appelé et additionne requêtes, jetons et coût."""
    spend: dict = {}
    for line in out.splitlines():
        parts = line.split("|")
        if len(parts) != 6:
            continue
        pr, model, req, pin, pout, usd = parts
        cur = spend.setdefault(pr, {"model": model, "requests": 0, "tokens_in": 0, "tokens_out": 0, "usd": 0.0})
        cur["requests"] += int(req)
        cur["tokens_in"] += int(pin)
        cur["tokens_out"] += int(pout)
        cur["usd"] = round(cur["usd"] + float(usd), 4)
    return spend


def footer(row: dict) -> str:
    cost = row.get("usd")
    per_point = f"{cost / row['efficiency']:.3f} USD" if cost and row["efficiency"] else "—"
    model = row.get("model") or "non mesuré (hors fenêtre SpendLogs)"
    return "\n".join([
        MARK,
        "### Score de l'agent (calculé, mis à jour automatiquement)",
        "",
        "| Confiance | Efficacité | Modèle servi | Requêtes | Jetons (entrée / sortie) | Coût | Coût par point d'efficacité |",
        "|---|---|---|---|---|---|---|",
        f"| {row['confidence']}/10 | {row['efficiency']}/10 | {model} | {row.get('requests', '—')} | "
        f"{row.get('tokens_in', '—')} / {row.get('tokens_out', '—')} | "
        f"{f'{cost:.2f} USD' if cost is not None else '—'} | {per_point} |",
        "",
        "Confiance : fusionnée 4, CI verte 3, non fermée 1, sans reprise humaine 1, diff < 600 lignes 1. "
        "Efficacité : code 3, tests 2, feature/fix dans le code 2, roadmap 1, diff de code > 20 lignes 2 ; "
        "docs seules plafonnées à 3. Modèle et coût : SpendLogs LiteLLM "
        f"(clé `{KEYS[row.get('executor', 'devbox')]}`), "
        "30 min avant la création de la PR.",
        END,
    ])


def with_footer(body: str, block: str) -> str:
    body = body or ""
    if MARK in body:
        head, _, tail = body.partition(MARK)
        tail = tail.partition(END)[2]
        return head.rstrip() + "\n\n" + block + tail
    return body.rstrip() + "\n\n" + block + "\n"


def trend(history: list[dict], now: datetime) -> dict:
    """Moyennes par modèle, job et exécutant : 7 derniers jours (PR créées) contre les 7 précédents."""
    def bucket(rows):
        out: dict = {}
        for r in rows:
            # Relevés antérieurs sans exécutant : seule la devbox produisait des PR.
            for key in (f"modèle:{r.get('model') or 'inconnu'}", f"job:{r['job']}",
                        f"exécutant:{r.get('executor', 'devbox')}", "tout"):
                b = out.setdefault(key, {"prs": 0, "confidence": 0.0, "efficiency": 0.0, "usd": 0.0, "costed": 0})
                b["prs"] += 1
                b["costed"] += r.get("usd") is not None
                b["confidence"] += r["confidence"]
                b["efficiency"] += r["efficiency"]
                b["usd"] += r.get("usd") or 0.0
        for b in out.values():
            for k in ("confidence", "efficiency"):
                b[k] = round(b[k] / b["prs"], 1)
            b["usd"] = round(b["usd"], 2)
        return out

    latest: dict = {}
    for r in history:  # dernier relevé de chaque PR
        latest[r["pr"]] = r
    rows = list(latest.values())
    cut, prev = now - timedelta(days=7), now - timedelta(days=14)
    when = lambda r: datetime.fromisoformat(r["created"].replace("Z", "+00:00"))  # noqa: E731
    return {"generated": now.isoformat(timespec="seconds"),
            "last7": bucket([r for r in rows if when(r) >= cut]),
            "prev7": bucket([r for r in rows if prev <= when(r) < cut])}


def trend_line(data: dict, key: str = "tout") -> str:
    """Ligne courte pour le rapport de passe : score moyen 7 j et écart avec les 7 j précédents."""
    cur, old = data.get("last7", {}).get(key), data.get("prev7", {}).get(key)
    if not cur:
        return "Tendance : aucune PR sur 7 j"
    delta = lambda k: f" ({cur[k] - old[k]:+.1f})" if old else ""  # noqa: E731
    return (f"Tendance 7 j ({key}) : {cur['prs']} PR, confiance {cur['confidence']}{delta('confidence')}, "
            f"efficacité {cur['efficiency']}{delta('efficiency')}, coût {cur['usd']} USD")


QUALIF_MIN_PRS = 5


def cost_per_pr(b: dict) -> str:
    """Coût moyen des seules PR mesurées : une PR sans SpendLogs ne compte pas pour gratuite."""
    n = b.get("costed", 0)
    return f"{b['usd'] / n:.2f} USD/PR ({n} mesurées)" if n else "coût non mesuré"


def qualification_line(data: dict) -> str:
    """Critère SF-04 (docs/recettes/sf-04.md) : OpenHands au moins égal à la devbox sur 7 j."""
    oh, dev = (data.get("last7", {}).get(f"exécutant:{x}") for x in ("openhands", "devbox"))
    if not oh or not dev:
        return "Qualification SF-04 : NOT_RUN (aucune PR OpenHands ou devbox sur 7 j)"
    gaps = [f"{oh['prs']}/{QUALIF_MIN_PRS} PR OpenHands"] if oh["prs"] < QUALIF_MIN_PRS else []
    gaps += [f"{k} {oh[k]} < {dev[k]}" for k in ("confidence", "efficiency") if oh[k] < dev[k]]
    verdict = "QUALIFIÉE" if not gaps else "non qualifiée (" + ", ".join(gaps) + ")"
    return (f"Qualification SF-04 : {verdict} ; openhands {oh['prs']} PR {oh['confidence']}/{oh['efficiency']} {cost_per_pr(oh)}, "
            f"devbox {dev['prs']} PR {dev['confidence']}/{dev['efficiency']} {cost_per_pr(dev)}")


def collect(since: str) -> list[dict]:
    prs, seen = [], set()
    for repo in REPOS:
        for prefix in ("openclaw/", "openhands/"):
            raw = subprocess.run(["gh", "pr", "list", "-R", f"{OWNER}/{repo}", "--state", "all", "--limit", "300",
                                  "--search", f"head:{prefix} created:>={since}", "--json", FIELDS],
                                 capture_output=True, text=True, timeout=180, check=True).stdout
            for p in json.loads(raw):
                # La recherche `head:` est approximative : garder le préfixe exact, sans doublon.
                if p["headRefName"].startswith(prefix) and (repo, p["number"]) not in seen:
                    seen.add((repo, p["number"]))
                    prs.append(p | {"repo": repo})
    return prs


LANGFUSE = ("172.17.0.24", 3000)  # homelab seulement : adresse fixe, ni proxy ni redirection
OTLP_PATH = "/api/public/otel/v1/traces"  # l'ancienne API d'ingestion refuse traces et spans en v4
SCORES_PATH = "/api/public/scores"
# Spec pass-tracing : une issue NOT_RUN n'est pas une note, elle n'a pas de score.
OUTCOME_SCORES = {"commit": 1.0, "recette": 0.5, "question": 0.5, "parqué": 0.0, "bloqué": 0.0}
SETTLED = 2 * 3600  # une passe relance `report` tant qu'elle travaille : n'exporter que son état final


def trace_id(p: dict) -> str:
    """Dérivé du PASS_ID ; `started` sépare deux passes du même jour parties du même HEAD."""
    return hashlib.sha256(f"{p['pass_id']}|{p['started']}".encode()).hexdigest()[:32]


def item_windows(p: dict) -> list[tuple[str, int, int, dict]]:
    """(identifiant de span, début, fin, item) ; une borne absente reprend celle de la passe."""
    out = []
    for n, item in enumerate(p["items"]):
        start = item.get("started") or p["started"]
        span = hashlib.sha256(f"{trace_id(p)}|{n}".encode()).hexdigest()[:16]
        out.append((span, start, max(start, item.get("ended") or p["ended"]), item))
    return out


def pass_spend_query(passes: list[dict]) -> str:
    return window_query(",".join(f"('{span}', to_timestamp({int(t0)}), to_timestamp({int(t1)}), '{KEYS['devbox']}')"
                                 for p in passes for span, t0, t1, item in item_windows(p) if item.get("routing") != "pass-routing/v1"))


def otlp(passes: list[dict], spend: dict | None) -> dict:
    """Charge OTLP/JSON : un span racine par passe, un enfant par item. `spend` None = coût NOT_RUN.

    Le coût reste en métadonnée : LiteLLM trace déjà chaque appel, un `cost_details` le compterait deux fois.
    """
    def attributes(values: dict) -> list[dict]:
        return [{"key": k, "value": {"arrayValue": {"values": [{"stringValue": x} for x in v]}} if isinstance(v, list)
                 else {"stringValue": str(v)}} for k, v in values.items() if v is not None]

    spans = []
    for p in passes:
        trace, root = trace_id(p), hashlib.sha256(trace_id(p).encode()).hexdigest()[:16]
        # Répété sur chaque span : Langfuse ne filtre de façon fiable que les attributs propagés.
        common = {"langfuse.trace.name": p["pass_id"], "langfuse.session.id": p["repo"],
                  "langfuse.trace.tags": ["pass", p["mode"]], "langfuse.observation.type": "span"}
        meta = "langfuse.observation.metadata."

        def span(ident, name, t0, t1, extra, parent=None):
            return {"traceId": trace, "spanId": ident, **({"parentSpanId": parent} if parent else {}), "name": name, "kind": 1,
                    "startTimeUnixNano": str(t0 * 10**9), "endTimeUnixNano": str(t1 * 10**9),
                    "attributes": attributes(common | extra)}

        spans.append(span(root, p["pass_id"], p["started"], max(p["started"], p["ended"]), {
            f"langfuse.trace.metadata.{k}": p.get(k) for k in ("pr", "gate", "head")}))
        for ident, t0, t1, item in item_windows(p):
            if item.get("routing") == "pass-routing/v1":
                # Metrics observed by the guarded worker; no devbox-key window attribution.
                cost = {k: item.get(k, "NOT_RUN") for k in ("cost", "tokens", "model_requested", "models_observed", "skills",
                                                            "routing", "lane", "type", "task", "duration_seconds", "functional_delivery")}
            else:
                cost = {"cost": "NOT_RUN"} if spend is None else spend.get(ident) or {"requests": 0, "usd": 0.0}
            spans.append(span(ident, item["prefix"], t0, t1, {
                meta + k: v for k, v in {"outcome": item["outcome"], "sha": item.get("sha"), **cost}.items()}, root))
    return {"resourceSpans": [{"resource": {"attributes": attributes({"service.name": "pass-triage"})},
                               "scopeSpans": [{"scope": {"name": "pr-scorecard"}, "spans": spans}]}]}


def redact(p: dict, secret: re.Pattern) -> dict:
    """Masque tout texte qui ressemble à un secret et signale son item, sans jamais l'afficher."""
    def clean(value, where):
        if isinstance(value, dict):
            return {k: clean(v, where) for k, v in value.items()}
        if isinstance(value, list):
            return [clean(v, where) for v in value]
        if isinstance(value, str) and secret.search(value):
            print(f"Langfuse : champ suspect expurgé, {where}")
            return "<expurgé>"
        return value

    name = "passe " + trace_id(p)[:12]
    return {**{k: clean(v, name) for k, v in p.items() if k != "items"},
            "items": [clean(item, f"{name}, item {n}") for n, item in enumerate(p["items"], 1)]}


def scores_of(passes: list[dict], history: list[dict]) -> list[dict]:
    """Issue de chaque item, puis notes de chaque PR close sur la trace de sa dernière passe.

    Une PR ouverte change encore de note : elle attend, puisqu'un score n'est envoyé qu'une fois.
    """
    def score(trace, name, value, key, **extra):
        ident = hashlib.sha256(f"score|{key}|{name}".encode()).hexdigest()[:32]
        return {"id": ident, "traceId": trace, "name": name, "value": value, "dataType": "NUMERIC", **extra}

    out = [score(trace_id(p), "outcome", OUTCOME_SCORES[item["outcome"]], span, observationId=span)
           for p in passes for span, _, _, item in item_windows(p) if item["outcome"] in OUTCOME_SCORES]
    # Functional delivery is separate from maintenance outcome. Do not reinterpret historical receipts.
    out += [score(trace_id(p), "functional_delivery", float(
                item.get("functional_delivery") is True and p.get("gate") == "PASS" and p.get("pr") is not None
                and item.get("lane") == "delivery" and item.get("type") == "CODE"), span, observationId=span)
            for p in passes for span, _, _, item in item_windows(p) if item.get("routing") == "pass-routing/v1"]
    notes = {row["pr"]: row for row in history}  # dernier relevé de chaque PR
    last = {f"{p['repo']}#{p['pr']}": p for p in sorted(passes, key=lambda p: p["started"]) if p.get("pr")}
    for pr, p in last.items():
        row = notes.get(pr)
        if not row or row["state"] == "OPEN":
            continue
        values = {k: row[k] for k in ("confidence", "efficiency")}
        if row.get("usd") and row["efficiency"]:
            values["usd_per_point"] = round(row["usd"] / row["efficiency"], 4)
        out += [score(trace_id(p), name, value, pr) for name, value in values.items()]
    return out


def secret_pattern() -> re.Pattern:
    """Motif partagé avec les garde-fous de publication de pass-triage."""
    spec = importlib.util.spec_from_file_location("pass_triage", Path(__file__).with_name("devbox-pass-triage.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SECRET_LINE


def post(path: str, payload: dict, public: str, secret: str, address: tuple[str, int] = LANGFUSE) -> None:
    """Un seul POST ; tout refus, même partiel, lève une erreur sans afficher la réponse."""
    connection = http.client.HTTPConnection(*address, timeout=30)
    try:
        connection.request("POST", path, body=json.dumps(payload).encode(), headers={
            "Content-Type": "application/json", "x-langfuse-ingestion-version": "4",
            "Authorization": "Basic " + base64.b64encode(f"{public}:{secret}".encode()).decode()})
        with connection.getresponse() as response:
            body = response.read(65_536)
            if response.status != 200:
                raise ValueError(f"HTTP_{response.status}")
        if int((json.loads(body or b"{}").get("partialSuccess") or {}).get("rejectedSpans") or 0):
            raise ValueError("SPANS_REFUSES")
    except http.client.HTTPException as error:
        raise ValueError("TRANSPORT_INCOMPLET") from error
    finally:
        connection.close()


def export_passes(path: Path, *, no_spend: bool = False, now: float | None = None, read=read_spend, send=post,
                  history: Path | None = None) -> int:
    """Exporter une fois chaque passe terminée ; le registre local rend l'export rejouable.

    Langfuse ne documente pas le renvoi d'un même span : les identifiants sont stables, mais
    c'est `<fichier>.exported` qui évite tout second envoi.
    """
    now = now or datetime.now(timezone.utc).timestamp()
    ledger = path.with_name(path.name + ".exported")
    done = set(ledger.read_text(encoding="utf-8").split()) if ledger.exists() else set()
    known, pattern = [], secret_pattern()
    for line in path.read_text(encoding="utf-8").splitlines():
        p = json.loads(line)
        if p.get("version") == 1 and p.get("pass_id") and type(p.get("started")) is int and type(p.get("ended")) is int \
                and p["ended"] <= now - SETTLED:
            known.append(redact(p, pattern))
    # Une passe déjà exportée peut encore recevoir la note de sa PR, connue à sa clôture.
    rows = history.read_text(encoding="utf-8").splitlines() if history and history.exists() else []
    scores = [s for s in scores_of(known, [json.loads(row) for row in rows if row.strip()]) if s["id"] not in done]
    todo = {trace_id(p): p for p in known if trace_id(p) not in done}
    if not todo and not scores:
        print("Langfuse : aucune passe terminée à exporter")
        return 0
    keys = [os.environ.get(f"LANGFUSE_PASS_{name}_KEY", "") for name in ("PUBLIC", "SECRET")]
    if not all(keys):
        print(f"Langfuse : NOT_RUN, clé d'ingestion absente ({len(todo)} passe(s) en attente)")
        return 3
    passes, spend = list(todo.values()), None
    if passes and not no_spend and any(item.get("routing") != "pass-routing/v1" for p in passes for item in p["items"]):
        try:
            spend = read(pass_spend_query(passes))
        except (OSError, subprocess.SubprocessError):
            print("Langfuse : SpendLogs illisibles, coût NOT_RUN")
    # Chaque envoi accepté est noté aussitôt : une coupure ne fait reprendre que le reste.
    steps = [(OTLP_PATH, otlp(passes, spend), list(todo))] if passes else []
    steps += [(SCORES_PATH, s, [s["id"]]) for s in scores]
    for path_, payload, idents in steps:
        try:
            send(path_, payload, *keys)
        except (OSError, ValueError) as error:
            print(f"Langfuse : FAIL sur {path_}, {error if isinstance(error, ValueError) else 'injoignable'} ; le reste n'est pas marqué exporté")
            return 1
        with ledger.open("a", encoding="utf-8") as f:
            f.write("".join(ident + "\n" for ident in idents))
    print(f"Langfuse : {len(passes)} passe(s) et {len(scores)} score(s) exportés")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--since", default=(datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d"))
    ap.add_argument("--history", type=Path, help="JSONL d'historique (ajout ; lecture seule avec --langfuse)")
    ap.add_argument("--trend", type=Path, help="JSON de tendance à écrire")
    ap.add_argument("--apply-footer", action="store_true", help="met à jour le pied de score de chaque PR")
    ap.add_argument("--no-spend", action="store_true", help="sans lecture des SpendLogs (hors Workstation)")
    ap.add_argument("--langfuse", type=Path, help="exporte les passes de ce passes.jsonl vers Langfuse, sans lire les PR")
    args = ap.parse_args()
    if args.langfuse:
        return export_passes(args.langfuse, no_spend=args.no_spend, history=args.history)
    now = datetime.now(timezone.utc)
    prs = collect(args.since)
    spend = {} if args.no_spend or not prs else read_spend(spend_query(prs))
    rows = []
    for p in prs:
        key = f"{p['repo']}#{p['number']}"
        row = {"at": now.isoformat(timespec="seconds"), "pr": key, "created": p["createdAt"], "state": p["state"],
               "job": job_of(p["repo"], p["headRefName"]), "executor": executor_of(p["headRefName"]),
               **score(p), **spend.get(key, {})}
        rows.append(row)
        if args.apply_footer:
            body = with_footer(p.get("body") or "", footer(row))
            if body != (p.get("body") or ""):
                # API REST : `gh pr edit` échoue sur la dépréciation des Projects (classic).
                subprocess.run(["gh", "api", "-X", "PATCH", f"repos/{OWNER}/{p['repo']}/pulls/{p['number']}",
                                "-F", "body=@-"], input=body, capture_output=True, text=True, timeout=60, check=True)
        print(f"{key:28} {row['job']:34} {row['executor']:9} conf {row['confidence']:>2} eff {row['efficiency']:>2} "
              f"{row.get('model') or '-':18} {row.get('usd', '-')}")
    history = []
    if args.history:
        args.history.parent.mkdir(parents=True, exist_ok=True)
        with args.history.open("a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        history = [json.loads(line) for line in args.history.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.trend:
        data = trend(history or rows, now)
        # Lignes prêtes pour le rapport de passe (pass-triage les affiche telles quelles, sans calcul).
        data["lines"] = {key: trend_line(data, key) for key in data["last7"]}
        data["lines"]["qualification"] = qualification_line(data)
        args.trend.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(trend_line(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
