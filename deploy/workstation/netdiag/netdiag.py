#!/usr/bin/env python3
"""Offline network diagnosis on the workstation: read-only probes, then a local Ollama model.

Built for the day the LAN, the DNS or a router fails: no DNS lookup of its own, no package
download, no TrueNAS, LiteLLM or cloud dependency. The model (Ollama on 127.0.0.1, on the
workstation GPU) can only call the probes below, with arguments checked against the homelab
plan; it proposes fixes and never applies them.

  netdiag.py                   baseline probes, then the model diagnosis
  netdiag.py --collect-only    baseline only (Ollama or the GPU may be down too)
  netdiag.py --save FILE       also write the probe results as JSON
  netdiag.py --facts FILE      diagnose saved results instead of probing
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

# Homelab plan (nabla-compose docs/dns-ingress-ownership.md): Freebox router -> R7000 router of
# the LAN (double NAT, DHCP .2-.254) -> Pi-hole on TrueNAS for *.int; public resolvers as control.
GATEWAY, PIHOLE, FREEBOX = "172.17.0.1", "172.17.0.24", "192.168.1.254"
PUBLIC = ("1.1.1.1", "9.9.9.9", "8.8.8.8")
NETWORKS = tuple(ipaddress.ip_network(n) for n in ("172.17.0.0/24", "192.168.1.0/24", "127.0.0.0/8"))
PORTS = {22, 53, 80, 443, 4000, 6443, 8080, 9922, 11434, 50000}
RECORD_TYPES = {"A", "AAAA", "CNAME", "MX", "NS", "PTR", "SOA", "TXT"}
NAME = re.compile(r"^(?=.{1,253}\.?$)(?:[a-z0-9_](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.?$")
OUTPUT_LIMIT = 3000
RESOLV_FILES = ("/etc/resolv.conf", "/run/systemd/resolve/resolv.conf", "/host/resolve/resolv.conf")

SYSTEM = f"""Tu diagnostiques le réseau d'un homelab depuis la workstation.
Topologie : Freebox {FREEBOX} (routeur, LAN 192.168.1.0/24) -> Netgear R7000 {GATEWAY} (routeur du LAN
172.17.0.0/24, double NAT, DHCP .2-.254, relais DNS vers Pi-hole puis la Freebox : sans Pi-hole, les noms
publics passent encore, pas *.int) -> TrueNAS {PIHOLE} (SSH `ssh truenas`, port 9922) qui porte en conteneurs
Docker Pi-hole (seul résolveur de *.int.albandrieu.com), Traefik :443 et LiteLLM :4000. {PIHOLE} injoignable
= TrueNAS entier arrêté ou déconnecté (écran/console du NAS, câble), pas un service ; joignable mais DNS muet =
conteneur Pi-hole (`ssh truenas sudo docker ps`, `sudo docker restart pihole`). Workstation en secours DNS :
`resolvectl dns <interface> {GATEWAY} {PUBLIC[0]}`. Résolveurs publics de contrôle : {", ".join(PUBLIC)}.
Le verdict par couche et l'action fournis sont calculés par des règles sur les sondes : ils font foi, ne les
contredis pas et n'invente aucune commande hors de cette topologie. Si toutes les couches
passent, réponds en une phrase que le réseau fonctionne, sans inventer de panne. Sinon, pars de la première
couche en échec, appelle une sonde si un fait manque, et réponds en français, court : 1) panne et couche,
2) preuves (sonde -> résultat), 3) commandes de correction à lancer par l'opérateur, 4) ce qui reste UNVERIFIED.
Tu ne peux rien modifier. N'invente aucun résultat."""


class ToolError(ValueError):
    pass


def run(cmd: list[str], timeout: float = 15) -> dict:
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out, rc = (done.stdout + done.stderr).strip(), done.returncode
    except FileNotFoundError:
        out, rc = f"{cmd[0]}: not installed", 127
    except subprocess.TimeoutExpired:
        out, rc = f"timeout after {timeout:.0f}s", 124
    return {"rc": rc, "ok": rc == 0, "output": out[-OUTPUT_LIMIT:]}


