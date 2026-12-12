"""Contrats hors réseau du contrôleur SF-04 : aucun serveur réel."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("factory_create", ROOT / "scripts/factory/openhands_create.py")
c = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(c)


class Create(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        cid = "11111111-2222-4333-8444-555555555555"
        tags = {"nablataskid": "1" * 64, "nablatasksha256": "2" * 64}
        self.plan = {"backend": "openhands", "status": "PREPARED_NOT_RUN", "task_id": "1" * 64,
                     "task_sha256": "2" * 64, "start_authorized": False, "publication_authorized": False,
                     "lookup": {"path": f"/api/conversations/{cid}"},
                     "create": {"method": "POST", "path": "/api/conversations", "json": {
                         "conversation_id": cid, "agent_profile_id": cid, "max_iterations": 10,
                         "workspace": {"kind": "LocalWorkspace", "working_dir": "/workspace"},
                         "worktree": False, "tags": tags, "initial_message": {"content": "fixture"}, "run": False}}}
        self.authorize = Mock(return_value=True)
        self.lookup = Mock(side_effect=[{"status": "ABSENT_REVIEW_REQUIRED"}, {"status": "MATCHED_NATIVE_RUN"}])
        self.submit = Mock()

    def attempt(self):
        return c.attempt(self.plan, "nabla-yubikey", self.directory, authorize=self.authorize,
                         lookup=self.lookup, reconcile=lambda plan, observation: observation, submit=self.submit)

    def test_create_without_message_and_no_retry(self):
        self.assertEqual(self.attempt(), "CREATION_OBSERVED_REVIEW_REQUIRED")
        request = self.submit.call_args.args[0]
        self.assertIsNone(request["json"]["initial_message"])
        self.assertNotIn("run", request["json"])
        self.assertNotIn("fixture", json.dumps(request))
        self.assertEqual(self.attempt(), "RESERVATION_REVIEW_REQUIRED")
        self.submit.assert_called_once()
        self.assertEqual(self.lookup.call_count, 2)

    def test_refused_admission_no_side_effect(self):
        self.authorize.return_value = False
        self.assertEqual(self.attempt(), "ADMISSION_REFUSED")
        self.lookup.assert_not_called()
        self.submit.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_incomplete_or_existing_never_posts(self):
        for status in ("UNVERIFIED_INCOMPLETE", "CONFLICT_IDENTITY", "MATCHED_NATIVE_RUN"):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                self.directory = Path(directory)
                self.lookup.side_effect = [{"status": status}]
                self.assertEqual(self.attempt(), status)
                self.submit.assert_not_called()

    def test_timeout_keeps_reservation(self):
        self.submit.side_effect = TimeoutError()
        self.assertEqual(self.attempt(), "AMBIGUOUS_REVIEW_REQUIRED")
        self.assertEqual(self.attempt(), "RESERVATION_REVIEW_REQUIRED")
        self.submit.assert_called_once()
        marker = self.directory / "nabla-yubikey.pending"
        self.assertEqual(marker.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(marker.read_text())["task_id"], self.plan["task_id"])

    def test_reservation_excludes_other_task_same_repo(self):
        self.assertTrue(c.reserve(self.directory, "nabla-yubikey", self.plan))
        self.assertFalse(c.reserve(self.directory, "nabla-yubikey", {**self.plan, "task_id": "3" * 64}))

    def test_non_private_directory_refused(self):
        self.directory.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "REPERTOIRE_NON_PRIVE"):
            self.attempt()
        self.submit.assert_not_called()

    def test_unexpected_path_refused_before_admission(self):
        self.plan["create"]["path"] = "/api/conversations/other/run"
        with self.assertRaisesRegex(ValueError, "PLAN_INVALIDE"):
            self.attempt()
        self.authorize.assert_not_called()

    def test_after_absent_not_success(self):
        self.lookup.side_effect = [{"status": "ABSENT_REVIEW_REQUIRED"}] * 2
        self.assertEqual(self.attempt(), "AMBIGUOUS_REVIEW_REQUIRED")
        self.submit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
