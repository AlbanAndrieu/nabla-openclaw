import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("job_timeout_diag", ROOT / "scripts/coder/job-timeout-diag.py")
jd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jd)

CALM = {"gap_minutes": 0, "max_load": 4.0, "oom": 0.0}
SPEND = [{"metric": {"requested_model": "gpt-6-astra", "model": "gpt-6-astra"}, "value": [0, "1.9"]}]


class JobTimeoutDiag(unittest.TestCase):
    def test_missing_minutes_become_ranges(self):
        # 22/12 : TrueNAS sans métrique de 21:06 à 21:29, l'audit part à 21:30 dans la traîne.
        missing = jd.gaps([0, 60, 300, 360], 0, 420)
        self.assertEqual(missing, [120, 180, 240, 420])
        self.assertEqual(jd.runs(missing), [[120, 240], [420, 420]])

    def test_longest_silence_runs_to_the_window_end(self):
        # 21/12 : 29 requêtes de 21:30 à 21:34, puis plus rien jusqu'au timeout de 21:55.
        self.assertEqual(jd.silences([0, 10, 20], [5, 15, 240], 1500), (1260, 240))
        self.assertEqual(jd.silences([0, 900], [10, 905], 1000), (890, 10))

    def test_verdicts_name_each_cause_with_its_evidence(self):
        busy = {"gap_minutes": 24, "max_load": 784.0, "oom": 3.0}
        bonsai = [["t", "t", "gpt-6-astra", "bonsai-2:9b", "success"]] * 32
        out = jd.verdicts(busy, SPEND, bonsai, {"silence": 60, "silence_from": "21:54"})
        self.assertIn("TrueNAS saturé : 24 min sans métrique, charge max 784, 3 OOM kill(s)", out[0])
        self.assertIn("repli local : 32 requête(s) de gpt-6-astra servies par bonsai-2:9b", out[1])
        self.assertEqual(len(out), 2)
        # Silence sans saturation : l'appel s'est bloqué avant le relais.
        astra = [["t", "t", "gpt-6-astra", "gpt-6-astra", "success"]] * 27
        out = jd.verdicts(CALM, SPEND, astra, {"silence": 1260, "silence_from": "21:34"})
        self.assertEqual(out, ["silence de 21 min après 21:34 sans requête à la Workstation : "
                               "appel bloqué avant le relais (Gateway ou LiteLLM TrueNAS)"])

    def test_no_request_and_no_spend_point_at_the_route(self):
        # 19/12 : audit encore déployé sur claude-sonnet-5-5, ni dépense ni requête relayée.
        out = jd.verdicts(CALM, [], [], {"silence": 0, "silence_from": "-"})
        self.assertTrue(out[0].startswith("aucune requête de TrueNAS à la Workstation"))
        self.assertTrue(out[1].startswith("aucune dépense de la clé"))
        # Workstation non lue (NOT_RUN) : aucune conclusion tirée de son absence.
        self.assertEqual(jd.verdicts(CALM, SPEND, None, {"silence": 0, "silence_from": "-"}),
                         ["rien d'anormal sur les sources lues ; regarder le journal du run sur le Gateway"])


if __name__ == "__main__":
    unittest.main()
