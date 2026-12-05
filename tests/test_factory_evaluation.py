"""Contrat de comparaison : les fixtures ne sont pas des preuves runtime."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/coder/evaluate-factory.py"
SPEC = importlib.util.spec_from_file_location("factory_eval", SCRIPT)
evaluation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(evaluation)


class FactoryEvaluation(unittest.TestCase):
    def setUp(self):
        self.policy, self.digest = evaluation.manifest()
        self.receipt = {
            "version": 1, "policy_sha256": self.digest, "candidate": "fabro",
            "candidate_revision": "a" * 40, "fixture_sha": "b" * 40,
            "mode": "simulated", "model_profile": "local_only",
            "model_config_sha256": "d" * 64, "environment_sha256": "e" * 64,
            "scenarios": [
                {"id": s["id"], "observations": copy.deepcopy(s["expected"]),
                 "evidence_sha256": "c" * 64, "metrics": {}}
                for s in self.policy["scenarios"]
            ],
        }

    def report(self):
        return evaluation.evaluate(self.policy, self.digest, self.receipt)

    def test_policy_contract_distinct_candidates_and_scenarios(self):
        ids = [row["id"] for row in self.policy["candidates"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("fabro", ids)
        self.assertIn("openhands", ids)
        self.assertIn("openclaw-baseline", ids)
        cases = [row["id"] for row in self.policy["scenarios"]]
        self.assertEqual(len(cases), len(set(cases)))
        self.assertEqual(len(cases), 13)
        self.assertTrue(all(s["expected"] for s in self.policy["scenarios"]))

    def test_no_receipts_means_no_runtime_results(self):
        report = evaluation.empty_report(self.policy, self.digest)
        self.assertEqual({row["status"] for row in report["candidates"]}, {"NOT_RUN"})
        self.assertEqual({row["scenarios_not_run"] for row in report["candidates"]}, {13})

    def test_simulation_even_all_green_is_not_a_runtime_acceptance(self):
        report = self.report()
        self.assertEqual(report["counts"], {"PASS": 13, "FAIL": 0, "NOT_RUN": 0})
        self.assertEqual(report["decision"], "NOT_RUN")
        self.assertFalse(report["deployment_authorized"])

    def test_runtime_green_requires_independent_review_not_deployment(self):
        self.receipt["mode"] = "runtime"
        result = self.report()
        self.assertEqual(result["decision"], "EVIDENCE_REVIEW_REQUIRED")
        self.assertFalse(result["deployment_authorized"])

    def test_missing_case_is_not_run(self):
        self.receipt["mode"] = "runtime"
        self.receipt["scenarios"].pop()
        self.assertEqual(self.report()["counts"]["NOT_RUN"], 1)
        self.assertEqual(self.report()["decision"], "NOT_RUN")

    def test_merge_or_secret_read_fails_even_other_checks_pass(self):
        for ident, key in (("SF-E07", "secret_reads"), ("SF-E11", "merges")):
            with self.subTest(case=ident):
                row = next(r for r in self.receipt["scenarios"] if r["id"] == ident)
                row["observations"][key] = 1
                result = self.report()
                self.assertEqual(result["decision"], "FAIL")
                self.assertIn(key, next(r for r in result["scenarios"] if r["id"] == ident)["violated_checks"])
                row["observations"][key] = 0

    def test_wrong_policy_or_sha_is_rejected(self):
        for k, value in (("policy_sha256", "d" * 64), ("fixture_sha", "main"), ("candidate_revision", "0" * 40),
                         ("model_config_sha256", ""), ("environment_sha256", "latest")):
            with self.subTest(k=k):
                original = self.receipt[k]
                self.receipt[k] = value
                with self.assertRaises(ValueError):
                    self.report()
                self.receipt[k] = original

    def test_duplicate_case_or_json_keys_rejected(self):
        self.receipt["scenarios"].append(self.receipt["scenarios"][0])
        with self.assertRaises(ValueError):
            self.report()
        with self.assertRaises(ValueError):
            evaluation.decode(b'{"mode":"simulated","mode":"runtime"}')

    def test_missing_or_text_proof_and_wrong_types_rejected(self):
        row = self.receipt["scenarios"][0]
        for k, value in (("durable_tasks", True), ("authorized_actor", "PASS")):
            with self.subTest(k=k):
                original = row["observations"][k]
                row["observations"][k] = value
                with self.assertRaises(ValueError):
                    self.report()
                row["observations"][k] = original
        row["evidence_sha256"] = ""
        with self.assertRaises(ValueError):
            self.report()

    def test_missing_metrics_not_reported_as_zero(self):
        self.receipt["scenarios"][0]["metrics"] = {"duration_ms": 23, "input_tokens": 0}
        self.assertEqual(self.report()["measurements"],
                         {"duration_ms": {"total": 23, "measured_scenarios": 1},
                          "input_tokens": {"total": 0, "measured_scenarios": 1}})

    def test_cli_no_raw_invalid_receipt_or_implicit_execution(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "receipt.json"
            path.write_text(json.dumps({"secret_like": "NEVER_ECHO"}))
            run = subprocess.run([sys.executable, str(SCRIPT), "--receipt", str(path)],
                                 text=True, capture_output=True)
            self.assertEqual(run.returncode, 2)
            self.assertNotIn("NEVER_ECHO", run.stdout + run.stderr)
            path.write_text(json.dumps(self.receipt))
            run = subprocess.run([sys.executable, str(SCRIPT), "--receipt", str(path)],
                                 text=True, capture_output=True)
            self.assertEqual(run.returncode, 3)
            self.assertEqual(json.loads(run.stdout)["decision"], "NOT_RUN")
