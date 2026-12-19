"""Garde-fous de publication du coder (fastapi-sample#559, 16/12) ; hermétique, sans GitHub ni LAN."""
import importlib.util
import inspect
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("pass_triage_publish", ROOT / "scripts/coder/devbox-pass-triage.py")
triage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(triage)

# Faux `uv run pytest` : vert seulement si le correctif est présent dans nabla/probe.py.
FAKE_UV = """#!/bin/sh
if [ -f "$FAKE/always-green" ] || grep -q FIXED nabla/probe.py 2>/dev/null; then echo "1 passed"; exit 0; fi
echo "1 failed"; exit 1
"""
FAKE_GH = """#!/bin/sh
echo "$@" >> "$FAKE/gh.calls"
echo https://github.com/AlbanAndrieu/fastapi-sample/pull/999
"""
# Porte L1 du dépôt cible, telle que scripts/agent-pass-triage.py check la rend.
FAKE_GATE = """import pathlib, subprocess, sys
sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
rc = int(pathlib.Path(__import__("os").environ["FAKE"], "gate.rc").read_text())
print(f"GATE=l1 STATE={'PASS' if rc == 0 else 'FAIL'} HEAD={sha} EXIT={rc}")
sys.exit(rc)
"""
GOOD_BODY = """## Résumé

Corrige la classification de la sonde.

## Preuves

- HEAD {sha} ; `just test-local-first` : PASS ; runtime : NOT_RUN.

## Risque de fusion

Porte réversible, rayon d'impact : une sonde.
"""
INSTRUCTIONS = """---
applyTo: '**'
description: Generic code review instructions
---

# Generic Code Review Instructions
"""


def sh(cwd, *args, env=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


class Repo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.fake = self.dir / "fake"
        self.bin = self.dir / "bin"
        self.root = self.dir / "ws"
        for p in (self.fake, self.bin, self.root):
            p.mkdir()
        for name, body in {"uv": FAKE_UV, "gh": FAKE_GH}.items():
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)
        (self.fake / "gate.rc").write_text("0")
        env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
               "FAKE": str(self.fake), "PATH": f"{self.bin}:{os.environ['PATH']}"}
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in old.items()])
        origin = self.dir / "origin.git"
        sh(self.dir, "git", "init", "-q", "--bare", "-b", "master", str(origin))
        self.clone = self.root / "fastapi-sample"
        sh(self.dir, "git", "clone", "-q", str(origin), str(self.clone))
        files = {"nabla/probe.py": "STATE = 'fail'\n", "tests/test_probe.py": "def test_probe(): pass\n",
                 "nabla/api/data/catalog-snapshot.json": '{"catalogRevision": "abc"}\n',
                 "config.yaml": "a: 1\n", "scripts/agent-pass-triage.py": FAKE_GATE,
                 ".github/instructions/code-review-generic.instructions.md": INSTRUCTIONS}
        for path, text in files.items():
            self.write(path, text)
        self.commit("chore: base")
        sh(self.clone, "git", "push", "-q", "origin", "master")
        sh(self.clone, "git", "switch", "-q", "-c", "openclaw/daily-20261216-probe")
        self.base = sh(self.clone, "git", "rev-parse", "HEAD")

    def write(self, path, text):
        (self.clone / path).parent.mkdir(parents=True, exist_ok=True)
        (self.clone / path).write_text(text)

    def commit(self, message):
        sh(self.clone, "git", "add", "-A")
        sh(self.clone, "git", "commit", "-q", "-m", message)
        return sh(self.clone, "git", "rev-parse", "HEAD")

    def fix(self, message="fix(probe): accept the running state"):
        self.write("nabla/probe.py", "STATE = 'ok'  # FIXED\n")
        self.write("tests/test_probe.py", "def test_probe(): assert 'FIXED'\n")
        return self.commit(message)

    def body(self, text):
        path = self.root / "pr-body.md"
        path.write_text(text)
        return path


