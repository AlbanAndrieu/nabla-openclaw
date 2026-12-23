#!/usr/bin/env python3
"""Résumé en quelques lignes d'un journal `claude -p --output-format stream-json`.

Usage : pass-cost.py <journal.jsonl> [top=8]
Affiche tours, appels par outil, tokens, coût, sorties d'outil les plus lourdes, commandes
répétées, puis le compte rendu final de la passe. Outil d'analyse manuel : pass-gate.sh passe par OpenHands, dont le lanceur relève le coût.
"""
import collections
import json
import sys

path = sys.argv[1]
top = int(sys.argv[2]) if len(sys.argv) > 2 else 8
tools = collections.Counter()
cmds = collections.Counter()
calls = {}
heavy = []
turns = 0
ctx_max = 0
result = None
for line in open(path, encoding="utf-8", errors="replace"):
    try:
        ev = json.loads(line)
    except json.JSONDecodeError:
        continue
    kind = ev.get("type")
    if kind == "assistant":
        msg = ev.get("message", {})
        u = msg.get("usage") or {}
        ctx = sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens",
                                         "cache_creation_input_tokens"))
        ctx_max = max(ctx_max, ctx)
        turns += 1
        for block in msg.get("content", []):
            if block.get("type") == "tool_use":
                name = block.get("name", "?")
                tools[name] += 1
                arg = block.get("input", {})
                label = arg.get("command") or arg.get("file_path") or arg.get("pattern") or ""
                label = " ".join(str(label).split())[:110]
                calls[block.get("id")] = f"{name}: {label}"
                if name == "Bash":
                    cmds[label] += 1
    elif kind == "user":
        for block in ev.get("message", {}).get("content", []) or []:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                content = block.get("content")
                size = len(json.dumps(content, ensure_ascii=False)) if content else 0
                heavy.append((size, calls.get(block.get("tool_use_id"), "?")))
    elif kind == "result":
        result = ev

print(f"TOURS={turns} APPELS={sum(tools.values())} CONTEXTE_MAX={ctx_max}")
if result:
    u = result.get("usage") or {}
    print("RESULTAT={} DUREE={}s COUT=${} TOKENS in={} cache_read={} cache_write={} out={}".format(
        result.get("subtype"), round(result.get("duration_ms", 0) / 1000),
        round(result.get("total_cost_usd", 0), 2), u.get("input_tokens"),
        u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens"),
        u.get("output_tokens")))
else:
    print("RESULTAT=EN_COURS")
print("OUTILS " + " ".join(f"{k}={v}" for k, v in tools.most_common()))
print("SORTIES_LOURDES (caractères) :")
for size, label in sorted(heavy, reverse=True)[:top]:
    print(f"  {size:>7}  {label}")
rep = [(n, c) for c, n in cmds.items() if n > 1]
if rep:
    print("COMMANDES_REPETEES :")
    for n, c in sorted(rep, reverse=True)[:top]:
        print(f"  x{n}  {c}")
if result and result.get("result"):
    print("COMPTE_RENDU :")
    print(result["result"])
