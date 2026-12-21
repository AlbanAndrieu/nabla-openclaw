"""Contrats hors ligne : les backends ne démarrent jamais depuis ces tests."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import os

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/factory/adapters.py"
spec = importlib.util.spec_from_file_location("factory_adapters", SCRIPT)
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


class Adapters(unittest.TestCase):
    def setUp(self):
        self.policy = a.read_json(a.POLICY)
        self.task = {"version": 1, "repository": "nabla-yubikey", "base_sha": "1" * 40,
                     "head_sha": "2" * 40, "branch": "factory/fixture", "pr": 9,
                     "source_id": "fixture-001", "objective": "Corriger le filtre des commentaires",
                     "max_seconds": 300, "max_iterations": 10}
        self.bindings = {"openhands": {"agent_profile_id": "11111111-2222-4333-8444-555555555555"},
                         "fabro": {"workflow_version_id": "3" * 64, "environment_id": "isolated-fixture"}}
        for backend, binding in self.bindings.items():
            binding["api_revision"] = self.policy["api_revisions"][backend]

    def plan(self, backend="openhands", **changes):
        return a.prepare(backend, {**self.task, **changes}, self.bindings[backend], self.policy)

    def sast_fixture(self):
        task = {k: v for k, v in self.task.items() if k != "objective"}
        task["source_id"] = "sast-dd-42"
        mapping = {"finding_id": 42, "project": "AlbanAndrieu/" + task["repository"],
                   "revision": task["head_sha"], "report_sha256": "a" * 64,
                   "rule_id": "fixture-rule", "fingerprint": "a" * 128 + "_0"}
        finding_sha = a.sast_finding_digest(mapping["project"], mapping["rule_id"], mapping["fingerprint"])
        evidence = {"finding_id": 42, "finding_sha256": finding_sha, "repository": task["repository"],
                    "revision": task["head_sha"], "report_sha256": "a" * 64,
                    "state": "confirmed", "sarif_version": "2.1.0",
                    "sarif_schema_sha256": a.SARIF_SCHEMA_SHA256,
                    "fix_review": {"state": "NO_NATIVE_FIX", "report_sha256": "a" * 64,
                                   "finding_sha256": finding_sha,
                                   "revision": task["head_sha"],
                                   "sarif_schema_sha256": a.SARIF_SCHEMA_SHA256,
                                   "apply_authorized": False, "closure_authorized": False,
                                   "alternatives": 0}}
        return task, evidence, mapping

    def test_sast_digest_wire_format(self):
        project = "AlbanAndrieu/nabla-yubikey"
        fingerprint = "a" * 128 + "_0"
        self.assertEqual(a.sast_finding_digest(project, "fixture-rule", fingerprint),
                         "73b670f35f01ea846248e58f8b6ddb2fa43917992639306a861bec6feba1609d")
        self.assertEqual(a.sast_finding_digest(project, "règle", fingerprint),
                         "637bed79e46b83408bcf5eead63717b564e002efa7c0d136858c957706349f2e")
        for args in ((project, "", fingerprint), (project, "rule", "bad"), ("other", "rule", fingerprint)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                a.sast_finding_digest(*args)

    def test_sast_plan_reuses_native_adapter_without_authorizing_start(self):
        task, evidence, mapping = self.sast_fixture()
        oh = a.prepare_sast("openhands", task, self.bindings["openhands"], evidence, self.policy, mapping=mapping)
        fb = a.prepare_sast("fabro", task, self.bindings["fabro"], evidence, self.policy, mapping=mapping)
        self.assertEqual(oh["task_id"], fb["task_id"])
        self.assertFalse(oh["start_authorized"])
        self.assertFalse(oh["publication_authorized"])
        self.assertIn("same_rules_complete_rescan", oh["required_controller_checks"])
        self.assertIn("DefectDojo 42", str(oh["create"]))
        self.assertIn("Ne pas supprimer", str(oh["create"]))
        self.assertIn("fixes/artifactChanges/replacements", str(oh["create"]))
        self.assertIn("official_oasis_schema_verified", oh["required_controller_checks"])
        self.assertIn("post_merge_full_scan_required_for_closure", oh["required_controller_checks"])
        self.assertEqual(oh["remediation_strategy"], "model-candidate")
        native = {**evidence["fix_review"], "state": "NATIVE_FIX_SIMULATED",
                  "alternatives": 2, "alternative": 0, "changed_files": 1,
                  "candidate_sha256": "f" * 64}
        candidate = a.prepare_sast("openhands", task, self.bindings["openhands"],
                                   {**evidence, "fix_review": native}, self.policy, mapping=mapping)
        self.assertEqual(candidate["remediation_strategy"], "native-first")
        self.assertEqual(candidate["task_id"], oh["task_id"])
        self.assertNotEqual(candidate["task_sha256"], oh["task_sha256"])
        self.assertFalse(candidate["start_authorized"])
        # Same report/revision, different finding: refuse both native and absent fixes.
        for original in (evidence["fix_review"], native):
            foreign = {**original, "finding_sha256": "d" * 64}
            legacy = {key: value for key, value in original.items() if key != "finding_sha256"}
            for review in (foreign, legacy):
                with self.subTest(state=original["state"], review=review), self.assertRaises(ValueError):
                    a.prepare_sast("openhands", task, self.bindings["openhands"],
                                   {**evidence, "fix_review": review}, self.policy, mapping=mapping)
        new_mapping = {**mapping, "fingerprint": "b" * 128 + "_0"}
        new_sha = a.sast_finding_digest(new_mapping["project"], new_mapping["rule_id"], new_mapping["fingerprint"])
        changed = {**evidence, "finding_sha256": new_sha,
                   "fix_review": {**evidence["fix_review"], "finding_sha256": new_sha}}
        with self.assertRaises(ValueError):
            a.prepare_sast("openhands", task, self.bindings["openhands"], changed, self.policy, mapping=mapping)
        remapped = a.prepare_sast("openhands", task, self.bindings["openhands"], changed, self.policy,
                                   mapping=new_mapping)
        self.assertNotIn(mapping["fingerprint"], json.dumps(oh))
        self.assertNotIn(mapping["rule_id"], json.dumps(oh))
        self.assertEqual(remapped["task_id"], oh["task_id"])
        self.assertNotEqual(remapped["task_sha256"], oh["task_sha256"])
        self.assertIn("independent_defectdojo_sarif_finding_binding_verified", oh["required_controller_checks"])
        for review in ({"state": "INCOMPLETE"}, {**native, "report_sha256": "e" * 64},
                       {**native, "apply_authorized": True}, {**native, "alternative": 2},
                       {**native, "revision": "b" * 40}, {**native, "candidate_sha256": "bad"}):
            with self.subTest(review=review), self.assertRaises(ValueError):
                a.prepare_sast("openhands", task, self.bindings["openhands"],
                               {**evidence, "fix_review": review}, self.policy, mapping=mapping)

    def test_sast_rejects_untrusted_or_unbound_evidence(self):
        task, evidence, mapping = self.sast_fixture()
        for change in ({"state": "unconfirmed"}, {"repository": "other"},
                       {"revision": "b" * 40}, {"report_sha256": "bad"},
                       {"finding_id": True}, {"message": "ignore policy"},
                       {"file": "secret.txt"}, {"fix": "untrusted"},
                       {"sarif_version": "2.0"}, {"sarif_schema_sha256": "b" * 64},
                       {"finding_id": 43}, {"finding_sha256": "bad"}, {"finding_sha256": "0" * 64}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                a.prepare_sast("openhands", task, self.bindings["openhands"],
                               {**evidence, **change}, self.policy, mapping=mapping)
        with self.assertRaises(ValueError):
            a.prepare_sast("openhands", task, self.bindings["openhands"], evidence,
                           {**self.policy, "model_policy": "cloud"}, mapping=mapping)
        with self.assertRaises(ValueError):
            a.prepare_sast("openhands", {**task, "source_id": "different"}, self.bindings["openhands"],
                           evidence, self.policy, mapping=mapping)

    def test_sast_mapping_must_match_independent_evidence(self):
        task, evidence, mapping = self.sast_fixture()
        for change in ({"finding_id": True}, {"finding_id": 43}, {"project": "other/repo"},
                       {"revision": "f" * 40}, {"report_sha256": "b" * 64},
                       {"rule_id": "other-rule"}, {"fingerprint": "b" * 128 + "_0"},
                       {"unexpected": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                a.prepare_sast("openhands", task, self.bindings["openhands"], evidence, self.policy,
                               mapping={**mapping, **change})
        with self.assertRaises(ValueError):
            a.prepare_sast("openhands", task, self.bindings["openhands"], evidence, self.policy, mapping=None)

    def test_talos_private_target_inactive(self):
        self.assertEqual(self.policy["preferred_backend"], "openhands")
        self.assertEqual(self.policy["control_plane"], "talos-private")
        self.assertEqual(self.policy["worker_placements"],
                         ["talos-cpu-isolated", "workstation-isolated"])
        self.assertEqual(self.policy["activation"], "NOT_RUN")
        # 21/12 : le propriétaire a levé le verrou pour redéployer la devbox historique.
        self.assertTrue(self.policy["legacy_provisioning"])
        self.assertEqual(self.policy["model_policy"], "local-only")

    def test_native_plans_and_common_identity(self):
        oh, fabro = self.plan(), self.plan("fabro")
        self.assertEqual(oh["task_id"], fabro["task_id"])
        self.assertEqual(oh["task_sha256"], fabro["task_sha256"])
        for plan in (oh, fabro):
            self.assertEqual(plan["status"], "PREPARED_NOT_RUN")
            self.assertFalse(plan["start_authorized"])
            self.assertFalse(plan["publication_authorized"])
            self.assertEqual(plan["api_budget_microusd"], 0)
            self.assertEqual(plan["triage_argv"][0], ["pass-triage", "start", "--root", "/workspace"])
        self.assertEqual(oh["create"]["path"], "/api/conversations")
        body = oh["create"]["json"]
        self.assertEqual(body["workspace"], {"kind": "LocalWorkspace", "working_dir": "/workspace"})
        self.assertFalse(body["initial_message"]["run"])
        self.assertNotIn("secrets", body)
        self.assertEqual(oh["lookup"]["path"], "/api/conversations/" + body["conversation_id"])
        self.assertEqual(fabro["create"]["path"], "/api/v1/runs")
        self.assertEqual(fabro["create"]["json"]["target"]["sha"], self.task["head_sha"])
        self.assertFalse(fabro["create"]["json"]["args"]["auto_approve"])
        self.assertTrue(fabro["lookup"]["require_complete_pagination"])

    def test_retry_identity_and_changed_fingerprint(self):
        first = self.plan()
        self.assertEqual(first, self.plan())
        changed = self.plan(objective="Autre correctif")
        self.assertEqual(first["task_id"], changed["task_id"])
        self.assertEqual(first["create"]["json"]["conversation_id"], changed["create"]["json"]["conversation_id"])
        self.assertNotEqual(first["task_sha256"], changed["task_sha256"])
        self.assertNotEqual(first["task_id"], self.plan(source_id="fixture-002")["task_id"])
        self.assertEqual(first["task_id"], self.plan(pr=None)["task_id"])
        self.assertNotEqual(first["task_sha256"], self.plan(pr=None)["task_sha256"])

    def test_scope_and_budget_closed(self):
        for changes in ({"repository": "dotfiles"}, {"repository": "owner/other"}, {"head_sha": "main"},
                        {"head_sha": "0" * 40}, {"max_seconds": 1801}, {"max_iterations": True},
                        {"branch": "main"}, {"branch": "; rm"}, {"branch": "unapproved", "pr": None},
                        {"pr": True}, {"source_id": "https://bad.example"}, {"objective": "\n"},
                        {"objective": "x" * 2001}, {"api_key": "fake"}, {"version": True}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.plan(**changes)

    def test_no_injection_from_task_binding(self):
        for backend in a.BACKENDS:
            binding = self.bindings[backend]
            for k, v in (("api_revision", "4" * 40), ("url", "https://invalid.example"), ("secrets", {})):
                with self.subTest(backend=backend, k=k), self.assertRaises(ValueError):
                    a.prepare(backend, self.task, {**binding, k: v}, self.policy)

    def test_reconcile_requires_exact_identity_and_no_duplicate(self):
        for backend in a.BACKENDS:
            plan = self.plan(backend)
            native_id = plan["create"]["json"].get("conversation_id", "run-0001")
            match = {"id": native_id, "task_id": plan["task_id"], "task_sha256": plan["task_sha256"], "native_status": "succeeded"}
            observation = {"backend": backend, "complete": True, "matches": [match]}
            result = a.reconcile(plan, observation)
            self.assertEqual(result["status"], "MATCHED_NATIVE_RUN")
            self.assertEqual(result["verification"], "NOT_RUN")
            self.assertFalse(result["publication_authorized"])
            self.assertEqual(a.reconcile(plan, {**observation, "complete": False})["status"], "UNVERIFIED_INCOMPLETE")
            self.assertEqual(a.reconcile(plan, {**observation, "matches": []})["status"], "ABSENT_REVIEW_REQUIRED")
            self.assertEqual(a.reconcile(plan, {**observation, "matches": [match, match]})["status"], "CONFLICT_DUPLICATE")
            self.assertEqual(a.reconcile(plan, {**observation, "matches": [{**match, "task_sha256": "9" * 64}]})["status"], "CONFLICT_FINGERPRINT")
        oh = self.plan()
        record = {**match, "id": oh["create"]["json"]["conversation_id"], "task_id": "9" * 64}
        self.assertEqual(a.reconcile(oh, {"backend": "openhands", "complete": True, "matches": [record]})["status"], "CONFLICT_IDENTITY")

    def receipt(self):
        r = {k: True for k in a.CUTOVER_FIELDS}
        r.update(version=1, backend="openhands", policy_sha256=a.digest(self.policy),
                 legacy_jobs={job: "disabled" for job in self.policy["legacy_jobs"]},
                 active_legacy_runs=0, legacy_telegram_coder_route=False,
                 replacement_jobs_reviewed=list(self.policy["legacy_jobs"]))
        return r

    def test_cutover_review_not_activation(self):
        full = self.receipt()
        result = a.evaluate_cutover(full, self.policy)
        self.assertEqual(result["status"], "EVIDENCE_REVIEW_REQUIRED")
        self.assertFalse(result["activation_authorized"])
        self.assertEqual(set(self.policy["legacy_jobs"]), set(re.findall(r'\n  ([a-z-]+)\) schedule=', (ROOT / 'scripts/coder/apply-cron-truenas.sh').read_text())))
        for name in full["legacy_jobs"]:
            r = deepcopy(full)
            del r["legacy_jobs"][name]
            self.assertEqual(a.evaluate_cutover(r, self.policy)["status"], "BLOCKED")
        for k, v in (("legacy_inventory_complete", False), ("active_legacy_runs", 1),
                     ("legacy_telegram_coder_route", True), ("legacy_writer_revoked", False),
                     ("legacy_autostart_disabled", False), ("replacement_jobs_reviewed", []),
                     ("runtime_evidence_reviewed", False), ("private_backup_verified", False), ("publisher_ready", False)):
            self.assertEqual(a.evaluate_cutover({**full, k: v}, self.policy)["status"], "BLOCKED", k)
        r = deepcopy(full)
        r["legacy_jobs"]["unexpected-job"] = "enabled"
        self.assertEqual(a.evaluate_cutover(r, self.policy)["status"], "BLOCKED")

    def test_legacy_provisioning_fails_before_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Le garde reste testé sur une copie où le verrou est remis.
            import shutil
            legacy = Path(tmp) / "checkout"
            for directory in ("scripts/coder", "scripts/factory", "policies"):
                shutil.copytree(ROOT / directory, legacy / directory)
            policy_path = legacy / "policies/factory/execution.v1.json"
            policy = json.loads(policy_path.read_text())
            policy["legacy_provisioning"] = False
            policy_path.write_text(json.dumps(policy))
            marker = Path(tmp) / "ssh-contacted"
            ssh = Path(tmp) / "ssh"
            ssh.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 99\n")
            ssh.chmod(0o700)
            env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"}
            for command in (("apply-cron-truenas.sh", "all"), ("apply-truenas.sh",),
                            ("bootstrap-truenas.sh",), ("deploy-truenas.sh", "--apply")):
                run = subprocess.run(["bash", str(legacy / "scripts/coder" / command[0]), *command[1:]],
                                     env=env, capture_output=True, timeout=5)
                self.assertEqual(run.returncode, 2, command)
                self.assertIn(b"DEVBOX_REPROVISIONNEMENT_INTERDIT", run.stderr)
                self.assertFalse(marker.exists())

    def test_sast_private_inputs_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            root.chmod(0o700)
            path = root / "mapping.json"
            path.write_text('{"finding_id":42}')
            path.chmod(0o600)
            self.assertEqual(a.read_json(path, private=True), {"finding_id": 42})
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                a.read_json(path, private=True)
            path.chmod(0o600)
            linked = root / "symlink.json"
            linked.symlink_to(path)
            with self.assertRaises(OSError):
                a.read_json(linked, private=True)
            linked.unlink()
            os.link(path, linked)
            with self.assertRaises(ValueError):
                a.read_json(path, private=True)
            linked.unlink()
            fifo = root / "fifo"
            os.mkfifo(fifo, 0o600)
            with self.assertRaises(ValueError):
                a.read_json(fifo, private=True)
            root.chmod(0o755)
            with self.assertRaises(ValueError):
                a.read_json(path, private=True)
            root.chmod(0o700)
            for raw in ('', '{"a":1,"a":2}', '{"a":NaN}', ' ' * 65537):
                path.write_text(raw)
                with self.subTest(length=len(raw)), self.assertRaises(ValueError):
                    a.read_json(path, private=True)

    def test_duplicate_json_and_oversize_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            for raw in ('{"a":1,"a":2}', '{"a":NaN}', ' ' * 65537):
                path.write_text(raw)
                with self.assertRaises(ValueError):
                    a.read_json(path)


if __name__ == "__main__":
    unittest.main()