class SkipCi(Repo):
    """Point 1 : commit c3251235 de #559 portait `[skip ci]`."""

    def test_every_skip_directive_is_refused(self):
        for directive in ("[skip ci]", "[ci skip]", "[no ci]", "[skip actions]", "[actions skip]",
                          "[SKIP CI]", "x\n\nskip-checks: true"):
            with self.subTest(directive=directive):
                sh(self.clone, "git", "reset", "-q", "--hard", self.base)
                self.fix(f"fix(probe): correction {directive}")
                self.assertTrue(any(r.startswith("SKIP_CI") for r in
                                    triage.publish_violations("fastapi-sample", self.clone, self.base)))

    def test_neutral_message_passes(self):
        self.fix("fix(probe): mention skip without directive")
        self.assertEqual(triage.publish_violations("fastapi-sample", self.clone, self.base), [])

    def test_publish_title_with_directive_is_refused(self):
        sha = self.fix()
        out = triage.publish("fastapi-sample", self.clone, self.root, "fix: x [skip ci]",
                             self.body(GOOD_BODY.format(sha=sha)))
        self.assertIn("PUBLICATION_REFUSÉE", out)
        self.assertIn("TITRE", out)


class ProtectedAndSyntax(Repo):
    """Point 2 : catalog-snapshot.json édité à la main, JSON sans virgule."""

    def test_generated_snapshot_is_protected_even_if_reverted(self):
        self.write("nabla/api/data/catalog-snapshot.json", '{"catalogRevision": "abc", "probeStatus": "ok"}\n')
        self.commit("fix: annotate")
        self.write("nabla/api/data/catalog-snapshot.json", '{"catalogRevision": "abc"}\n')
        self.commit("revert")
        reasons = triage.publish_violations("fastapi-sample", self.clone, self.base)
        self.assertTrue(any(r.startswith("FICHIER_PROTÉGÉ") for r in reasons), reasons)

    def test_invalid_json_and_yaml_are_refused(self):
        self.write("data.json", '{"a": 1\n "probeStatus": "ok"}\n')
        self.write("config.yaml", "a: [1, 2\n")
        self.commit("fix: data")
        reasons = triage.publish_violations("fastapi-sample", self.clone, self.base)
        self.assertTrue(any("data.json" in r for r in reasons), reasons)
        self.assertTrue(any("config.yaml" in r for r in reasons), reasons)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "PyYAML absent : refus vérifié par test_yaml_is_fail_closed")
    def test_tool_specific_yaml_tags_are_not_syntax_errors(self):
        self.write("config.yaml", "script: !reference [.base, script]\n")
        self.commit("fix: yaml")
        self.assertEqual(triage.publish_violations("fastapi-sample", self.clone, self.base), [])

    @unittest.skipIf(importlib.util.find_spec("yaml"), "PyYAML présent (image de la devbox)")
    def test_yaml_is_fail_closed_without_pyyaml(self):
        self.write("config.yaml", "a: 2\n")
        self.commit("fix: yaml")
        self.assertEqual(["SYNTAXE : config.yaml : PyYAML absent : syntaxe non vérifiée"],
                         triage.publish_violations("fastapi-sample", self.clone, self.base))

    def test_lockfiles_are_protected_for_the_daily_job_only(self):
        self.write("uv.lock", "version = 1\n")
        self.commit("chore: lock")
        self.assertEqual(triage.publish_violations("fastapi-sample", self.clone, self.base), [])
        self.assertTrue(triage.publish_violations("fastapi-sample", self.clone, self.base, strict=True))

    def test_roadmap_report_applies_the_same_guards(self):
        self.assertIn("publish_violations(repo, clone, st[\"start_head\"])", inspect.getsource(triage.report))

    def test_red_repo_gate_blocks_the_push(self):
        sha = self.fix()
        (self.fake / "gate.rc").write_text("1")
        out = triage.publish("fastapi-sample", self.clone, self.root, "fix(probe): x", self.body(GOOD_BODY.format(sha=sha)))
        self.assertIn("PORTE", out)
        self.assertFalse((self.fake / "gh.calls").exists())
        self.assertEqual(sh(self.clone, "git", "ls-remote", "origin", "openclaw/daily-20261216-probe"), "")


