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
        self.assertIn("--model opus", calls)
        self.assertIn("--permission-mode auto", calls)

    def test_conflict_goes_to_the_light_model(self):
        self.assertIn("--model sonnet", self.gate("", "ITEM : CONFLIT_BRANCHE : cd x"))


if __name__ == "__main__":
    unittest.main()
