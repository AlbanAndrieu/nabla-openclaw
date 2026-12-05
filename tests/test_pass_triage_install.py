"""Install only into a temporary HOME, from a temporary reviewed Git fixture."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/workstation/install-pass-triage.py"
ENGINE = "scripts/coder/devbox-pass-triage.py"


class Install(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "source"
        self.src.mkdir()
        self.home = self.root / "home"
        self.home.mkdir()
        cfg = self.root / "gitconfig"
        cfg.touch()
        self.env = {**os.environ, "HOME": str(self.home), "GIT_CONFIG_GLOBAL": str(cfg),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                    "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
        for path in (SCRIPT, ENGINE):
            (self.src / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, self.src / path)
        self.git("init", "-q")
        self.git("remote", "add", "origin", "https://github.com/AlbanAndrieu/nabla-openclaw.git")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.sha = self.git("rev-parse", "HEAD")
        self.target = self.home / ".local/bin/pass-triage"

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.src, env=self.env, text=True).strip()

    def tool(self, *args, sha=None):
        p = subprocess.run([sys.executable, str(self.src / SCRIPT), "--expected-sha", sha or self.sha, *args],
                           cwd=self.root, env=self.env, capture_output=True, text=True, timeout=10)
        return p.returncode, p.stdout

    def test_check_default_is_read_only(self):
        self.assertEqual(self.tool()[0], 1)
        self.assertFalse(self.target.parent.exists())

    @unittest.skipIf(os.geteuid() == 0, "root installation is deliberately prohibited")
    def test_exact_sha_install_and_idempotent_check(self):
        self.assertEqual(self.tool("--apply")[0], 0)
        self.assertEqual(self.target.read_bytes(), (self.src / ENGINE).read_bytes())
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o755)
        self.assertEqual(self.tool()[0], 0)
        self.assertEqual(self.tool("--apply")[0], 0)
        receipt = self.target.parent / ".pass-triage-receipt.json"
        receipt.unlink()
        self.assertEqual(self.tool()[0], 1)
        self.assertEqual(self.tool("--apply")[0], 0)
        self.assertEqual(self.tool()[0], 0)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_wrong_sha_and_existing_unmanaged_executable(self):
        self.assertEqual(self.tool("--apply", sha="0" * 40)[0], 2)
        self.target.parent.mkdir(parents=True)
        self.target.write_text("unmanaged")
        self.assertEqual(self.tool("--apply")[0], 2)
        self.assertEqual(self.target.read_text(), "unmanaged")

    def test_symlink_refused(self):
        self.target.parent.mkdir(parents=True)
        self.target.symlink_to(self.src / ENGINE)
        self.assertEqual(self.tool("--apply")[0], 2)
        self.assertTrue(self.target.is_symlink())


if __name__ == "__main__":
    unittest.main()
