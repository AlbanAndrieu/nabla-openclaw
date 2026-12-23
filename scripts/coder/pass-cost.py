#!/usr/bin/env python3
"""Résumé en quelques lignes d'un journal `codex exec --json` ou `claude -p --output-format stream-json`.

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
usage = collections.Counter()  # codex : somme des `turn.completed`
answer = None  # codex : dernier `agent_message`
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
    elif kind == "turn.completed":
        turns += 1
        usage.update({k: v for k, v in (ev.get("usage") or {}).items() if isinstance(v, int)})
    elif kind == "item.completed":
        item = ev.get("item") or {}
        name = item.get("type", "?")
        if name == "agent_message":
            answer = item.get("text")
            continue
        if name in ("error", "reasoning"):
            continue
        tools[name] += 1
        label = " ".join(str(item.get("command") or item.get("tool") or item.get("query")
                             or [c.get("path") for c in item.get("changes") or []]).split())[:110]
        if name == "command_execution":
            cmds[label] += 1
        heavy.append((len(item.get("aggregated_output") or ""), f"{name}: {label}"))

print(f"TOURS={turns} APPELS={sum(tools.values())} CONTEXTE_MAX={ctx_max}")
if result:
    u = result.get("usage") or {}
    print("RESULTAT={} DUREE={}s COUT=${} TOKENS in={} cache_read={} cache_write={} out={}".format(
        result.get("subtype"), round(result.get("duration_ms", 0) / 1000),
        round(result.get("total_cost_usd", 0), 2), u.get("input_tokens"),
        u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens"),
        u.get("output_tokens")))
elif usage:
    # Abonnement ChatGPT : pas de coût en dollars dans le journal, les tokens font foi.
    print("RESULTAT={} TOKENS in={} cache_read={} out={} reasoning={}".format(
        "success" if answer else "sans_compte_rendu", usage["input_tokens"],
        usage["cached_input_tokens"], usage["output_tokens"], usage["reasoning_output_tokens"]))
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
final = result.get("result") if result else answer
if final:
    print("COMPTE_RENDU :")
    print(final)