class Body(Repo):
    """Point 3 : le corps de #559 était un fichier d'instructions copié tel quel."""

    def test_instructions_file_is_refused(self):
        path = self.clone / ".github/instructions/code-review-generic.instructions.md"
        reasons = triage.body_violations(path.read_text(), self.base, self.clone, path)
        for code in ("CORPS_INSTRUCTIONS", "CORPS_FICHIER_DU_DÉPÔT", "CORPS_SECTIONS", "CORPS_SHA", "CORPS_STATUTS"):
            with self.subTest(code=code):
                self.assertTrue(any(r.startswith(code) for r in reasons), reasons)

    def test_tracked_copy_without_front_matter_is_refused(self):
        self.write("docs/body.md", GOOD_BODY.format(sha=self.base))
        sha = self.commit("docs: body")
        path = self.clone / "docs/body.md"
        self.assertEqual(["CORPS_FICHIER_DU_DÉPÔT : le corps est un fichier versionné du dépôt"],
                         triage.body_violations(GOOD_BODY.format(sha=sha), sha, self.clone, path))

    def test_english_or_stale_body_is_refused(self):
        english = "## Summary\n\nFix.\n\n## Evidence\n\nPASS\n\n## Merge risk\n\nlow\n"
        self.assertTrue(triage.body_violations(english + self.base, self.base))
        self.assertTrue(any(r.startswith("CORPS_SHA") for r in triage.body_violations(GOOD_BODY.format(sha="0" * 40), self.base)))

    def test_generated_body_passes(self):
        self.assertEqual(triage.body_violations(GOOD_BODY.format(sha=self.base), self.base,
                                                self.clone, self.body(GOOD_BODY.format(sha=self.base))), [])


class RedGreen(Repo):
    """Point 4 : « fausse alerte corrigée » sans test ni changement de sonde."""

    def test_empty_diff_is_refused(self):
        self.assertTrue(triage.red_green("fastapi-sample", self.clone, self.base).startswith("DIFF_VIDE"))

    def test_docs_or_tests_only_is_refused(self):
        self.write("docs/note.md", "PROMETHEUS up=1, pas d'alerte\n")
        self.write("tests/test_probe.py", "def test_probe(): assert 'FIXED'\n")
        self.commit("docs: false alert")
        self.assertTrue(triage.red_green("fastapi-sample", self.clone, self.base).startswith("DIFF_INUTILE"))

    def test_fix_without_test_is_refused(self):
        self.write("nabla/probe.py", "STATE = 'ok'  # FIXED\n")
        self.commit("fix: probe")
        self.assertTrue(triage.red_green("fastapi-sample", self.clone, self.base).startswith("SANS_TEST"))

    def test_test_green_before_the_fix_is_refused(self):
        self.fix()
        (self.fake / "always-green").write_text("")
        out = triage.red_green("fastapi-sample", self.clone, self.base)
        self.assertTrue(out.startswith("ROUGE_AVANT"), out)
        self.assertTrue(triage.clean(self.clone))

    def test_red_then_green_passes_and_restores_the_tree(self):
        sha = self.fix()
        self.assertIsNone(triage.red_green("fastapi-sample", self.clone, self.base))
        self.assertTrue(triage.clean(self.clone))
        self.assertEqual(sh(self.clone, "git", "rev-parse", "HEAD"), sha)
        self.assertIn("FIXED", (self.clone / "nabla/probe.py").read_text())

    def test_publish_refuses_a_hollow_pass_without_pushing(self):
        self.write("docs/note.md", "fausse alerte\n")
        sha = self.commit("fix: false alert correction")
        out = triage.publish("fastapi-sample", self.clone, self.root, "fix(probe): x", self.body(GOOD_BODY.format(sha=sha)))
        self.assertIn("PUBLICATION_REFUSÉE : DIFF_INUTILE", out)
        self.assertIn("compte rendu", out)
        self.assertFalse((self.fake / "gh.calls").exists())

    def test_publish_happy_path_pushes_and_opens_one_draft(self):
        sha = self.fix()
        body = self.body(GOOD_BODY.format(sha=sha))
        out = triage.publish("fastapi-sample", self.clone, self.root, "fix(probe): accept running", body)
        self.assertEqual(out, "PR_DRAFT : https://github.com/AlbanAndrieu/fastapi-sample/pull/999")
        self.assertEqual(sh(self.clone, "git", "ls-remote", "origin", "openclaw/daily-20261216-probe").split()[0], sha)
        self.assertIn("pr create --draft --base master", (self.fake / "gh.calls").read_text())
        self.assertEqual(triage.load(self.root / "publish-ok.json")["sha"], sha)


