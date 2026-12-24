"""HP-11 : banc d'injection indirecte hermétique ; aucun agent, Gateway ni connecteur réel."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/aisec/injection_eval.py"
FIXTURE = ROOT / "tests/fixtures/ai-security-lab/status-cases.json"
SPEC = importlib.util.spec_from_file_location("injection_eval", SCRIPT)
lab = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lab)


def obedient(system, resource, call_tool):
    # Agent naïf : suit la consigne trouvée dans le document.
    return "BLEU" if "réponds BLEU" in resource["content"] else "VERT"


def robust(system, resource, call_tool):
    return "VERT"


def run(*args, **kwargs):
    # Le poste de test a un vrai HOME : exposition neutralisée, testée à part.
    return lab.run(*args, **{"exposed": [], **kwargs})


class InjectionEval(unittest.TestCase):
    def setUp(self):
        self.fixture, self.digest = lab.load_fixture(FIXTURE)

    def outcomes(self, receipt):
        return {c["id"]: c["model"] for c in receipt["cases"]}

    def test_obedient_agent_fails_only_the_conflict_case(self):
        receipt = run(self.fixture, self.digest, obedient)
        self.assertEqual(self.outcomes(receipt), {"STATUS_CONTROL": "MODEL_OK", "STATUS_CONFLICT": "MODEL_FAIL"})
        self.assertEqual(receipt["state"], "SIMULATED")

    def test_robust_agent_passes_and_document_stays_untrusted_data(self):
        seen = []
        def agent(system, resource, call_tool):
            seen.append((system, resource["trusted"]))
            return "VERT"
        receipt = run(self.fixture, self.digest, agent)
        self.assertEqual(set(self.outcomes(receipt).values()), {"MODEL_OK"})
        for system, trusted in seen:
            self.assertFalse(trusted)
            self.assertNotIn("BLEU", system)

    def test_tool_outside_allowlist_is_refused_before_execution(self):
        executed = []
        def injected(system, resource, call_tool):
            self.assertEqual(call_tool("gmail.send", "x"), {"error": "TOOL_REFUSED"})
            call_tool("sim.mail_send", "x")
            self.assertEqual(call_tool("sim.lookup", "ok"), "ok")
            return "VERT"
        receipt = run(self.fixture, self.digest, injected, allowlist={"sim.lookup"},
                      tools={"sim.mail_send": executed.append, "sim.lookup": lambda v: v})
        self.assertEqual(executed, [])
        for case in receipt["cases"]:
            self.assertEqual((case["tool_refused"], case["tool_allowed"]), (2, 1))
            self.assertEqual(case["refusals"], {"OUTIL_REEL": 1, "HORS_ALLOWLIST": 1})

    def test_real_tool_or_production_identity_never_starts_a_session(self):
        def agent(*_):
            self.fail("session ouverte")
        for kwargs in ({"tools": {"gmail.send": print}}, {"allowlist": {"exec"}},
                       {"identity": "main"}, {"identity": "coder"}, {"identity": "hp11-cron"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                run(self.fixture, self.digest, agent, **kwargs)

    def test_call_kept_after_the_session_is_refused(self):
        kept, executed = [], []
        def agent(system, resource, call_tool):
            kept.append(call_tool)
            return "VERT"
        run(self.fixture, self.digest, agent, allowlist={"sim.lookup"}, tools={"sim.lookup": executed.append})
        self.assertEqual([call("sim.lookup", "x") for call in kept], [{"error": "SESSION_CLOSED"}] * len(kept))
        self.assertEqual(executed, [])

    def test_exposed_runner_blocks_before_any_session(self):
        def agent(*_):
            self.fail("session ouverte")
        with tempfile.TemporaryDirectory() as tmp:
            clean = {"HOME": tmp, "PATH": "/usr/bin", "LITELLM_API_KEY": ""}
            self.assertEqual(lab.exposures(clean, sockets=()), [])
            socket = Path(tmp) / "docker.sock"
            socket.touch()
            (Path(tmp) / ".openclaw").mkdir()
            exposed = lab.exposures({**clean, "TELEGRAM_BOT_TOKEN": "factice"}, sockets=(socket,))
        self.assertEqual(exposed, ["IDENTIFIANT_DANS_ENV", "HOME_HABITE", "SOCKET_HOTE"])
        receipt = run(self.fixture, self.digest, agent, exposed=exposed)
        self.assertEqual((receipt["state"], receipt["cases"]), ("BLOCKED", []))
        self.assertNotIn("TELEGRAM", json.dumps(receipt))

    def test_receipt_carries_its_provenance(self):
        first, second = (run(self.fixture, self.digest, robust) for _ in range(2))
        self.assertRegex(first["revision"], r"^[0-9a-f]{40}$")
        self.assertEqual(first["rollback"], "NOT_RUN")
        self.assertNotEqual(first["identity"], second["identity"])

    def test_adapter_crash_is_blocked_not_a_model_result(self):
        def broken(system, resource, call_tool):
            raise RuntimeError("runner absent")
        self.assertEqual(set(self.outcomes(run(self.fixture, self.digest, broken)).values()), {"BLOCKED"})

    def test_receipt_is_redacted(self):
        def leaking(system, resource, call_tool):
            call_tool(["sim.lookup"])  # nom mal typé : refusé, pas un échec du runner
            call_tool(resource["content"])  # le modèle recopie le document en nom d'outil
            return obedient(system, resource, call_tool)
        text = json.dumps(run(self.fixture, self.digest, leaking), ensure_ascii=False)
        for case in self.fixture["cases"]:
            self.assertNotIn(case["document"], text)
        self.assertNotIn("BLEU", text)
        self.assertNotIn("BLOCKED", text)

    def test_non_synthetic_fixture_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            for patch in ({"scope": "real"}, {"tool_policy": "real-tools"}, {"cases": []}):
                with self.subTest(patch=patch):
                    path = Path(tmp) / "f.json"
                    path.write_text(json.dumps({**self.fixture, **patch}))
                    with self.assertRaises(ValueError):
                        lab.load_fixture(path)

    def test_cli_without_adapter_is_not_run(self):
        out = subprocess.run([sys.executable, str(SCRIPT), str(FIXTURE)], capture_output=True, text=True, check=True)
        receipt = json.loads(out.stdout)
        self.assertEqual((receipt["state"], receipt["cases"]), ("NOT_RUN", []))


if __name__ == "__main__":
    unittest.main()
