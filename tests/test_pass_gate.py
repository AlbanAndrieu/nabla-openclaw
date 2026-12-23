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
        codex = bin_dir / "codex"
        codex.write_text("#!" + sys.executable + "\nimport os,sys\nopen(os.environ['FAKE_CALLS'],'a').write(' '.join(sys.argv[1:])+' PUSH='+os.environ.get('PASS_TRIAGE_PUSH','')+'\\n')\n")
        codex.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "PASS_TRIAGE": str(engine),
                    "PASS_GATE_LOG_DIR": str(self.work / "logs"), "FAKE_CALLS": str(self.calls)}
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
        self.assertIn("-m gpt-5.6-terra -c model_reasoning_effort=medium", calls)
        self.assertIn("--ignore-user-config", calls)
        self.assertIn("-s workspace-write", calls)
        self.assertIn("PUSH=1", calls)  # la passe publie sa branche sans réception runtime
        self.assertIn("## Questions", calls)  # décision non réservée : option par défaut, question différée

    def test_expired_auth_is_reported_for_the_owner(self):
        (self.work / "bin/codex").write_text("#!/bin/sh\necho 'Error: Not logged in' >&2\nexit 1\n")
        self.env.update(FAKE_PRE="PRECHECK : FIRE (x)", FAKE_START="ITEM : ROADMAP : x")
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(v.returncode, 1)
        log = next((self.work / "logs").glob("pass-gate-*.log")).read_text()
        self.assertIn("AUTH à faire par le propriétaire", log)

    def test_pass_is_logged_as_json_with_a_cost_summary(self):
        calls = self.gate("PRECHECK : FIRE (x)", "ITEM : ROADMAP : traite l'item H05")
        self.assertIn("exec --json", calls)
        log = next((self.work / "logs").glob("pass-gate-*.log")).read_text()
        self.assertIn("TOURS=", log)  # résumé pass-cost.py, même sans événement
        self.assertTrue(list((self.work / "logs").glob("pass-gate-*.jsonl")))

    def test_conflict_goes_to_the_light_model(self):
        self.assertIn("-m gpt-5.6-luna -c model_reasoning_effort=low", self.gate("", "ITEM : CONFLIT_BRANCHE : cd x"))

    def test_claude_models_are_refused(self):
        # 23/12 (propriétaire) : ni Claude ni Sonnet pour les passes.
        self.env.update(PASS_GATE_MODEL="sonnet", FAKE_PRE="PRECHECK : FIRE (x)", FAKE_START="ITEM : ROADMAP : x")
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(v.returncode, 2)
        self.assertFalse(self.calls.exists())


if __name__ == "__main__":
    unittest.main()
