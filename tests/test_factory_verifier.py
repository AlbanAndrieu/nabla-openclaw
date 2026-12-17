"""SF-04 : vérificateur indépendant sur un dépôt Git local, pass-triage simulé."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("factory_verifier", ROOT / "scripts/factory/verifier.py")
v = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(v)
PLAN = {"triage_argv": [["pass-triage", phase, "--root", "/workspace"] for phase in ("start", "check", "report")]}


def git(clone, *args):
    return subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


class Verify(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.clone = Path(temp.name)
        git(self.clone, "init", "-q")
        git(self.clone, "commit", "-q", "--allow-empty", "-m", "head")
        self.task = {"head_sha": git(self.clone, "rev-parse", "HEAD")}
        (self.clone / "f").write_text("x")
        git(self.clone, "add", "f")
        git(self.clone, "commit", "-q", "-m", "candidat")
        self.candidate = git(self.clone, "rev-parse", "HEAD")
        self.calls = []

    def run_triage(self, argv, code=0, porte=None):
        self.calls.append(argv)
        out = f"Porte : PASS (`just test`, HEAD {porte or self.candidate[:7]})\n" if argv[1] == "check" else ""
        return code, out

    def verify(self, candidate=None, run=None):
        return v.verify(PLAN, self.task, self.clone, candidate or self.candidate, run=run or self.run_triage)

    def test_pass_on_exact_candidate_runs_triage_in_own_clone(self):
        self.assertEqual(self.verify(), ("VERIFIED_PUBLICATION_REVIEW_REQUIRED", "PORTE_PASS"))
        self.assertEqual([argv[1] for argv in self.calls], ["start", "check", "report"])
        self.assertTrue(all(argv[3] == str(self.clone) for argv in self.calls))

    def test_refusals_run_nothing(self):
        cases = [(self.task["head_sha"], "CANDIDAT_INVALIDE"), ("z" * 40, "CANDIDAT_INVALIDE"),
                 ("a" * 40, "HEAD_DIFFERENT")]
        for candidate, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual(self.verify(candidate), ("REFUSED", reason))
        (self.clone / "g").write_text("y")
        self.assertEqual(self.verify(), ("REFUSED", "ARBRE_NON_PROPRE"))
        self.assertEqual(self.calls, [])

    def test_rewritten_history_is_refused(self):
        git(self.clone, "checkout", "-q", "--orphan", "autre")
        git(self.clone, "commit", "-q", "--allow-empty", "-m", "réécrit")
        self.assertEqual(self.verify(git(self.clone, "rev-parse", "HEAD")), ("REFUSED", "HISTOIRE_REECRITE"))

    def test_failed_or_foreign_gate_is_not_a_pass(self):
        self.assertEqual(self.verify(run=lambda argv: self.run_triage(argv, code=3 if argv[1] == "check" else 0)),
                         ("FAILED", "CHECK_EXIT_3"))
        self.assertEqual(self.verify(run=lambda argv: self.run_triage(argv, porte="deadbee")),
                         ("FAILED", "PORTE_NON_PROUVEE"))


if __name__ == "__main__":
    unittest.main()