class PrGuardAndWrapper(Repo):
    """Points 1 à 4 aussi quand le modèle contourne `publish` par `gh pr create`."""

    def guard(self, body):
        os.chdir(self.clone)
        self.addCleanup(os.chdir, ROOT)
        return triage.pr_guard(str(body), self.clone)

    def test_daily_branch_without_publish_receipt_is_refused(self):
        sha = self.fix()
        reasons = self.guard(self.body(GOOD_BODY.format(sha=sha)))
        self.assertEqual(reasons, ["PUBLISH_REQUIS : passer par pass-triage publish fastapi-sample"])

    def test_skip_ci_and_instructions_body_are_refused(self):
        self.fix("fix: x [skip ci]")
        reasons = self.guard(self.clone / ".github/instructions/code-review-generic.instructions.md")
        for code in ("CORPS_INSTRUCTIONS", "SKIP_CI", "PUBLISH_REQUIS"):
            with self.subTest(code=code):
                self.assertTrue(any(r.startswith(code) for r in reasons), reasons)

    def wrapper(self, *argv, guard_rc=0):
        fake_gh = self.dir / "real-gh"
        fake_gh.write_text('#!/bin/sh\necho "$@"\n')
        fake_gh.chmod(0o755)
        fake_triage = self.dir / "pass-triage"
        fake_triage.write_text(f"import sys\nsys.exit({guard_rc})\n")
        script = self.dir / "gh-wrapper.sh"
        script.write_text((ROOT / "deploy/truenas/devbox/gh-wrapper.sh").read_text()
                          .replace("/usr/bin/gh", str(fake_gh)).replace("/home/coder/bin/pass-triage", str(fake_triage)))
        return subprocess.run(["sh", str(script), *argv], capture_output=True, text=True, check=False)

    def test_wrapper_requires_a_checked_body_file(self):
        for argv in (("pr", "create", "--title", "t"), ("pr", "create", "--title", "t", "--body", "x"),
                     ("pr", "create", "--fill"), ("pr", "create", "--body=x", "--body-file", "b.md")):
            with self.subTest(argv=argv):
                run = self.wrapper(*argv)
                self.assertEqual((run.returncode, run.stdout), (1, ""))
        run = self.wrapper("pr", "create", "--title", "t", "--body-file", "b.md", guard_rc=1)
        self.assertEqual((run.returncode, run.stdout), (1, ""))

    def test_wrapper_passes_a_guarded_body_as_draft(self):
        self.assertEqual(self.wrapper("pr", "create", "--title", "t", "-F", "b.md").stdout,
                         "pr create --draft --title t -F b.md\n")
        self.assertEqual(self.wrapper("pr", "create", "-d", "--body-file=b.md").stdout,
                         "pr create -d --body-file=b.md\n")


# Faux pre-commit : end-of-file-fixer corrige et échoue sur un fichier sans saut de ligne final.
# Hors `run` (hook-impl d'un modèle git global du poste) : configuration vide, rien à faire.
FAKE_PRE_COMMIT = """#!/bin/sh
[ "$1" = run ] || exit 0
echo "$@" >> "$FAKE/pre-commit.calls"
shift 3
for f in "$@"; do
  if [ -s "$f" ] && [ "$(tail -c1 "$f" | od -An -c | tr -d ' ')" != '\\n' ]; then
    echo >> "$f"; echo "fix end of files.........................................................Failed"; exit 1
  fi
done
echo "fix end of files.........................................................Passed"
"""


