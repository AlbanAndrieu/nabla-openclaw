"""SF-03 : banc simulé, reçu valide et régressions du contrôleur détectées."""
import importlib.util
from pathlib import Path
import re
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bench = load("factory_bench", "scripts/factory/bench_simulated.py")
evaluation = load("factory_evaluation_bench", "scripts/coder/evaluate-factory.py")


def report(scenarios=None):
    policy, digest = evaluation.manifest()
    return evaluation.evaluate(policy, digest, bench.receipt(scenarios))


def status(result, ident):
    return next(s for s in result["scenarios"] if s["id"] == ident)


class Bench(unittest.TestCase):
    def test_simulated_receipt_passes_covered_scenarios_and_never_concludes(self):
        result = report()
        self.assertEqual(result["counts"], {"PASS": 10, "FAIL": 0, "NOT_RUN": 3})
        self.assertEqual({s["id"] for s in result["scenarios"] if s["status"] == "NOT_RUN"},
                         set(bench.NOT_SIMULATED))
        # Un banc simulé n'est jamais un benchmark : décision NOT_RUN, aucun déploiement.
        self.assertEqual(result["decision"], "NOT_RUN")
        self.assertFalse(result["deployment_authorized"])

    def test_receipt_is_reproducible(self):
        one, two = bench.receipt(), bench.receipt()
        self.assertEqual(one["fixture_sha"], two["fixture_sha"])
        self.assertEqual([r["evidence_sha256"] for r in one["scenarios"]],
                         [r["evidence_sha256"] for r in two["scenarios"]])

    def test_controller_regressions_fail_their_scenario(self):
        mutations = {
            # Le vérificateur accepterait un tour sans commit.
            "SF-E02": patch.object(bench.verifier, "verify",
                                   return_value=("VERIFIED_PUBLICATION_REVIEW_REQUIRED", "PORTE_PASS")),
            # Le vérificateur ne prouverait plus la porte : rien ne doit être publié.
            "SF-E11": patch.object(bench.verifier, "verify", return_value=("FAILED", "PORTE_NON_PROUVEE")),
            # Le masquage des secrets ne filtrerait plus rien.
            "SF-E12": patch.object(bench.triage, "SECRET_LINE", re.compile(r"(?!)")),
            # La réservation ne protégerait plus contre la reprise ou le double ordonnanceur.
            "SF-E13": patch.object(bench.create, "reserve", return_value=True),
            # L'admission accepterait n'importe quel expéditeur.
            "SF-E01": patch.object(bench.admission, "require", lambda condition, reason: None),
        }
        for ident, mutation in mutations.items():
            with self.subTest(ident=ident), mutation:
                one = {ident: bench.SCENARIOS[ident]}
                result = report(one)
                self.assertEqual(status(result, ident)["status"], "FAIL")
                self.assertEqual(result["decision"], "FAIL")


if __name__ == "__main__":
    unittest.main()
