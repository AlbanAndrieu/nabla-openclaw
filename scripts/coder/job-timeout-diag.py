#!/usr/bin/env python3
"""Diagnostic en lecture seule d'un job coder en timeout, depuis la Workstation.

Le 23/12, il a fallu une vingtaine d'appels d'outils pour expliquer quatre timeouts
`security-audit-daily` (« last phase: model-call-started »). Ce script refait le même
recoupement en un appel et ne sort que quelques lignes :

- TrueNAS (Prometheus, LAN) : minutes sans métrique, charge maximale, OOM kills ;
- LiteLLM TrueNAS : dépense de la clé coder par modèle demandé et servi ;
- LiteLLM Workstation (spend logs, `docker exec`) : requêtes venues de TrueNAS, modèle
  réellement servi, plus long silence entre deux requêtes.

Aucun jeton, identifiant de requête ni contenu n'est affiché.
Exemple : python3 scripts/coder/job-timeout-diag.py --start "2026-12-22 21:30" --minutes 25
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
TRUENAS = os.environ.get("TRUENAS_HOST", "172.17.0.24")
PROM = os.environ.get("PROMETHEUS_URL", f"http://{TRUENAS}:9090")
NODE = f'instance="{TRUENAS}:9100"'
WS_CONTAINER = os.environ.get("LITELLM_WORKSTATION_CONTAINER", "litellm-litellm-1")
LOCAL_MODELS = ("ollama", "bonsai", "qwen")
# Exécuté dans le conteneur LiteLLM de la Workstation : la clé maître ne quitte pas le conteneur.
WS_SNIPPET = """
import json, os, sys, urllib.request
a, b, ip, day_after = sys.argv[1:5]
h = {"Authorization": "Bearer " + os.environ["LITELLM_MASTER_KEY"]}
u = f"http://localhost:4000/spend/logs?start_date={a[:10]}&end_date={day_after}&summarize=false"
rows = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=120))
out = []
for r in rows if isinstance(rows, list) else rows.get("data", []):
    st = str(r.get("startTime", ""))[:19].replace(" ", "T")
    if ip not in str(r.get("requester_ip_address")) or not (a <= st <= b):
        continue
    md = r.get("metadata") or {}
    out.append([st, str(r.get("endTime", ""))[:19].replace(" ", "T"), md.get("original_model_group") or r.get("model_group"),
                str(r.get("model")).split("/")[-1], r.get("status")])
print(json.dumps(out))
"""


def prom(path, **params):
    url = f"{PROM}/api/v1/{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=20) as resp:
        return json.load(resp)["data"]["result"]


def gaps(stamps, start, end, step=60):
    """Minutes sans échantillon entre start et end : TrueNAS trop chargé pour être scruté."""
    have = {int(t) // step for t in stamps}
    return [t for t in range(int(start), int(end) + 1, step) if t // step not in have]


def runs(points, step=60):
    """Regroupe des instants consécutifs en plages [début, fin]."""
    out = []
    for t in points:
        if out and t - out[-1][1] <= step:
            out[-1][1] = t
        else:
            out.append([t, t])
    return out


def silences(starts, ends, window_end):
    """Plus long intervalle sans requête, de la fin d'une requête au début de la suivante
    (ou à la fin de la fenêtre), en secondes, avec l'instant où il commence."""
    best = (0, None)
    for i, end in enumerate(ends):
        nxt = starts[i + 1] if i + 1 < len(starts) else window_end
        if nxt - end > best[0]:
            best = (nxt - end, end)
    return best


def verdicts(host, spend, ws, window):
    """Lignes de conclusion ; chaque ligne cite sa preuve. ws=None : Workstation non lue."""
    out = []
    if host["gap_minutes"] >= 5 or host["max_load"] >= 50 or host["oom"] > 0:
        out.append(f"TrueNAS saturé : {host['gap_minutes']} min sans métrique, charge max {host['max_load']:.0f}, "
                   f"{host['oom']:.0f} OOM kill(s) ; le Gateway et LiteLLM TrueNAS ont pu rester sans réponse")
    local = [r for r in ws or [] if any(k in str(r[3]).lower() for k in LOCAL_MODELS)]
    if local:
        groups = sorted({str(r[2]) for r in local})
        out.append(f"repli local : {len(local)} requête(s) de {', '.join(groups)} servies par {local[0][3]} "
                   "(plafond Workstation épuisé ou chaîne de repli) ; lent et sans valeur pour une passe")
    if ws == []:
        out.append("aucune requête de TrueNAS à la Workstation : l'appel n'a pas quitté le Gateway ou LiteLLM "
                   "TrueNAS (route hors relais, refus ou blocage ; journaux TrueNAS requis)")
    elif ws and window["silence"] >= 300:
        out.append(f"silence de {window['silence'] // 60} min après {window['silence_from']} sans requête à la "
                   "Workstation : appel bloqué avant le relais (Gateway ou LiteLLM TrueNAS)")
    if not spend:
        out.append("aucune dépense de la clé sur la fenêtre : aucun modèle n'a répondu")
    if ws and any(r[4] != "success" for r in ws):
        out.append(f"{sum(r[4] != 'success' for r in ws)} échec(s) côté Workstation")
    return out or ["rien d'anormal sur les sources lues ; regarder le journal du run sur le Gateway"]