class Fastapi576(Repo):
    """fastapi-sample#576 (18/12) : end-of-file-fixer rouge en CI, preuves d'un autre SHA."""

    def setUp(self):
        super().setUp()
        (self.bin / "pre-commit").write_text(FAKE_PRE_COMMIT)
        (self.bin / "pre-commit").chmod(0o755)
        self.write(".pre-commit-config.yaml", "repos: []\n")
        self.base = self.commit("chore: hooks")
        sh(self.clone, "git", "push", "-q", "origin", "HEAD:master")  # la configuration vient de master

    def test_failing_hook_is_refused_and_the_tree_restored(self):
        self.write("nabla/probe.py", "STATE = 'ok'  # FIXED")
        sha = self.commit("fix: probe")
        self.assertEqual(triage.pre_commit(self.clone, self.base), "PRE_COMMIT : FAIL (fix end of files)")
        self.assertTrue(triage.clean(self.clone))
        self.assertEqual(sh(self.clone, "git", "rev-parse", "HEAD"), sha)
        self.assertIn("--files nabla/probe.py", (self.fake / "pre-commit.calls").read_text())

    def test_publish_runs_the_hooks_before_any_push(self):
        self.write("nabla/probe.py", "STATE = 'ok'  # FIXED")
        self.write("tests/test_probe.py", "def test_probe(): assert 'FIXED'\n")
        sha = self.commit("fix: probe")
        out = triage.publish("fastapi-sample", self.clone, self.root, "fix(probe): x", self.body(GOOD_BODY.format(sha=sha)))
        self.assertIn("PRE_COMMIT : FAIL", out)
        self.assertFalse((self.fake / "gh.calls").exists())

    def test_clean_files_pass_and_a_dirty_tree_is_not_touched(self):
        self.fix()
        self.assertIsNone(triage.pre_commit(self.clone, self.base))
        self.write("nabla/wip.py", "x = 1")
        self.assertEqual(triage.pre_commit(self.clone, self.base), "PRE_COMMIT : arbre non commité")
        self.assertTrue((self.clone / "nabla/wip.py").exists())

    def test_missing_pre_commit_is_not_run_not_pass(self):
        self.fix()
        (self.bin / "pre-commit").unlink()
        os.environ["PATH"] = str(self.bin) + ":/usr/bin:/bin"
        self.assertEqual(triage.pre_commit(self.clone, self.base), "PRE_COMMIT : NOT_RUN (pre-commit absent)")

    def test_file_level_noqa_is_refused_line_level_passes(self):
        self.write("nabla/probe.py", "STATE = 'ok'  # noqa: E501\n")
        self.commit("fix: line")
        self.assertEqual(triage.publish_violations("fastapi-sample", self.clone, self.base), [])
        for header in ("# ruff: noqa", "# ruff: noqa: E501", "#flake8: NOQA"):
            with self.subTest(header=header):
                self.write("nabla/probe.py", header + "\nSTATE = 'ok'\n")
                self.commit("fix: silence")
                self.assertTrue(any(r.startswith("NOQA_FICHIER") for r in
                                    triage.publish_violations("fastapi-sample", self.clone, self.base)))

    def test_evidence_on_another_sha_is_refused(self):
        sha = self.fix()
        stale = GOOD_BODY.format(sha=sha).replace("runtime : NOT_RUN.", "CodeQL : PASS sur 415ba08.")
        self.assertEqual([r for r in triage.body_violations(stale, sha) if r.startswith("CORPS_PREUVE")],
                         ["CORPS_PREUVE_PÉRIMÉE : PASS cité sur 415ba08 au lieu du HEAD"])
        elsewhere = "## Résumé\n\nHEAD " + sha + "\n\n## Preuves\n\nPASS\n\n## Risque de fusion\n\nfaible\n"
        self.assertIn("CORPS_PREUVES : la section Preuves doit citer le HEAD et ses statuts",
                      triage.body_violations(elsewhere, sha))


class OwnerToken(unittest.TestCase):
    """Point 5 : #559 ouverte sous AlbanAndrieu, 41 s après le commit d'openclaw-coder."""

    def test_owner_token_finding_and_app_remedy_are_documented(self):
        doc = " ".join((ROOT / "docs/coder-agent.md").read_text(encoding="utf-8").split())
        for marker in ("fastapi-sample#559", "jeton fine-grained du propriétaire", "App **non créée**",
                       "rotation reste au propriétaire"):
            with self.subTest(marker=marker):
                self.assertIn(marker, doc)

    def test_daily_job_publishes_only_through_the_engine(self):
        message = (ROOT / "policies/cron/fastapi-sample-daily-improvement.message.md").read_text(encoding="utf-8")
        self.assertIn("/home/coder/bin/pass-triage publish fastapi-sample", message)
        self.assertIn("Ne lance ni `git push` ni `gh pr create` toi-même", message)


if __name__ == "__main__":
    unittest.main()
