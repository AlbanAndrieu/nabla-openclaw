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


class CreateWithRealAdapters(unittest.TestCase):
    """Intégration hors réseau : plan de adapters.prepare et vrai reconcile."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("factory_adapters_it", ROOT / "scripts/factory/adapters.py")
        self.a = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.a)
        policy = self.a.read_json(self.a.POLICY)
        task = {"version": 1, "repository": "nabla-yubikey", "base_sha": "1" * 40, "head_sha": "2" * 40,
                "branch": "factory/fixture", "pr": 9, "source_id": "fixture-001",
                "objective": "Corriger le filtre des commentaires", "max_seconds": 600, "max_iterations": 10}
        binding = {"agent_profile_id": "11111111-2222-4333-8444-555555555555",
                   "api_revision": policy["api_revisions"]["openhands"]}
        self.plan = self.a.prepare("openhands", task, binding, policy)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.directory.chmod(0o700)

    def observation(self, *matches, complete=True):
        return {"backend": "openhands", "complete": complete, "matches": list(matches)}

    def native(self, **changes):
        cid = self.plan["create"]["json"]["conversation_id"]
        return {"id": cid, "task_id": self.plan["task_id"], "task_sha256": self.plan["task_sha256"],
                "native_status": "idle", **changes}

    def attempt(self, observations):
        self.submit = Mock()
        return c.attempt(self.plan, "nabla-yubikey", self.directory, authorize=lambda *_: True,
                         lookup=Mock(side_effect=observations), reconcile=self.a.reconcile, submit=self.submit)

    def test_prepared_plan_yields_empty_create_without_objective(self):
        request = c.empty_request(self.plan)
        self.assertIsNone(request["json"]["initial_message"])
        self.assertNotIn("run", request["json"])
        self.assertNotIn("Corriger", json.dumps(request))

    def test_absent_then_observed_is_reported_for_review(self):
        status = self.attempt([self.observation(), self.observation(self.native())])
        self.assertEqual(status, "CREATION_OBSERVED_REVIEW_REQUIRED")
        self.submit.assert_called_once()

    def test_existing_or_incomplete_lookup_never_posts(self):
        for first, expected in ((self.observation(self.native()), "MATCHED_NATIVE_RUN"),
                                (self.observation(complete=False), "UNVERIFIED_INCOMPLETE"),
                                (self.observation(self.native(task_sha256="3" * 64)), "CONFLICT_FINGERPRINT")):
            with self.subTest(expected=expected):
                for marker in self.directory.iterdir():
                    marker.unlink()
                self.assertEqual(self.attempt([first]), expected)
                self.submit.assert_not_called()

    def test_still_absent_after_post_is_ambiguous(self):
        self.assertEqual(self.attempt([self.observation(), self.observation()]), "AMBIGUOUS_REVIEW_REQUIRED")


class SubmitLocal(unittest.TestCase):
    """Transport POST contre un faux serveur 127.0.0.1 : une requête, jamais de retry."""

    @classmethod
    def setUpClass(cls):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading

        class Fake(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                cls.seen.append((self.path, self.headers.get("X-Session-API-Key"), json.loads(raw)))
                self.send_response(cls.code)
                if cls.code == 307:
                    self.send_header("Location", "/redirected")
                self.end_headers()

            def log_message(self, *args):
                pass

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        type(self).seen, type(self).code = [], 201
        CreateWithRealAdapters.setUp(self)  # plan réel de adapters.prepare
        self.request = c.empty_request(self.plan)

    def test_one_empty_post_with_key(self):
        c.submit_local(self.url, "k", self.request)
        self.assertEqual(len(self.seen), 1)
        path, key, body = self.seen[0]
        self.assertEqual((path, key), ("/api/conversations", "k"))
        self.assertIsNone(body["initial_message"])
        self.assertNotIn("run", body)

    def test_error_or_redirect_is_ambiguous_without_retry(self):
        for code in (500, 409, 307):
            with self.subTest(code=code):
                type(self).seen, type(self).code = [], code
                with self.assertRaises(ValueError):
                    c.submit_local(self.url, "k", self.request)
                self.assertEqual(len(self.seen), 1)

    def test_refusals_send_nothing(self):
        raw = dict(self.request, json={**self.request["json"], "initial_message": {"content": "x"}})
        for args in ((self.url.replace("127.0.0.1", "localhost"), "k", self.request),
                     ("http://10.0.0.1:8000", "k", self.request),
                     (self.url, "", self.request),
                     (self.url, "k", raw),
                     (self.url, "k", self.plan["create"])):
            with self.subTest(args=args[:2]), self.assertRaises(ValueError):
                c.submit_local(*args)
        self.assertEqual(self.seen, [])

    def test_transport_error_is_ambiguous_in_attempt(self):
        lookup = Mock(side_effect=[{"status": "ABSENT_REVIEW_REQUIRED"}])
        status = c.attempt(self.plan, "nabla-yubikey", self.directory, authorize=lambda *_: True,
                           lookup=lookup, reconcile=lambda plan, observation: observation,
                           submit=lambda request: c.submit_local("http://127.0.0.1:1", "k", request, timeout=1))
        self.assertEqual(status, "AMBIGUOUS_REVIEW_REQUIRED")
