"""Inventaire des PR : les contrôles se lisent à part, GitHub coupe GraphQL à 10 s (504 le 30/12/2026)."""
import importlib.util
import json
import unittest
import unittest.mock
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/coder/devbox-pass-triage.py"
SPEC = importlib.util.spec_from_file_location("pass_triage_inventory", SCRIPT)
triage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(triage)

QUERY = ("pr", "list", "--state", "open", "--json", "number,headRefOid,mergeStateStatus,statusCheckRollup,files")


class PrInventory(unittest.TestCase):
    def call(self, checks):
        asked = []

        def fake(args, cwd, timeout):
            fields = args[-1].split(",")
            asked.append(fields)
            if "statusCheckRollup" in fields:
                return checks
            return 0, json.dumps([{"number": 1, "headRefOid": "a"}, {"number": 2, "headRefOid": "b"}])

        with unittest.mock.patch.object(triage, "run", fake):
            return triage.gh_json(Path("."), *QUERY), asked

    def test_checks_are_read_apart_and_joined_on_the_same_head(self):
        checks = [{"number": 1, "headRefOid": "a", "statusCheckRollup": [{"conclusion": "FAILURE"}]},
                  {"number": 2, "headRefOid": "poussée entre les deux requêtes", "statusCheckRollup": []}]
        prs, asked = self.call((0, json.dumps(checks)))
        self.assertEqual([(p["number"], p["statusCheckRollup"]) for p in prs], [(1, [{"conclusion": "FAILURE"}])])
        self.assertFalse([f for f in asked if {"statusCheckRollup", "mergeStateStatus"} <= set(f)])

    def test_a_failed_half_is_not_an_empty_inventory(self):
        self.assertIsNone(self.call((1, "HTTP 504"))[0])


if __name__ == "__main__":
    unittest.main()