def host(value: object) -> str:
    try:
        address = ipaddress.ip_address(str(value))
    except ValueError:
        raise ToolError("host must be an IPv4 address: probes never depend on DNS") from None
    if str(address) not in PUBLIC and not any(address in net for net in NETWORKS):
        raise ToolError("host outside the homelab plan and the public control resolvers")
    return str(address)


def interfaces() -> dict:
    return run(["ip", "-brief", "address"])


def routes() -> dict:
    return run(["ip", "route", "show"])


def neighbors() -> dict:
    return run(["ip", "neigh", "show"])


def resolver_config() -> dict:
    files = {path: Path(path).read_text(encoding="utf-8", errors="replace")[-OUTPUT_LIMIT:]
             for path in RESOLV_FILES if Path(path).is_file()}
    return {"rc": 0 if files else 1, "ok": bool(files), "output": json.dumps(files, ensure_ascii=False)}


def ping(target: str) -> dict:
    return run(["ping", "-n", "-c", "3", "-W", "2", host(target)])


def trace(target: str) -> dict:
    return run(["tracepath", "-n", "-m", "12", host(target)], timeout=40)


def dns_query(name: str, server: str, record_type: str = "A") -> dict:
    name, record_type = str(name).lower(), str(record_type).upper()
    if not NAME.match(name):
        raise ToolError("name must be a DNS name")
    if record_type not in RECORD_TYPES:
        raise ToolError(f"record_type must be one of {sorted(RECORD_TYPES)}")
    result = run(["dig", "+time=2", "+tries=1", "+noall", "+comments", "+answer",
                  f"@{host(server)}", name, record_type])
    # dig exits 0 on SERVFAIL/NXDOMAIN: only an answered NOERROR counts as a working resolver.
    result["ok"] = result["ok"] and "status: NOERROR" in result["output"] and "ANSWER: 0" not in result["output"]
    return result


def tcp_probe(target: str, port: int) -> dict:
    if int(port) not in PORTS:
        raise ToolError(f"port must be one of {sorted(PORTS)}")
    try:
        with socket.create_connection((host(target), int(port)), timeout=3):
            return {"rc": 0, "ok": True, "output": "connected"}
    except OSError as exc:
        return {"rc": 1, "ok": False, "output": f"{type(exc).__name__}: {exc}"}


TOOLS = {"interfaces": interfaces, "routes": routes, "neighbors": neighbors, "resolver_config": resolver_config,
         "ping": ping, "trace": trace, "dns_query": dns_query, "tcp_probe": tcp_probe}
SPECS = [
    ("interfaces", "Adresses et état des interfaces (ip -brief address).", {}),
    ("routes", "Table de routage (ip route).", {}),
    ("neighbors", "Table ARP (ip neigh) : passerelle joignable au niveau 2 ?", {}),
    ("resolver_config", "resolv.conf et serveurs DNS de systemd-resolved.", {}),
    ("ping", "3 pings ICMP vers une IPv4 du plan.", {"target": "IPv4"}),
    ("trace", "tracepath vers une IPv4 du plan.", {"target": "IPv4"}),
    ("dns_query", "Requête dig vers un serveur DNS donné.",
     {"name": "nom DNS", "server": "IPv4 du résolveur", "record_type": "A, AAAA, PTR..."}),
    ("tcp_probe", "Connexion TCP vers IPv4:port.", {"target": "IPv4", "port": "22, 53, 80, 443, 4000..."}),
]
OLLAMA_TOOLS = [{"type": "function", "function": {
    "name": name, "description": description,
    "parameters": {"type": "object",
                   "properties": {k: {"type": "integer" if k == "port" else "string", "description": v}
                                  for k, v in params.items()},
                   "required": [k for k in params if k != "record_type"]}}}
    for name, description, params in SPECS]

BASELINE = [
    ("interfaces", {}), ("routes", {}), ("resolver_config", {}), ("neighbors", {}),
    ("ping", {"target": GATEWAY}), ("ping", {"target": PIHOLE}), ("ping", {"target": FREEBOX}),
    ("ping", {"target": PUBLIC[0]}), ("tcp_probe", {"target": PUBLIC[0], "port": 443}),
    ("dns_query", {"name": "example.com", "server": PIHOLE}),
    ("dns_query", {"name": "openhands.int.albandrieu.com", "server": PIHOLE}),
    ("dns_query", {"name": "example.com", "server": GATEWAY}),
    ("dns_query", {"name": "example.com", "server": PUBLIC[0]}),
    ("tcp_probe", {"target": PIHOLE, "port": 443}),
]


