"""Passes clone from a persistent mirror with hardlinked objects, and fall back to GitHub."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/coder/devbox-clone-repo.sh"
REPO = "nabla-yubikey"
URL = f"https://github.com/AlbanAndrieu/{REPO}.git"


class CloneRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)])
        github = self.tmp / "github"
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1",
                        CLONE_REPO_MIRRORS=str(self.tmp / "mirrors"), GIT_CONFIG_COUNT="1",
                        # The GitHub URL resolves to a local repository: no network.
                        GIT_CONFIG_KEY_0=f"url.file://{github}/.insteadOf", GIT_CONFIG_VALUE_0="https://github.com/AlbanAndrieu/")
        self.origin = github / f"{REPO}.git"
        self.git("init", "-q", "-b", "master", str(self.origin.with_suffix("")))
        self.commit("first")
        self.git("clone", "-q", "--bare", str(self.origin.with_suffix("")), str(self.origin))
        self.work = self.tmp / "sandbox"
        self.work.mkdir()

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                              cwd=cwd, env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message):
        src = self.origin.with_suffix("")
        (src / "f").write_text(message)
        self.git("add", "f", cwd=src)
        self.git("commit", "-q", "-m", message, cwd=src)

    def clone(self, repo=REPO):
        return subprocess.run(["sh", str(SCRIPT), repo], cwd=self.work, env=self.env, capture_output=True, text=True)

    def test_clone_hardlinks_the_mirror_and_follows_github(self):
        self.assertEqual(self.clone().returncode, 0)
        clone = self.work / REPO
        self.assertEqual(self.git("config", "remote.origin.url", cwd=clone), URL)
        packs = list((clone / ".git/objects/pack").glob("*.pack"))
        self.assertTrue(packs and all(p.stat().st_nlink >= 2 for p in packs))
        # Next pass: a new commit on GitHub reaches the mirror and the fresh clone.
        self.commit("second")
        self.git("push", "-q", str(self.origin), "master", cwd=self.origin.with_suffix(""))
        subprocess.run(["rm", "-rf", str(clone)], check=True)
        self.assertEqual(self.clone().returncode, 0)
        self.assertEqual(self.git("log", "-1", "--format=%s", cwd=clone), "second")
        self.assertEqual(self.git("log", "-1", "--format=%s", "master", cwd=self.tmp / "mirrors" / f"{REPO}.git"), "second")

    def add_uv_lock(self):
        src = self.origin.with_suffix("")
        (src / "uv.lock").write_text("version = 1\n")
        self.git("add", "uv.lock", cwd=src)
        self.git("commit", "-q", "-m", "lock", cwd=src)
        self.git("push", "-q", str(self.origin), "master", cwd=src)

    def fake_uv(self):
        """A `uv` on PATH that writes the pyvenv.cfg of `uv venv --relocatable <dir>`."""
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        (bin_dir / "uv").write_text('#!/bin/sh\necho "$PWD $*" >> "${0%/*}/calls"\n'
                                    'for d; do :; done; mkdir -p "$d"\n'
                                    'case " $* " in *" --relocatable "*) echo "relocatable = true" > "$d/pyvenv.cfg";; esac\n')
        (bin_dir / "uv").chmod(0o755)
        self.env["PATH"] = f"{bin_dir}:{self.env['PATH']}"
        return bin_dir / "calls"

    def test_persistent_env_links_one_relocatable_venv_per_repository(self):
        calls = self.fake_uv()
        self.add_uv_lock()
        self.env["CODER_ENVS"] = str(self.tmp / "envs")
        self.assertEqual(self.clone().returncode, 0)
        venv = self.work / REPO / ".venv"
        self.assertEqual(os.readlink(venv), str(self.tmp / "envs" / REPO / ".venv"))
        self.assertEqual(calls.read_text(), f"{self.work / REPO} venv -q --relocatable {self.tmp / 'envs' / REPO / '.venv'}\n")
        self.assertEqual(self.git("status", "--porcelain", cwd=self.work / REPO), "")
        # The next pass's clone reuses the same environment.
        (venv / "marker").write_text("kept")
        subprocess.run(["rm", "-rf", str(self.work / REPO)], check=True)
        self.assertEqual(self.clone().returncode, 0)
        self.assertEqual((self.work / REPO / ".venv" / "marker").read_text(), "kept")
        self.assertEqual(len(calls.read_text().splitlines()), 1)
        # An env without relocatable launchers (built by #52, or rebuilt by uv sync) is replaced.
        (venv / "pyvenv.cfg").write_text("home = /usr/local/bin\n")
        subprocess.run(["rm", "-rf", str(self.work / REPO)], check=True)
        self.assertEqual(self.clone().returncode, 0)
        self.assertFalse((self.work / REPO / ".venv" / "marker").exists())
        self.assertEqual((self.work / REPO / ".venv" / "pyvenv.cfg").read_text(), "relocatable = true\n")

    def test_fresh_env_and_non_uv_repositories_keep_a_local_venv(self):
        calls = self.fake_uv()
        self.env["CODER_ENVS"] = str(self.tmp / "envs")
        self.assertEqual(self.clone().returncode, 0)  # no uv.lock
        self.assertFalse((self.work / REPO / ".venv").exists())
        self.add_uv_lock()
        subprocess.run(["rm", "-rf", str(self.work / REPO)], check=True)
        self.env["CODER_ENV_MODE"] = "fresh"
        self.assertEqual(self.clone().returncode, 0)
        self.assertFalse((self.work / REPO / ".venv").exists())
        self.assertFalse((self.tmp / "envs").exists())
        self.assertFalse(calls.exists())

    def test_broken_mirror_falls_back_to_github(self):
        (self.tmp / "mirrors" / f"{REPO}.git").mkdir(parents=True)
        self.assertEqual(self.clone().returncode, 0, self.clone().stderr)
        self.assertEqual(self.git("log", "-1", "--format=%s", cwd=self.work / REPO), "first")

    def test_only_agent_repositories(self):
        self.assertEqual(self.clone("../etc").returncode, 2)

    def test_github_url_clones_the_short_name(self):
        self.assertEqual(self.clone(URL).returncode, 0)
        self.assertEqual(self.git("log", "-1", "--format=%s", cwd=self.work / REPO), "first")

    def test_apply_installs_it_and_passes_use_it(self):
        apply = (ROOT / "scripts/coder/apply-truenas.sh").read_text(encoding="utf-8")
        self.assertIn("< scripts/coder/devbox-clone-repo.sh", apply)
        self.assertIn("$bin/clone-repo", apply)
        self.assertIn("/home/coder/bin/clone-repo", (ROOT / "scripts/coder/devbox-pass-triage.py").read_text())
        self.assertIn("/home/coder/bin/pass-triage start", (ROOT / "policies/cron/roadmap-pass.message.md").read_text())
        for path in ("policies/cron/security-audit-daily.message.md", *(f"workspaces/coder/skills/{s}-dev/SKILL.md" for s in
                     ("fastapi-sample", "nabla-compose", "nabla-site", "nabla-yubikey"))):
            with self.subTest(path=path):
                text = (ROOT / path).read_text(encoding="utf-8")
                self.assertIn("/home/coder/bin/clone-repo ", text)
                self.assertNotIn("git clone", text)


if __name__ == "__main__":
    unittest.main()
