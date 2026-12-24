"""Tests hermétiques de scripts/coder/pass-gate.sh : OpenHands n'est appelé qu'avec un item."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GATE = Path(__file__).resolve().parents[1] / "scripts/coder/pass-gate.sh"
ITEM = f"""DÉLÉGATION nabla-compose | base {'b' * 40} | CI master : verte
ITEM : TASK alerting-2-1
CLÉ : alerting-2-1 {'d' * 64}
BRANCHE : openhands/alerting-2-1
BASE : master
SOURCE : openspec/changes/alerting/tasks.md
CONTENU :
- [ ] 2.1 [hors-ligne] règle Suricata `$(touch pwned)`"""


class PassGate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.clone = self.work / "nabla-compose"
        self.clone.mkdir()
        bin_dir = self.work / "bin"
        bin_dir.mkdir()
        self.calls, self.acks = self.work / "calls.txt", self.work / "acks.txt"
        engine = self.work / "engine.py"
        engine.write_text("import os,sys\nif '--ack' in sys.argv: open(os.environ['FAKE_ACKS'],'a').write(' '.join(sys.argv[1:])+'\\n')\n"
                          "else:\n  print(os.environ['FAKE_OUT']); sys.exit(int(os.environ.get('FAKE_RC','0')))\n")
        self.launcher = self.work / "launcher.sh"
        self.launch("OPENHANDS_CONVERSATION=c1\nOPENHANDS_STATUS=finished")
        (bin_dir / "gh").write_text(
            # Tête lue dans un fichier : le lanceur simulé la change quand il « pousse ».
            f"#!/bin/sh\n[ -e {self.work}/head ] || exit 0\necho https://github.com/AlbanAndrieu/nabla-compose/pull/9 $(cat {self.work}/head)\n")
        (bin_dir / "claude").write_text(f"#!/bin/sh\ntouch {self.work}/claude-called\n")
        self.balance("9.5")
        for tool in bin_dir.iterdir():
            tool.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "PASS_TRIAGE": str(engine),
                    "PASS_GATE_LOG_DIR": str(self.work / "logs"), "PASS_GATE_LAUNCHER": str(self.launcher),
                    "PASS_GATE_ENV": str(self.work / "env"), "FAKE_CALLS": str(self.calls), "FAKE_ACKS": str(self.acks)}
        (self.work / "env").write_text("CLAUDE_CODE_OAUTH_TOKEN=fixture\n")
        self.env.pop("PASS_GATE_DRY_RUN", None)
        self.env["PASS_GATE_AUTOFIX"] = "0"  # jamais de clone GitHub dans les tests ; un test dédié l'active

    def launch(self, output, rc=0, guard="# modèle Claude refusé", push="b"):
        self.launcher.write_text(f"{guard}\ncat \"$1\" >>\"$FAKE_CALLS\"\necho \"ITER=$2 TOKEN=${{CLAUDE_CODE_OAUTH_TOKEN:-absent}}\" >>\"$FAKE_CALLS\"\n"
                                 f"printf '%s\\n' '{output}'\n{f'echo {push} >{self.work}/head' if push else ''}\nexit {rc}\n")

    def balance(self, usd):
        """Solde de la clé rendu par le faux Prometheus ; None = injoignable (jamais le LAN dans les tests)."""
        curl = self.work / "bin/curl"
        curl.write_text("#!/bin/sh\nexit 7\n" if usd is None else
                        "#!/bin/sh\necho '" + json.dumps({"data": {"result": [{"value": [0, usd]}] if usd else []}}) + "'\n")
        curl.chmod(0o755)

    def gate(self, out=ITEM, rc=0):
        v = subprocess.run(["bash", str(GATE), str(self.clone)], env={**self.env, "FAKE_OUT": out}, cwd=self.work,
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(v.returncode, rc, v.stderr)
        self.assertFalse((self.work / "claude-called").exists())
        self.log = next((self.work / "logs").glob("pass-gate-*.log")).read_text()
        return self.calls.read_text() if self.calls.exists() else ""

    def test_nothing_to_do_never_calls_the_model(self):
        self.assertEqual(self.gate("ITEM : NONE : rien de nouveau à confier"), "")

    def test_missing_validations_go_to_the_openspec_recette(self):
        # Propriétaire, 23/12 : sans SSH TrueNAS, la validation devient une étape de recette, pas un blocage.
        calls = self.gate()
        self.assertIn("section « ## Recette »", calls)
        self.assertIn("« OWNER_WAIT »", calls)
        self.assertIn("premier commit poussé et PR ouverte au 12e", calls)

    def test_balance_is_read_on_the_key_the_pass_spends(self):
        curl = self.work / "bin/curl"
        curl.write_text(f'#!/bin/sh\necho "$*" >>{self.work}/query\nexit 7\n')
        self.env["PASS_GATE_KEY_ALIAS"] = "openhands-pass"
        self.gate()
        self.assertIn('api_key_alias="openhands-pass"', (self.work / "query").read_text())
        self.assertIn("solde de la clé openhands-pass NOT_RUN", self.log)

    def test_worker_launcher_passes_the_task_and_refuses_claude(self):
        launcher = GATE.with_name("openhands-worker-launcher.sh")
        fake = self.work / "pass.py"
        fake.write_text("import os,sys\nprint(os.environ['OPENHANDS_TARGET'], *sys.argv[1:])\n")
        env = {**self.env, "OPENHANDS_PASS": str(fake), "OPENHANDS_MODEL": "litellm_proxy/gpt-6-astra"}
        env.pop("OPENHANDS_TARGET", None)
        run = lambda **e: subprocess.run(["bash", str(launcher), "t.txt", "40"], env={**env, **e}, capture_output=True, text=True)
        self.assertEqual(run().stdout.strip(), "worker:taloswkws t.txt --max-iterations 40")
        self.assertEqual(run(OPENHANDS_MODEL="claude-sonnet-5-5").returncode, 4)
        self.assertIn("modèle Claude refusé", launcher.read_text())  # garde exigée par pass-gate.sh

    def test_worker_launcher_publishes_the_commit_left_in_the_pod(self):
        # 23/12 : plafond de coût atteint entre le commit et le push, PR jamais ouverte.
        git = lambda *a, d=self.work: subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                                     check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q", "--bare", "-b", "master", "origin.git")
        remote = self.work / "origin.git"
        git("clone", "-q", str(remote), "pod")
        pod = self.work / "pod"
        git("commit", "-q", "--allow-empty", "-m", "base", d=pod)
        git("push", "-q", "origin", "HEAD:master", d=pod)
        (pod / "f").write_text("x")
        git("add", "f", d=pod)
        git("commit", "-q", "-m", "fix: S1", d=pod)
        bin_dir = self.work / "bin"
        (bin_dir / "kubectl").write_text(f"#!/bin/sh\ncase \"$*\" in *'get pods'*) echo pod/agent-server-taloswkws-x;; "
                                         f"*' sh -c '*) while [ $1 != sh ]; do shift; done; sh -c \"$3\" _ {pod};; "
                                         f"*) git -C {pod} bundle create - origin/master..HEAD;; esac\n")
        (bin_dir / "gh").write_text(f"#!/bin/sh\n[ $2 = create ] && echo \"$*\" >{self.work}/pr\n"
                                    f"[ $2 = list ] && [ -e {self.work}/pr ] && echo 9\nexit 0\n")
        for tool in ("kubectl", "gh"):
            (bin_dir / tool).chmod(0o755)
        fake, task = self.work / "pass.py", self.work / "t.txt"
        fake.write_text("raise SystemExit(1)\n")
        (pod / "reste.ts").write_text("y")  # travail non commité au plafond (S5 du 24/12)
        launcher = GATE.with_name("openhands-worker-launcher.sh")
        env = {**self.env, "OPENHANDS_PASS": str(fake), "OPENHANDS_RESCUE_REMOTE": str(remote)}
        env.pop("OPENHANDS_TARGET", None)
        run = lambda: subprocess.run(["bash", str(launcher), str(task)], env=env, capture_output=True, text=True)
        head = "Passe planifiée 20261224T000000 du dépôt GitHub AlbanAndrieu/x, langue : français.\n"
        task.write_text(head + "BRANCHE : master\nBASE : master\n")
        self.assertIn("RATTRAPAGE=rien", run().stdout)  # jamais de push sur la base
        task.write_text(head + "BRANCHE : openhands/s1\nBASE : master\n")
        v = run()
        self.assertEqual(v.returncode, 1, v.stderr)
        self.assertIn("RATTRAPAGE=publié", v.stdout, v.stderr)
        self.assertEqual(git("rev-parse", "openhands/s1", d=remote), git("rev-parse", "HEAD", d=pod))
        self.assertIn("--draft --base master --head openhands/s1 --title wip: tranche interrompue", (self.work / "pr").read_text())
        self.assertEqual(git("show", "--format=", "--name-only", "HEAD", d=pod), "reste.ts")
        self.assertIn("RATTRAPAGE=rien", run().stdout)  # déjà publié
        (self.work / "pr").unlink()
        self.assertIn("RATTRAPAGE=publié", run().stdout)  # branche déjà poussée, PR jamais ouverte
        self.assertTrue((self.work / "pr").exists())

    def test_error_with_a_delivered_pr_is_not_proposed_again(self):
        self.launch("OPENHANDS_CONVERSATION=c1\nOPENHANDS_STATUS=error", rc=1)
        self.gate(rc=1)
        self.assertTrue(self.acks.exists())

    def test_blocked_selection_never_calls_the_model(self):
        self.env["FAKE_RC"] = "2"
        self.assertEqual(self.gate("ITEM : BLOQUÉ : PR ouvertes illisibles", rc=2), "")

    def test_item_goes_to_openhands_by_default_with_delivery_rules(self):
        calls = self.gate()
        self.assertIn("openhands/alerting-2-1", calls)
        self.assertIn("ITER=60 TOKEN=absent", calls)
        self.assertIn("ne bloque jamais la livraison", calls)
        self.assertIn("Décisions différées", calls)
        self.assertIn("$(touch pwned)", calls)  # contenu transmis tel quel, jamais évalué
        self.assertFalse((self.work / "pwned").exists())
        self.assertIn("LIVRAISON=https://github.com/AlbanAndrieu/nabla-compose/pull/9", self.log)
        self.assertIn(f"--ack alerting-2-1 {'d' * 64}", self.acks.read_text())

    def test_failed_conversation_is_proposed_again(self):
        for output in ("", "OPENHANDS_CONVERSATION=c1\nOPENHANDS_STATUS=error"):
            with self.subTest(output=output):
                self.launch(output, rc=1, push="")  # rien de livré
                self.gate(rc=1)
                self.assertFalse(self.acks.exists())
                for old in (self.work / "logs").glob("pass-gate-*"):
                    old.unlink()

    def test_exhausted_key_gets_one_try_a_day_then_waits(self):
        self.balance("0.095")
        probe = self.work / "logs/.openhands-budget-probe"
        self.assertIn("ITER=60", self.gate())  # essai : seul un appel rafraîchit le solde d'une clé remise à zéro
        self.assertTrue(probe.exists())

        def again():
            self.calls.unlink(missing_ok=True)
            self.acks.unlink(missing_ok=True)
            for old in (self.work / "logs").glob("pass-gate-*"):
                old.unlink()
            return self.gate()

        self.assertEqual(again(), "")
        self.assertIn("solde de la clé openhands : 0.095 USD", self.log)
        self.assertFalse(self.acks.exists())  # item non perdu
        os.utime(probe, (0, 0))
        self.assertIn("ITER=60", again())
        self.balance("9.5")
        self.assertIn("ITER=60", again())

    def test_unknown_balance_does_not_stop_the_passes(self):
        for usd in (None, "", "NaN"):
            with self.subTest(usd=usd):
                self.balance(usd)
                self.assertIn("ITER=60", self.gate())
                self.assertIn("solde de la clé openhands NOT_RUN", self.log)
                self.calls.unlink()
                for old in (self.work / "logs").glob("pass-gate-*"):
                    old.unlink()

    def test_existing_pr_without_a_new_commit_is_not_a_delivery(self):
        (self.work / "head").write_text("a\n")  # PR à réparer, déjà ouverte avant la passe
        self.launch("", rc=4, push=None)
        self.gate(rc=4)
        self.assertIn("LIVRAISON=AUCUN_COMMIT", self.log)
        self.assertNotIn("LIVRAISON=https", self.log)

    def test_repaired_pr_with_a_new_head_is_a_delivery(self):
        (self.work / "head").write_text("a\n")
        self.gate()
        self.assertIn("LIVRAISON=https://github.com/AlbanAndrieu/nabla-compose/pull/9", self.log)

    def test_unreadable_github_is_not_run(self):
        (self.work / "bin/gh").write_text("#!/bin/sh\nexit 1\n")
        self.gate()
        self.assertIn("LIVRAISON=NOT_RUN", self.log)

    def test_launcher_without_the_claude_guard_is_refused(self):
        self.launch("OPENHANDS_CONVERSATION=c1", guard="#")
        self.assertEqual(self.gate(rc=3), "")
        self.assertIn("sans refus de Claude", self.log)

    def test_dry_run_only_writes_the_instructions(self):
        self.env["PASS_GATE_DRY_RUN"] = "1"
        self.assertEqual(self.gate(), "")
        self.assertTrue(list((self.work / "logs").glob("pass-gate-*.txt")))

    def test_unknown_or_claude_runner_is_refused(self):
        # Codex aussi (propriétaire, 23/12) : il sert à autre chose que les passes.
        for runner in ("claude", "codex"):
            self.env["PASS_GATE_RUNNER"] = runner
            self.assertEqual(self.gate(rc=2), "")
            self.assertIn(f"moteur {runner} refusé", self.log)

    def test_default_launcher_comes_from_reviewed_master_not_the_worktree(self):
        compose = self.work / "compose"
        g = lambda *a: subprocess.run(["git", "-C", str(compose), *a], check=True, capture_output=True)
        talos = compose / "scripts/talos"
        talos.mkdir(parents=True)
        (talos / "start-openhands-task.sh").write_text(self.launcher.read_text())
        g("init", "-q", "-b", "master")
        g("-c", "user.email=t@e.invalid", "-c", "user.name=t", "commit", "-qam", "x", "--allow-empty")
        g("add", "."); g("-c", "user.email=t@e.invalid", "-c", "user.name=t", "commit", "-qm", "launcher")
        g("update-ref", "refs/remotes/origin/master", "HEAD")
        (talos / "start-openhands-task.sh").write_text("# arbre de travail sans garde\n")
        self.env.pop("PASS_GATE_LAUNCHER")
        self.env["NABLA_COMPOSE_DIR"] = str(compose)
        self.assertIn("ITER=60", self.gate())
        self.assertIn("task_tracker", self.calls.read_text())  # consigne d'économie transmise

    def test_delivered_pr_gets_the_precommit_autofix_pushed(self):
        remote, seed = self.work / "remote.git", self.work / "seed"
        def run(*a, cwd=None):
            return subprocess.run(a, check=True, capture_output=True, text=True, cwd=cwd).stdout
        ident = ("-c", "user.email=t@e.invalid", "-c", "user.name=t")
        run("git", "init", "-q", "--bare", "-b", "master", str(remote))
        run("git", "clone", "-q", str(remote), str(seed))
        (seed / ".pre-commit-config.yaml").write_text("repos: []\n")
        (seed / "a.ts").write_text("x\n")
        run("git", "add", ".", cwd=seed)
        run("git", *ident, "commit", "-qm", "base", cwd=seed)
        run("git", "push", "-q", "origin", "master", cwd=seed)
        run("git", "switch", "-qc", "openhands/alerting-2-1", cwd=seed)
        (seed / "a.ts").write_text("y  \n")
        run("git", *ident, "commit", "-qam", "worker", cwd=seed)
        run("git", "push", "-q", "origin", "openhands/alerting-2-1", cwd=seed)
        (self.work / "bin/pre-commit").write_text("#!/bin/sh\nsed -i 's/ *$//' a.ts\n")
        (self.work / "bin/pre-commit").chmod(0o755)
        self.launch("OPENHANDS_CONVERSATION=c1\nOPENHANDS_STATUS=finished", push="b")
        self.env.update(PASS_GATE_AUTOFIX="1", PASS_GATE_REMOTE=str(remote), GIT_AUTHOR_NAME="t",
                        GIT_AUTHOR_EMAIL="t@e.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e.invalid")
        self.gate()
        self.assertIn("AUTOFIX poussé sur openhands/alerting-2-1", self.log)
        pushed = run("git", "--git-dir", str(remote), "show", "openhands/alerting-2-1:a.ts")
        self.assertEqual(pushed, "y\n")

    def test_gate_has_no_claude_runner(self):
        source = GATE.read_text()
        for word in ("claude -p", "PASS_GATE_MODEL", "PASS_GATE_CODE_MODEL", "sonnet"):
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
