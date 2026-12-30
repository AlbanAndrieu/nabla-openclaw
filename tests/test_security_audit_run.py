"""Offline daily audit persistence, no networks and no target execution."""
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import shlex
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("audit", ROOT / "scripts/coder/security-audit-run.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AuditRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name) / "archive"
        self.day = dt.date(2026, 11, 28)
        self.repo = audit.selected(self.day)
        self.target = Path(self.dir.name) / "checkout"
        self.target.mkdir()
        scope = audit.REPOS[self.repo][0]
        (self.target / scope).mkdir()
        self.sha = "a" * 40
        self.skill = Path(self.dir.name) / "skill"
        self.skill.mkdir()
        self.trusted = patch.object(audit, "checked_skill", return_value={
            "validate-findings.cjs": b"", "validate-coverage-ledger.cjs": b"",
            "report-schema.json": b"{}",
        })
        self.trusted.start()
        self.addCleanup(self.trusted.stop)
        self.git = patch.object(audit, "git", side_effect=lambda _, *a: {
            ("remote", "get-url", "origin"): f"https://github.com/AlbanAndrieu/{self.repo}.git",
            ("rev-parse", "HEAD"): self.sha, ("status", "--porcelain"): "",
        }[a])
        self.git.start()
        self.addCleanup(self.git.stop)

    def prepare(self, day=None):
        return audit.prepare(self.root, day or self.day, self.target, self.skill)

    def fill(self, run, ledger=None, findings=None):
        ledger = ledger if ledger is not None else [{"status": "covered", "local_checks": [
            {"method": "source", "artifact": None}]}]
        for name in audit.FILES:
            p = run / name
            if name == "coverage-ledger.json":
                audit.write_json(p, ledger)
            elif name == "findings.json":
                audit.write_json(p, [] if findings is None else findings)
            else:
                p.write_text("INCOMPLETE", encoding="utf-8")
                p.chmod(0o600)

    def test_rotation_and_one_claim(self):
        self.assertEqual(set(audit.REPOS), {audit.selected(self.day + dt.timedelta(days=i)) for i in range(4)})
        run = Path(self.prepare()["run"])
        self.assertEqual(run.stat().st_mode & 0o777, 0o700)
        self.assertEqual((run / "run-metadata.json").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertFalse((run / "summary.json").exists())

    def test_seal_and_reuse_only_sealed(self):
        run = Path(self.prepare()["run"])
        self.fill(run, findings=[{"verdict": "needs_validation"}] * 2)
        with patch.object(audit.subprocess, "run") as verify:
            summary = audit.finish(self.root, self.day, self.skill)
        self.assertEqual(verify.call_count, 2)
        self.assertEqual(summary["run_status"], "incomplete")
        self.assertEqual(summary["validators"], "PASS")
        self.assertEqual(summary["confirmed_findings"], 0)
        self.assertEqual(summary["needs_validation_findings"], 2)
        self.assertNotIn("target", summary)
        with self.assertRaises(ValueError):
            audit.finish(self.root, self.day, self.skill)
        next_day = self.day + dt.timedelta(days=4)
        next_run = self.prepare(next_day)
        self.assertEqual(next_run["prior_run_paths"], [str(run)])
        self.assertEqual(self.prepare(next_day + dt.timedelta(days=4))["prior_run_paths"], [str(run)])

    def sealed(self, fingerprints=("fp-a", "fp-b")):
        run = Path(self.prepare()["run"])
        self.fill(run, findings=[{"verdict": "needs_validation", "fingerprint": f} for f in fingerprints])
        with patch.object(audit.subprocess, "run"):
            audit.finish(self.root, self.day, self.skill)
        return run

    def verified(self, records):
        path = Path(self.dir.name) / "verified.json"
        path.write_text(json.dumps(records), encoding="utf-8")
        return path

    def test_independent_verification_is_attached_without_touching_the_seal(self):
        run = self.sealed()
        manifest = (run / "manifest.json").read_bytes()
        path = self.verified([{"verdict": "confirmed", "fingerprint": "fp-a"},
                              {"verdict": "rejected", "fingerprint": "fp-b"}])
        with patch.object(audit.subprocess, "run") as validator:
            summary = audit.verify(self.root, self.day, self.skill, path, "openhands:audit-verifier")
        self.assertEqual(validator.call_count, 1)
        self.assertEqual(summary["independent_verification"], "PASS")
        self.assertEqual((summary["confirmed_findings"], summary["rejected_findings"],
                          summary["needs_validation_findings"]), (1, 1, 0))
        self.assertEqual((run / "manifest.json").read_bytes(), manifest)
        self.assertEqual((run / "verification.json").stat().st_mode & 0o777, 0o600)
        # Le run vérifié reste un reçu réutilisable par les audits suivants.
        self.assertEqual(self.prepare(self.day + dt.timedelta(days=4))["prior_run_paths"], [str(run)])
        with self.assertRaises(audit.InvalidContent):
            audit.verify(self.root, self.day, self.skill, path, "openhands:audit-verifier")

    def test_verification_refuses_author_partial_or_extra_verdicts(self):
        run = self.sealed()
        ok = [{"verdict": "confirmed", "fingerprint": "fp-a"},
              {"verdict": "needs_validation", "fingerprint": "fp-b"}]
        cases = {
            "openclaw-coder:coder": ok,
            "openhands": ok,
            "openhands:audit-verifier": ok[:1],
            "openhands:audit-verifier ": ok,
        }
        cases_more = [ok + [{"verdict": "confirmed", "fingerprint": "fp-c"}],
                      [ok[0], ok[0]], [ok[0], {"verdict": "invented", "fingerprint": "fp-b"}]]
        with patch.object(audit.subprocess, "run"):
            for verifier, records in cases.items():
                with self.subTest(verifier=verifier, n=len(records)), self.assertRaises(audit.InvalidContent):
                    audit.verify(self.root, self.day, self.skill, self.verified(records), verifier)
            for records in cases_more:
                with self.subTest(records=records), self.assertRaises(audit.InvalidContent):
                    audit.verify(self.root, self.day, self.skill, self.verified(records), "openhands:audit-verifier")
        self.assertFalse((run / "verification.json").exists())

    def test_verification_needs_an_intact_seal(self):
        path = self.verified([])
        run = Path(self.prepare()["run"])
        with self.assertRaises(audit.InvalidContent):
            audit.verify(self.root, self.day, self.skill, path, "openhands:audit-verifier")
        self.fill(run)
        with patch.object(audit.subprocess, "run"):
            audit.finish(self.root, self.day, self.skill)
        (run / "REPORT.md").chmod(0o600)
        (run / "REPORT.md").write_text("ALTERED", encoding="utf-8")
        with self.assertRaises(ValueError):
            audit.verify(self.root, self.day, self.skill, path, "openhands:audit-verifier")
        self.assertFalse((run / "verification.json").exists())

    def test_corrupt_prior_is_not_reused(self):
        run = Path(self.prepare()["run"])
        self.fill(run)
        with patch.object(audit.subprocess, "run"):
            audit.finish(self.root, self.day, self.skill)
        (run / "REPORT.md").write_text("changed")
        nxt = self.prepare(self.day + dt.timedelta(days=4))
        self.assertEqual(nxt["prior_run_paths"], [])
        self.assertEqual(nxt["prior_invalid_count"], 1)

    def test_finish_names_missing_files(self):
        run = Path(self.prepare()["run"])
        with self.assertRaises(audit.MissingFiles) as raised:
            audit.finish(self.root, self.day, self.skill)
        self.assertEqual(raised.exception.args[0], list(audit.FILES))
        self.assertFalse((run / "summary.json").exists())

    def test_finish_takes_files_written_in_the_workspace(self):
        # 05/12: the write tool is workspace-only, so the agent writes there and finish copies them.
        run = Path(self.prepare()["run"])
        work = Path(self.dir.name) / "workspace" / "audit"
        work.mkdir(parents=True)
        self.fill(work, ledger=[{"status": "planned"}])
        (work / "REPORT.md").unlink()
        (work / "REPORT.md").symlink_to(work / "architecture.md")
        with self.assertRaises(OSError):
            audit.finish(self.root, self.day, self.skill, work)
        (work / "REPORT.md").unlink()
        (work / "REPORT.md").write_text("INCOMPLETE", encoding="utf-8")
        # 06/12: a refused file stays in the workspace with a relayable reason, then is resent.
        with self.assertRaisesRegex(audit.InvalidContent, "still planned"):
            audit.finish(self.root, self.day, self.skill, work)
        self.assertTrue((work / "coverage-ledger.json").exists())
        (work / "coverage-ledger.json").unlink()
        audit.write_json(work / "coverage-ledger.json", [{"status": "deferred"}])
        with patch.object(audit.subprocess, "run"):
            summary = audit.finish(self.root, self.day, self.skill, work)
        self.assertEqual(summary["deferred_units"], 1)
        self.assertEqual(sorted(p.name for p in work.iterdir()), [])
        self.assertEqual(sorted(p.name for p in run.iterdir() if p.name.startswith(".")), [])
        for name in audit.FILES:
            self.assertEqual((run / name).stat().st_mode & 0o777, 0o600)

    def test_telegram_report_is_for_a_human(self):
        summary = {"repo": "nabla-compose", "date": "2026-12-23", "coverage_units": 6, "deferred_units": 1,
                   "needs_validation_findings": 1, "source_ref": "a" * 40, "skill_ref": "b" * 40}
        run = self.root / "nabla-compose" / "run-2026-12-23"
        run.mkdir(parents=True, mode=0o700)
        for leads, expected in (({"status": "OPENGREP_FAILED", "reason": "scan_failed"}, "en panne"),
                                ({"status": "OPENGREP_FAILED", "reason": "pin_mismatch"}, "refusé"),
                                ({"status": "OPENGREP_NOT_PROVISIONED"}, "non installé"),
                                ({"status": "OPENGREP_OK", "total": 4}, "4 indices remontés")):
            (run / "opengrep-leads.json").unlink(missing_ok=True)
            audit.write_json(run / "opengrep-leads.json", leads)
            text = audit.telegram(self.root, summary)
            self.assertIn(expected, text)
            self.assertNotRegex(text, r"[0-9a-f]{40}|OPENGREP_|needs_validation")
        self.assertIn("🔎 1 point suspect à confirmer", text)
        self.assertNotIn("(s)", text)
        self.assertTrue(text.startswith("🟠 **Audit de sécurité · [nabla-compose]"))
        self.assertIn("5 zones de code relues sur 6, 1 reportée à une prochaine nuit", text)
        clean = audit.telegram(self.root, {**summary, "repo": "fastapi-sample", "needs_validation_findings": 0})
        self.assertTrue(clean.startswith("🟢"))
        self.assertIn("résultat illisible", clean)
        self.assertNotIn("DefectDojo", clean)

    def test_content_reason_is_relayed_but_not_private_data(self):
        self.prepare()
        work = Path(self.dir.name) / "audit"
        work.mkdir()
        self.fill(work, ledger=[{"status": "planned", "path": "secret/path.py"}])
        umask = os.umask(0o022)  # main() sets the process umask; restore it for the other tests
        self.addCleanup(os.umask, umask)
        os.umask(umask)
        with patch.object(audit, "today", return_value=self.day), \
                patch.object(audit, "Path", side_effect=lambda p: self.root if p == "/home/coder/security-audit-skill" else Path(p)), \
                patch("sys.argv", ["run", "finish", "--day", self.day.isoformat(), "--skill", str(self.skill), "--from", str(work)]), \
                patch("builtins.print") as out:
            self.assertEqual(audit.main(), 2)
        result = json.loads(out.call_args[0][0])
        self.assertEqual(result["error"], "AUDIT_CONTENT_INVALID")
        self.assertNotIn("secret", result["reason"])

    def test_only_needs_validation_findings_or_target_execution(self):
        run = Path(self.prepare()["run"])
        self.fill(run)
        for verdict in ("confirmed", "rejected"):
            (run / "findings.json").unlink()
            audit.write_json(run / "findings.json", [{"verdict": verdict}])
            with self.assertRaises(ValueError):
                audit.finish(self.root, self.day, self.skill)
            self.assertFalse((run / "summary.json").exists())
        (run / "findings.json").unlink()
        audit.write_json(run / "findings.json", [{"verdict": "needs_validation"}] * 13)
        with self.assertRaises(ValueError):
            audit.finish(self.root, self.day, self.skill)
        (run / "findings.json").unlink()
        audit.write_json(run / "findings.json", [])
        (run / "coverage-ledger.json").unlink()
        audit.write_json(run / "coverage-ledger.json", [{"status": "covered",
                         "local_checks": [{"method": "local", "artifact": "raw"}]}])
        with self.assertRaises(ValueError):
            audit.finish(self.root, self.day, self.skill)

    def test_failed_validator_and_symlink_never_seal(self):
        run = Path(self.prepare()["run"])
        self.fill(run)
        with patch.object(audit.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "node")):
            with self.assertRaisesRegex(audit.InvalidContent, "pinned Cloudflare validator"):
                audit.finish(self.root, self.day, self.skill)
        self.assertFalse((run / "summary.json").exists())
        (run / "REPORT.md").unlink()
        (run / "REPORT.md").symlink_to(run / "architecture.md")
        with self.assertRaises(OSError):
            audit.finish(self.root, self.day, self.skill)

    def test_root_mode_and_symlink_rejected(self):
        self.root.mkdir()
        self.root.chmod(0o755)  # mkdir's mode is masked by the umask (0007 leaves no "other" bit)
        with self.assertRaises(ValueError):
            self.prepare()
        self.root.rmdir()
        self.root.symlink_to(self.target, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.prepare()

    # --- OpenGrep (décision du 20/12) : indices non bloquants, pins lus dans nabla-compose.
    def opengrep_fixture(self, binary=b"BIN", rules=b"rules: []\n", pins=True, bad_sha=False):
        import hashlib
        compose = Path(self.dir.name) / "nabla-compose"
        (compose / "config/security/opengrep").mkdir(parents=True)
        (compose / "config/security/opengrep/rules.yml").write_bytes(rules)
        home = Path(self.dir.name) / "og-home"
        (home / "1.2.3").mkdir(parents=True)
        (home / "1.2.3/opengrep").write_bytes(binary)
        if pins:
            (compose / audit.OPENGREP_PINS).write_text(json.dumps({
                "schemaVersion": 1,
                "scanner": {"version": "1.2.3", "url": "https://example.invalid/og",
                            "sha256": "0" * 64 if bad_sha else hashlib.sha256(binary).hexdigest()},
                "rules": {"source": "x", "commit": "y", "path": "config/security/opengrep/rules.yml",
                          "sha256": hashlib.sha256(rules).hexdigest()}}))
        run = Path(self.dir.name) / "run"
        run.mkdir(mode=0o700)
        git = patch.object(audit, "git", side_effect=lambda path, *a: {
            ("remote", "get-url", "origin"): "https://github.com/AlbanAndrieu/nabla-compose.git",
            ("status", "--porcelain"): ""}[a])
        git.start()
        self.addCleanup(git.stop)
        return run, compose, home

    def leads_file(self, run):
        return json.loads((run / "opengrep-leads.json").read_text())

    def test_opengrep_without_pins_is_not_provisioned(self):
        run, compose, home = self.opengrep_fixture(pins=False)
        with patch.object(audit.subprocess, "run") as scan:
            result = audit.opengrep(run, compose, self.target, ["app"], home)
        scan.assert_not_called()
        self.assertEqual(result["status"], "OPENGREP_NOT_PROVISIONED")
        self.assertEqual(self.leads_file(run)["leads"], [])
        self.assertEqual((run / "opengrep-leads.json").stat().st_mode & 0o777, 0o600)

    def test_opengrep_wrong_sha_is_refused(self):
        run, compose, home = self.opengrep_fixture(bad_sha=True)
        with patch.object(audit.subprocess, "run") as scan:
            result = audit.opengrep(run, compose, self.target, ["app"], home)
        scan.assert_not_called()
        self.assertEqual((result["status"], result["reason"]), ("OPENGREP_FAILED", "pin_mismatch"))
        # Binaire conforme mais règles modifiées dans le clone : même refus, sans scanner.
        import hashlib
        (run / "opengrep-leads.json").unlink()
        (compose / "config/security/opengrep/rules.yml").write_bytes(b"rules: [evil]\n")
        pins = json.loads((compose / audit.OPENGREP_PINS).read_text())
        pins["scanner"]["sha256"] = hashlib.sha256(b"BIN").hexdigest()
        (compose / audit.OPENGREP_PINS).write_text(json.dumps(pins))
        with patch.object(audit.subprocess, "run") as scan:
            result = audit.opengrep(run, compose, self.target, ["app"], home)
        scan.assert_not_called()
        self.assertEqual(result["reason"], "pin_mismatch")

    def test_opengrep_leads_are_minimised(self):
        run, compose, home = self.opengrep_fixture()
        secret = "AKIA_SNIPPET_MUST_NOT_LEAK"
        results = [{"ruleId": f"rule-{i}", "level": "error" if i % 2 else "note",
                    "message": {"text": secret},
                    "locations": [{"physicalLocation": {
                        "artifactLocation": {"uri": f"app/f{i:02}.py"},
                        "region": {"startLine": i + 1, "snippet": {"text": secret}}}}]}
                   for i in range(60)]
        results.append({"ruleId": "outside", "locations": [{"physicalLocation": {
            "artifactLocation": {"uri": "/etc/passwd"}, "region": {"startLine": 1}}}]})

        def fake(cmd, **kw):
            if cmd[0] == "unshare":
                return subprocess.CompletedProcess(cmd, 1)
            self.assertEqual(kw["cwd"], self.target)
            self.assertNotIn("HTTPS_PROXY", kw["env"])
            for flag in ("--no-rewrite-rule-ids", "--sarif"):
                self.assertIn(flag, cmd)
            self.assertNotIn("--metrics=off", cmd)  # refusée par OpenGrep 2.1.0 : code 2, aucun indice
            out = Path(cmd[cmd.index("--output") + 1])
            out.write_text(json.dumps({"runs": [{"results": results}]}))
            return subprocess.CompletedProcess(cmd, 1)
        with patch.object(audit.subprocess, "run", side_effect=fake):
            result = audit.opengrep(run, compose, self.target, ["app"], home)
        self.assertEqual(result, {"status": "OPENGREP_OK", "total": 60, "truncated": True})
        data = self.leads_file(run)
        self.assertEqual(len(data["leads"]), audit.MAX_LEADS)
        self.assertEqual(data["network"], "no-proxy-internal-network")
        self.assertEqual(data["leads"][0]["level"], "error")
        self.assertNotIn(secret, (run / "opengrep-leads.json").read_text())
        for lead in data["leads"]:
            self.assertEqual(set(lead), {"ruleId", "level", "path", "line"})
            self.assertFalse(lead["path"].startswith("/"))
        self.assertEqual((run / "opengrep.sarif").stat().st_mode & 0o777, 0o600)
        self.assertEqual([p.name for p in run.iterdir() if p.name.startswith("opengrep-")], ["opengrep-leads.json"])

    def test_opengrep_failure_does_not_block_prepare(self):
        _, compose, home = self.opengrep_fixture()
        skill = compose / ".agents/skills/security-audit"
        skill.mkdir(parents=True)
        # Faux git par chemin : la cible du jour et le clone nabla-compose.
        with patch.object(audit, "git", side_effect=lambda path, *a: {
                    ("remote", "get-url", "origin"): "https://github.com/AlbanAndrieu/"
                    + ("nabla-compose" if path == compose else self.repo) + ".git",
                    ("rev-parse", "HEAD"): self.sha, ("status", "--porcelain"): ""}[a]), \
                patch.object(audit, "OPENGREP_HOME", home), \
                patch.object(audit.subprocess, "run", return_value=subprocess.CompletedProcess([], 2)):
            result = audit.prepare(self.root, self.day, self.target, skill)
        self.assertEqual(result["opengrep"], {"status": "OPENGREP_FAILED", "reason": "scan_failed",
                                              "total": 0, "truncated": False})
        self.assertEqual(result["run_status"], "incomplete")
        self.assertTrue((Path(result["run"]) / "run-metadata.json").is_file())

    def test_declaration_installs_runner_before_cron(self):
        # Fake SSH records calls and stdin. No LAN contact.
        base = Path(self.dir.name)
        ssh = base / "ssh"
        ssh.write_text("#!/usr/bin/env python3\nimport json, os, sys\n"
                       "with open(os.environ['CALLS'], 'a') as f:\n"
                       "    f.write(json.dumps([sys.argv[1:], sys.stdin.read()]) + '\\n')\n")
        ssh.chmod(0o700)
        calls = base / "calls"
        env = {**os.environ, "PATH": f"{base}:{os.environ['PATH']}",
               "CALLS": str(calls), "CODER_TELEGRAM_GROUP_ID": "-100123456",
               "NABLA_COMPOSE_DIR": str(base / "no-compose")}
        # Le reprovisionnement réel est désormais verrouillé ; exerçons le
        # chemin historique uniquement dans un checkout de fixture explicite.
        import shutil
        legacy = base / "legacy-checkout"
        for directory in ("scripts/coder", "scripts/factory", "policies"):
            shutil.copytree(ROOT / directory, legacy / directory)
        policy_path = legacy / "policies/factory/execution.v1.json"
        policy = json.loads(policy_path.read_text())
        policy["legacy_provisioning"] = True
        policy_path.write_text(json.dumps(policy))
        result = subprocess.run(["bash", str(legacy / "scripts/coder/apply-cron-truenas.sh"),
                                 "security-audit-daily"], env=env, text=True,
                                capture_output=True, timeout=10, check=True)
        records = [json.loads(line) for line in calls.read_text().splitlines()]
        self.assertEqual(len(records), 2)
        cmd = records[0][0][-1]
        args = shlex.split(cmd)
        self.assertEqual(args[-2], "-c")
        compile(args[-1], "<installer>", "exec")
        self.assertEqual(records[0][1], (ROOT / "scripts/coder/security-audit-run.py").read_text())
        self.assertIn("--declaration-key security-audit-daily", records[1][0][-1])
        self.assertIn("Première action obligatoire", records[1][1])
        self.assertIn("declared", result.stdout)
        self.assertIn("opengrep=NOT_PROVISIONED", result.stdout)

        # Pins présents : binaire téléchargé sur la workstation, vérifié puis installé.
        import hashlib
        compose = base / "compose"
        (compose / "config/security").mkdir(parents=True)
        pins = compose / audit.OPENGREP_PINS
        curl = base / "curl"
        curl.write_text("#!/usr/bin/env python3\nimport sys\n"
                        "open(sys.argv[sys.argv.index('-o') + 1], 'wb').write(b'OPENGREP')\n")
        curl.chmod(0o700)
        env["NABLA_COMPOSE_DIR"] = str(compose)
        for sha, ok in (("0" * 64, False), (hashlib.sha256(b"OPENGREP").hexdigest(), True)):
            calls.unlink()
            pins.write_text(json.dumps({"schemaVersion": 1, "scanner": {
                "version": "1.2.3", "url": "https://github.com/opengrep/og", "sha256": sha}}))
            result = subprocess.run(["bash", str(legacy / "scripts/coder/apply-cron-truenas.sh"),
                                     "security-audit-daily"], env=env, text=True,
                                    capture_output=True, timeout=10)
            records = [json.loads(line) for line in calls.read_text().splitlines()]
            if not ok:
                # Empreinte fausse : arrêt avant toute installation du binaire et du cron.
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("opengrep_sha=mismatch", result.stdout)
                self.assertEqual(len(records), 1)
                continue
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(records), 3)
            args = shlex.split(records[1][0][-1])
            self.assertEqual(args[-2:], ["1.2.3", sha])
            compile(args[-3], "<opengrep-installer>", "exec")
            self.assertIn("/home/coder/.local/opengrep", args[-3])
            self.assertEqual(records[1][1], "OPENGREP")

    def test_cron_is_private_and_registered(self):
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text()
        self.assertIn('security-audit-daily) schedule="30 21 * * *" timeout=1500 '
                      'model=litellm-coder/gpt-6-astra ;;', script)
        self.assertIn("for job in security-audit-daily", script)
        self.assertIn("docker exec -i -u 1001:1001 openclaw-devbox", script)
        # 02/12: HOME is the sandbox workspace, so Path.home() lost every run after 24 h.
        runner = (ROOT / "scripts/coder/security-audit-run.py").read_text()
        self.assertIn('root = Path("/home/coder/security-audit-skill")', runner)
        self.assertNotIn("Path.home()", runner.replace("Not Path.home()", ""))
        message = (ROOT / "policies/cron/security-audit-daily.message.md").read_text()
        for marker in ("Aucune autorisation de commit, push", "sessions_spawn", "prepare --day",
                       "finish --day", "--from audit", "AUDIT_CONTENT_INVALID", "findings.json doit être", "aucun verdict indépendant",
                       "opengrep-leads.json", "jamais un finding confirmé", "OPENGREP_NOT_PROVISIONED",
                       "est exactement ce texte"):
            self.assertIn(marker, message)


if __name__ == "__main__":
    unittest.main()
