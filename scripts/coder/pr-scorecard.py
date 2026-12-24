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

Lecture seule partout ailleurs. Aucun secret affiché : l'URL de base reste dans le conteneur et
passe par un tube, comme pour les autres lectures de SpendLogs.
"""

from __future__ import annotations

import argparse
import json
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


def spend_query(prs: list[dict]) -> str:
    """Une requête SQL : modèle majoritaire, requêtes, jetons et coût de la fenêtre de chaque PR."""
    values = ",".join(f"('{p['repo']}#{p['number']}', timestamptz '{p['createdAt']}', '{KEYS[executor_of(p['headRefName'])]}')"
                      for p in prs)
    return (
        "with w(pr, t, k) as (values " + values + ") "
        "select w.pr, s.model_group, count(*), coalesce(sum(s.prompt_tokens),0), coalesce(sum(s.completion_tokens),0), "
        "round(coalesce(sum(s.spend),0)::numeric, 4) "
        "from w join \"LiteLLM_SpendLogs\" s on s.\"startTime\" between w.t - interval '30 minutes' and w.t "
        "join \"LiteLLM_VerificationToken\" v on v.token = s.api_key and v.key_alias = w.k "
        "group by 1, 2 order by 1, 3 desc;\n")


def read_spend(prs: list[dict], ssh: str = "truenas") -> dict:
    if not prs:
        return {}
    url = subprocess.run(["ssh", "-o", "BatchMode=yes", ssh, "sudo -n docker exec litellm sh -c 'printf \"%s\\n\" \"$DATABASE_URL\"'"],
                         capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, check=True).stdout
    out = subprocess.run(
        ["docker", "run", "--rm", "-i", "--network", "host", "postgres:18", "sh", "-c",
         'read -r U; psql "${U%%\\?*}" -X -q -A -F "|" -t -f -'],
        input=url + spend_query(prs), capture_output=True, text=True, timeout=300, check=True).stdout
    return parse_spend(out)


def parse_spend(out: str) -> dict:
    """Garde, par PR, le modèle le plus appelé et additionne requêtes, jetons et coût."""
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--since", default=(datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d"))
    ap.add_argument("--history", type=Path, help="JSONL d'historique (ajout)")
    ap.add_argument("--trend", type=Path, help="JSON de tendance à écrire")
    ap.add_argument("--apply-footer", action="store_true", help="met à jour le pied de score de chaque PR")
    ap.add_argument("--no-spend", action="store_true", help="sans lecture des SpendLogs (hors Workstation)")
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    prs = collect(args.since)
    spend = {} if args.no_spend else read_spend(prs)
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