def call_tool(name: str, args: dict) -> dict:
    if name not in TOOLS:
        return {"ok": False, "error": f"unknown probe {name!r}"}
    try:
        return TOOLS[name](**(args or {}))
    except (ToolError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def fact(facts: list[dict], probe: str, **args: object) -> dict | None:
    return next((f for f in facts if f.get("probe") == probe
                 and all(str(f.get("args", {}).get(k)) == str(v) for k, v in args.items())), None)


def passed(facts: list[dict], probe: str, **args: object) -> bool | None:
    found = fact(facts, probe, **args)
    return None if found is None else bool(found.get("ok"))


def either(*states: bool | None) -> bool | None:
    return True if True in states else False if False in states else None


def lan_address(facts: list[dict]) -> bool | None:
    found = fact(facts, "interfaces")
    return None if found is None else bool(re.search(r"\bUP\b.*\b172\.17\.0\.\d+/", found.get("output", "")))


def default_route(facts: list[dict]) -> bool | None:
    found = fact(facts, "routes")
    return None if found is None else f"default via {GATEWAY}" in found.get("output", "")


# Layers in dependency order: the first failing one is the verdict (None = probe not run),
# with the operator action of that layer (the local model only comments on it).
LAYERS = [
    ("adresse LAN 172.17.0.x", lan_address,
     "lien de la workstation : `ip link`, `nmcli device status`, câble/port du R7000, bail DHCP ou IP fixe"),
    ("route par défaut via le R7000", default_route,
     f"`sudo ip route replace default via {GATEWAY}` (temporaire), puis la connexion NetworkManager"),
    ("R7000 joignable", lambda f: passed(f, "ping", target=GATEWAY),
     "R7000 éteint ou figé : voyants, redémarrage du routeur, câble workstation-R7000"),
    ("Freebox joignable", lambda f: passed(f, "ping", target=FREEBOX),
     "lien WAN R7000-Freebox : câble, Freebox en mode routeur, bail fixe du R7000 192.168.1.117"),
    ("Internet par IP", lambda f: either(passed(f, "ping", target=PUBLIC[0]),
                                         passed(f, "tcp_probe", target=PUBLIC[0], port=443)),
     "Freebox sans Internet : état de la ligne sur son écran, redémarrage de la Freebox, incident opérateur"),
    ("DNS public direct", lambda f: passed(f, "dns_query", name="example.com", server=PUBLIC[0]),
     "port 53 sortant filtré : essayer `dig @9.9.9.9 example.com`, sinon le DoH du navigateur"),
    ("Pi-hole joignable", lambda f: passed(f, "ping", target=PIHOLE),
     f"TrueNAS entier injoignable (Pi-hole, Traefik, LiteLLM) : écran/console, alimentation, câble ; "
     f"DNS de secours : `resolvectl dns <interface> {GATEWAY} {PUBLIC[0]}`"),
    ("DNS Pi-hole (noms publics)", lambda f: passed(f, "dns_query", name="example.com", server=PIHOLE),
     "conteneur Pi-hole : `ssh truenas 'sudo docker ps -a | grep -i pihole'`, puis `sudo docker restart <conteneur>`"),
    ("DNS Pi-hole (*.int)", lambda f: passed(f, "dns_query", name="openhands.int.albandrieu.com", server=PIHOLE),
     "enregistrements locaux absents : `ssh truenas 'sudo docker logs --tail 50 pihole-dns-sync'` (labels Traefik)"),
    ("relais DNS du R7000", lambda f: passed(f, "dns_query", name="example.com", server=GATEWAY),
     f"réglage DNS du R7000 (Internet Setup) : Pi-hole {PIHOLE} puis Freebox {FREEBOX}"),
]


def verdict(facts: list[dict]) -> str:
    states = [(label, check(facts)) for label, check, _ in LAYERS]
    failed = [label for label, state in states if state is False]
    unknown = [label for label, state in states if state is None]
    text = f"première couche en échec : {failed[0]}" if failed else "toutes les couches sondées passent"
    if len(failed) > 1:
        text += f" (puis : {', '.join(failed[1:])})"
    return text + (f" ; non sondé : {', '.join(unknown)}" if unknown else "")


def action(facts: list[dict]) -> str | None:
    return next((hint for _, check, hint in LAYERS if check(facts) is False), None)


def collect() -> list[dict]:
    return [{"probe": name, "args": args, **call_tool(name, args)} for name, args in BASELINE]


def summary(facts: list[dict]) -> str:
    return "\n".join(f"{'OK  ' if f.get('ok') else 'FAIL'} {f['probe']} "
                     f"{' '.join(str(v) for v in f['args'].values())}".rstrip() for f in facts)


def chat(base_url: str, payload: dict, timeout: float) -> dict:
    request = urllib.request.Request(f"{base_url}/api/chat", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)["message"]


def diagnose(facts: list[dict], base_url: str, model: str, steps: int, think: bool, timeout: float,
             live: bool = True) -> str:
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Verdict par couche : {verdict(facts)}.\n"
                 f"Action des règles : {action(facts) or 'aucune'}.\nRésultats des sondes (JSON) :\n"
                 + json.dumps(facts, ensure_ascii=False)[:24000]}]
    for _ in range(steps):
        # Replayed results: no live probe, it would mix today's network into a past incident.
        message = chat(base_url, {"model": model, "messages": messages, "tools": OLLAMA_TOOLS if live else [],
                                  "stream": False,
                                  "think": think, "options": {"temperature": 0.2}}, timeout)
        messages.append(message)
        calls = message.get("tool_calls") or []
        if not calls:
            # qwen3 can leak its reasoning into content even with think=false.
            return message.get("content", "").split("</think>")[-1].strip()
        for call in calls:
            function = call.get("function", {})
            args = function.get("arguments") or {}
            if isinstance(args, str):
                args = json.loads(args or "{}")
            result = call_tool(function.get("name", ""), args)
            print(f"probe {function.get('name')} {json.dumps(args)} -> {'OK' if result.get('ok') else 'FAIL'}",
                  file=sys.stderr)
            messages.append({"role": "tool", "tool_name": function.get("name", ""),
                             "content": json.dumps(result, ensure_ascii=False)})
    return "UNVERIFIED: le modèle n'a pas conclu dans la limite de sondes ; voir les résultats ci-dessus."


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--collect-only", action="store_true")
    parser.add_argument("--facts", help="diagnose saved probe results (JSON) instead of probing")
    parser.add_argument("--save", help="write the probe results as JSON")
    parser.add_argument("--model", default=os.environ.get("NETDIAG_MODEL", "qwen3:4b"))
    parser.add_argument("--ollama", default=os.environ.get("NETDIAG_OLLAMA", "http://127.0.0.1:11434"))
    parser.add_argument("--steps", type=int, default=8, help="model turns, extra probes included")
    # On by default: without it qwen3:4b invented failures on a healthy network (07/12).
    parser.add_argument("--think", action=argparse.BooleanOptionalAction, default=True,
                        help="let the model reason first (--no-think for models without thinking)")
    parser.add_argument("--timeout", type=float, default=300.0)
    args = parser.parse_args(argv)
    if urllib.parse.urlsplit(args.ollama).hostname not in ("127.0.0.1", "localhost", "::1"):
        parser.error("--ollama must stay on this host: the diagnosis may not depend on the network")
    facts = json.loads(Path(args.facts).read_text(encoding="utf-8")) if args.facts else collect()
    if args.save:
        Path(args.save).write_text(json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(summary(facts))
    print(f"Verdict : {verdict(facts)}")
    if action(facts):
        print(f"Action : {action(facts)}")
    if args.collect_only:
        return 0
    try:
        print("\nAvis du modèle local (non vérifié) :\n" + diagnose(facts, args.ollama, args.model, args.steps, args.think, args.timeout,
                               live=not args.facts))
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as exc:
        print(f"\nUNVERIFIED: modèle local indisponible ({exc}) ; diagnostic à faire à partir des sondes.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
