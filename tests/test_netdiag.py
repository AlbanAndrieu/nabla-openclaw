"""netdiag.py: probes stay read-only and inside the homelab plan; the local model loop is bounded."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("netdiag", ROOT / "deploy/workstation/netdiag/netdiag.py")
netdiag = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(netdiag)


class Probes(unittest.TestCase):
    def test_hosts_are_plan_ipv4_only(self):
        for ok in ("172.17.0.1", "192.168.1.254", "127.0.0.1", "1.1.1.1"):
            self.assertEqual(netdiag.host(ok), ok)
        for bad in ("example.com", "10.0.0.1", "8.8.4.4", "172.17.1.1", "1.1.1.1; rm -rf /"):
            with self.assertRaises(netdiag.ToolError):
                netdiag.host(bad)

    def test_dns_query_validates_and_needs_an_answered_noerror(self):
        with self.assertRaises(netdiag.ToolError):
            netdiag.dns_query("bad name", "172.17.0.24")
        with self.assertRaises(netdiag.ToolError):
            netdiag.dns_query("example.com", "172.17.0.24", "ANY")
        servfail = {"rc": 0, "ok": True, "output": ";; ->>HEADER<<- opcode: QUERY, status: SERVFAIL"}
        with mock.patch.object(netdiag, "run", return_value=dict(servfail)) as run:
            self.assertFalse(netdiag.dns_query("example.com", "172.17.0.24")["ok"])
        self.assertEqual(run.call_args.args[0][-3:], ["@172.17.0.24", "example.com", "A"])

    def test_tcp_ports_are_allowlisted_and_unknown_probes_refused(self):
        self.assertIn("port must be", netdiag.call_tool("tcp_probe", {"target": "172.17.0.24", "port": 3306})["error"])
        self.assertIn("unknown probe", netdiag.call_tool("shell", {"cmd": "id"})["error"])
        self.assertFalse(netdiag.call_tool("ping", {"target": "example.com"})["ok"])

    def test_every_baseline_probe_is_a_declared_tool(self):
        declared = {tool["function"]["name"] for tool in netdiag.OLLAMA_TOOLS}
        self.assertEqual(declared, set(netdiag.TOOLS))
        self.assertTrue({name for name, _ in netdiag.BASELINE} <= declared)


class Verdict(unittest.TestCase):
    def healthy(self):
        facts = [{"probe": name, "args": args, "rc": 0, "ok": True, "output": ""} for name, args in netdiag.BASELINE]
        netdiag.fact(facts, "interfaces")["output"] = "lo UNKNOWN 127.0.0.1/8\neno1 UP 172.17.0.10/24"
        netdiag.fact(facts, "routes")["output"] = "default via 172.17.0.1 dev eno1 proto dhcp"
        return facts

    def test_healthy_network_has_no_failing_layer(self):
        self.assertEqual(netdiag.verdict(self.healthy()), "toutes les couches sondées passent")

    def test_first_failing_layer_wins_and_missing_probes_are_named(self):
        facts = self.healthy()
        for name in ("example.com", "openhands.int.albandrieu.com"):
            netdiag.fact(facts, "dns_query", name=name, server=netdiag.PIHOLE)["ok"] = False
        self.assertEqual(netdiag.verdict(facts), "première couche en échec : DNS Pi-hole (noms publics) "
                                                 "(puis : DNS Pi-hole (*.int))")
        self.assertIn("docker restart", netdiag.action(facts))
        self.assertIsNone(netdiag.action(self.healthy()))
        facts = [f for f in facts if f["probe"] != "routes"]
        self.assertIn("non sondé : route par défaut via le R7000", netdiag.verdict(facts))


class FakeOllama(BaseHTTPRequestHandler):
    requests: list[dict] = []

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.requests.append(body)
        if len(FakeOllama.requests) == 1:
            message = {"role": "assistant", "content": "",
                       "tool_calls": [{"function": {"name": "interfaces", "arguments": {}}}]}
        else:
            message = {"role": "assistant", "content": "Panne : DNS Pi-hole."}
        data = json.dumps({"message": message}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class Model(unittest.TestCase):
    def test_loop_runs_the_requested_probe_then_returns_the_answer(self):
        FakeOllama.requests = []
        server = HTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        fake = {"rc": 0, "ok": True, "output": "eno1 UP 172.17.0.10/24"}
        with mock.patch.dict(netdiag.TOOLS, {"interfaces": lambda: fake}), \
                contextlib.redirect_stderr(io.StringIO()):
            answer = netdiag.diagnose([], f"http://127.0.0.1:{server.server_port}", "qwen3:4b", 4, False, 10)
        self.assertEqual(answer, "Panne : DNS Pi-hole.")
        second = FakeOllama.requests[1]["messages"]
        self.assertEqual(second[-1]["role"], "tool")
        self.assertEqual(json.loads(second[-1]["content"]), fake)

    def test_ollama_must_be_local_and_facts_replay_without_probing(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            netdiag.main(["--ollama", "http://172.17.0.24:11434"])
        facts = [{"probe": "ping", "args": {"target": "172.17.0.1"}, "rc": 1, "ok": False, "output": ""}]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(facts, handle)
        self.addCleanup(Path(handle.name).unlink)
        out = io.StringIO()
        with mock.patch.object(netdiag, "collect", side_effect=AssertionError("probed")), \
                contextlib.redirect_stdout(out):
            self.assertEqual(netdiag.main(["--facts", handle.name, "--collect-only"]), 0)
        self.assertEqual(out.getvalue().splitlines()[:2], ["FAIL ping 172.17.0.1",
                         "Verdict : première couche en échec : R7000 joignable ; non sondé : adresse LAN 172.17.0.x, "
                         "route par défaut via le R7000, Freebox joignable, Internet par IP, DNS public direct, "
                         "Pi-hole joignable, DNS Pi-hole (noms publics), DNS Pi-hole (*.int), relais DNS du R7000"])


if __name__ == "__main__":
    unittest.main()