def hhmm(ts):
    return dt.datetime.fromtimestamp(ts, PARIS).strftime("%H:%M")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--start", required=True, help="début du run, heure de Paris (AAAA-MM-JJ HH:MM)")
    ap.add_argument("--minutes", type=int, default=30, help="durée de la fenêtre (timeout du job)")
    ap.add_argument("--before", type=int, default=30, help="minutes lues avant le run pour la charge TrueNAS")
    ap.add_argument("--key-alias", default="openclaw-coder")
    args = ap.parse_args()
    start = dt.datetime.strptime(args.start, "%Y-%m-%d %H:%M").replace(tzinfo=PARIS)
    t0, t1 = start.timestamp(), start.timestamp() + 60 * args.minutes
    h0 = t0 - 60 * args.before

    load = prom("query_range", query=f"node_load1{{{NODE}}}", start=h0, end=t1, step=60)
    values = [(float(t), float(v)) for t, v in (load[0]["values"] if load else [])]
    missing = gaps([t for t, _ in values], h0, t1)
    oom = prom("query", query=f"sum(increase(node_vmstat_oom_kill{{{NODE}}}[{args.before + args.minutes}m]))", time=t1)
    host = {"gap_minutes": len(missing), "max_load": max((v for _, v in values), default=0.0),
            "oom": float(oom[0]["value"][1]) if oom else 0.0}
    spend = prom("query", time=t1, query=(f'sum by (requested_model, model) (increase(litellm_spend_metric_total'
                                          f'{{api_key_alias="{args.key_alias}"}}[{args.minutes}m])) > 0'))
    utc = lambda ts: dt.datetime.fromtimestamp(ts, dt.UTC).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        proc = subprocess.run(["docker", "exec", "-i", WS_CONTAINER, "python3", "-", utc(t0), utc(t1), TRUENAS,
                               utc(t1 + 86400)[:10]],
                              input=WS_SNIPPET, capture_output=True, text=True, timeout=180, check=True)
        ws = sorted(json.loads(proc.stdout))
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        ws = None
        print(f"Workstation : NOT_RUN ({type(exc).__name__})")
    to_ts = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=dt.UTC).timestamp()
    window = {"silence": 0, "silence_from": "-"}
    if ws:
        gap, since = silences([to_ts(r[0]) for r in ws], [to_ts(r[1]) for r in ws], t1)
        window = {"silence": int(gap), "silence_from": hhmm(since)}

    print(f"Fenêtre {args.start} + {args.minutes} min (Paris), charge lue depuis {hhmm(h0)}")
    print("TrueNAS : " + (", ".join(f"{hhmm(a)}-{hhmm(b)}" for a, b in runs(missing)) or "aucun trou")
          + f" sans métrique ; charge max {host['max_load']:.0f} ; OOM {host['oom']:.0f}")
    print("Clé " + args.key_alias + " : " + (", ".join(
        f"{r['metric'].get('requested_model')}→{r['metric'].get('model')} {float(r['value'][1]):.2f} USD"
        for r in spend) or "aucune dépense"))
    if ws is not None:
        served = {}
        for r in ws:
            served[(r[2], r[3])] = served.get((r[2], r[3]), 0) + 1
        print(f"Workstation : {len(ws)} requête(s) de TrueNAS" + (
            f", {hhmm(to_ts(ws[0][0]))}→{hhmm(to_ts(ws[-1][0]))} ; " + ", ".join(
                f"{g}→{m} ×{n}" for (g, m), n in sorted(served.items())) if ws else ""))
    for line in verdicts(host, spend, ws, window):
        print("→ " + line)


if __name__ == "__main__":
    main()
