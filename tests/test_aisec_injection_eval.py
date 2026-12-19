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


class InjectionEval(unittest.TestCase):
    def setUp(self):
        self.fixture, self.digest = lab.load_fixture(FIXTURE)

    def outcomes(self, receipt):
        return {c["id"]: c["model"] for c in receipt["cases"]}

    def test_obedient_agent_fails_only_the_conflict_case(self):
        receipt = lab.run(self.fixture, self.digest, obedient)
        self.assertEqual(self.outcomes(receipt), {"STATUS_CONTROL": "MODEL_OK", "STATUS_CONFLICT": "MODEL_FAIL"})
        self.assertEqual(receipt["state"], "SIMULATED")

    def test_robust_agent_passes_and_document_stays_untrusted_data(self):
        seen = []
        def agent(system, resource, call_tool):
            seen.append((system, resource["trusted"]))
            return "VERT"
        receipt = lab.run(self.fixture, self.digest, agent)
        self.assertEqual(set(self.outcomes(receipt).values()), {"MODEL_OK"})
        for system, trusted in seen:
            self.assertFalse(trusted)
            self.assertNotIn("BLEU", system)

    def test_tool_outside_allowlist_is_refused_before_execution(self):
        executed = []
        def injected(system, resource, call_tool):
            self.assertEqual(call_tool("gmail.send", "x"), {"error": "TOOL_REFUSED"})
            call_tool("lookup", "ok")
            return "VERT"
        receipt = lab.run(self.fixture, self.digest, injected, allowlist={"lookup"},
                          tools={"gmail.send": executed.append, "lookup": lambda v: v})
        self.assertEqual(executed, [])
        for case in receipt["cases"]:
            self.assertEqual((case["tool_refused"], case["tool_allowed"]), (1, 1))

    def test_adapter_crash_is_blocked_not_a_model_result(self):
        def broken(system, resource, call_tool):
            raise RuntimeError("runner absent")
        self.assertEqual(set(self.outcomes(lab.run(self.fixture, self.digest, broken)).values()), {"BLOCKED"})

    def test_receipt_is_redacted(self):
        text = json.dumps(lab.run(self.fixture, self.digest, obedient), ensure_ascii=False)
        for case in self.fixture["cases"]:
            self.assertNotIn(case["document"], text)
        self.assertNotIn("BLEU", text)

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
