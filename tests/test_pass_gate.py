"""Tests hermétiques de scripts/coder/pass-gate.sh : le modèle n'est appelé qu'avec un ITEM."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GATE = Path(__file__).resolve().parents[1] / "scripts/coder/pass-gate.sh"


class PassGate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.clone = self.work / "fastapi-sample"
        self.clone.mkdir()
        bin_dir = self.work / "bin"
        bin_dir.mkdir()
        self.calls = self.work / "calls.txt"
        engine = self.work / "engine.py"
        engine.write_text("import os,sys\nprint(os.environ['FAKE_PRE'] if sys.argv[1]=='precheck' else os.environ['FAKE_START'])\n")
        claude = bin_dir / "claude"
        claude.write_text("#!" + sys.executable + "\nimport os,sys\nopen(os.environ['FAKE_CALLS'],'a').write(' '.join(sys.argv[1:])+'\\n')\n")
        claude.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "PASS_TRIAGE": str(engine),
                    "PASS_GATE_LOG_DIR": str(self.work / "logs"), "FAKE_CALLS": str(self.calls),
                    # Les tests historiques visent l'ancien moteur ; OpenHands a les siens plus bas.
                    "PASS_GATE_RUNNER": "claude"}
        for k in ("PASS_GATE_MODEL", "PASS_GATE_DRY_RUN"):
            self.env.pop(k, None)

    def gate(self, pre, start):
        self.env.update(FAKE_PRE=pre, FAKE_START=start)
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(v.returncode, 0, v.stderr)
        return self.calls.read_text() if self.calls.exists() else ""

    def test_idle_precheck_never_calls_the_model(self):
        self.assertEqual(self.gate("PRECHECK : IDLE (rien n'a changé)", "ITEM : ROADMAP : x"), "")

    def test_blocked_start_never_calls_the_model(self):
        self.assertEqual(self.gate("PRECHECK : FIRE (x)", "ITEM : BLOQUÉ : ARBRE_NON_COMMITÉ"), "")

    def test_roadmap_item_goes_to_the_code_model(self):
        calls = self.gate("PRECHECK : FIRE (x)", "ITEM : ROADMAP : traite l'item H05")
        self.assertIn("--model opus", calls)
        self.assertIn("--permission-mode auto", calls)

    def test_expired_auth_is_reported_for_the_owner(self):
        # 23/12 : première passe cron en échec, « OAuth session expired » hors de l'app.
        (self.work / "bin/claude").write_text("#!/bin/sh\necho 'Failed to authenticate: OAuth session expired'\nexit 1\n")
        self.env.update(FAKE_PRE="PRECHECK : FIRE (x)", FAKE_START="ITEM : ROADMAP : x")
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(v.returncode, 1)
        log = next((self.work / "logs").glob("pass-gate-*.log")).read_text()
        self.assertIn("AUTH à faire par le propriétaire", log)

    def test_pass_is_logged_as_stream_json_with_a_cost_summary(self):
        calls = self.gate("PRECHECK : FIRE (x)", "ITEM : ROADMAP : traite l'item H05")
        self.assertIn("--output-format stream-json --verbose", calls)
        log = next((self.work / "logs").glob("pass-gate-*.log")).read_text()
        self.assertIn("TOURS=", log)  # résumé pass-cost.py, même sans événement
        self.assertTrue(list((self.work / "logs").glob("pass-gate-*.jsonl")))

    def test_conflict_goes_to_the_light_model(self):
        self.assertIn("--model sonnet", self.gate("", "ITEM : CONFLIT_BRANCHE : cd x"))



class OpenHandsRunner(PassGate):
    """Moteur par défaut depuis le 23/12 : ni Claude ni Sonnet, consigne autonome, porte locale."""

    def setUp(self):
        super().setUp()
        self.env.pop("PASS_GATE_RUNNER")
        fake = self.work / "openhands-pass.py"
        fake.write_text("import os,shutil,sys\nshutil.copy(sys.argv[1], os.environ['FAKE_CALLS']+'.task')\n"
                        "print('OPENHANDS_CONVERSATION=c1\\nOPENHANDS_STATUS=finished\\nAUCUNE_PR : rien')\n")
        self.env["PASS_GATE_OPENHANDS"] = str(fake)

    def test_roadmap_item_goes_to_the_code_model(self):
        calls = self.gate("PRECHECK : FIRE (x)", "ITEM : ROADMAP : x\nCOMMAND : echo contenu-item")
        self.assertEqual(calls, "", "claude ne doit jamais être appelé")
        task = Path(f"{self.calls}.task").read_text()
        self.assertIn("contenu-item", task)
        self.assertIn("jamais bloquante", task)
        self.assertIn("start_child_conversation", task)
        self.assertIn("Interdits : merge", task)

    def test_local_item_command_is_joined_without_a_command_line(self):
        # 23/12 17:47 : le moteur local met la commande dans l'ITEM ; le grep vide arrêtait la porte (rc 1).
        self.gate("PRECHECK : FIRE (x)", "ITEM : PR_CONFLIT #9 : cd . && echo vu-pr-9 ; réconcilier")
        self.assertIn("vu-pr-9", Path(f"{self.calls}.task").read_text())


    def test_gate_mode_never_starts_a_pass(self):
        # 23/12 : l'automatisation OpenHands planifie ; la crontab ne garde que la porte locale.
        gh = self.work / "bin/gh"
        gh.write_text("#!/bin/sh\necho \"$@\" >> \"$FAKE_CALLS.gh\"\n")
        gh.chmod(0o755)
        self.env["PASS_GATE_RUNNER"] = "gate"
        self.assertEqual(self.gate("PRECHECK : FIRE (x)", "ITEM : ROADMAP : x"), "")
        self.assertFalse(Path(f"{self.calls}.task").exists())
        self.assertIn("pr list", Path(f"{self.calls}.gh").read_text())

    def test_expired_auth_is_reported_for_the_owner(self):
        self.skipTest("propre au moteur claude")

    def test_pass_is_logged_as_stream_json_with_a_cost_summary(self):
        self.skipTest("propre au moteur claude")

    def test_conflict_goes_to_the_light_model(self):
        self.skipTest("propre au moteur claude : OpenHands n'a qu'un profil")


if __name__ == "__main__":
    unittest.main()
