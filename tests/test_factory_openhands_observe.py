"""SF-04 tranche 1 : lecture OpenHands contre un faux serveur local, jamais de POST."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a = load("factory_adapters", "scripts/factory/adapters.py")
o = load("factory_observe", "scripts/factory/openhands_observe.py")


class Fake(BaseHTTPRequestHandler):
    reply = (404, None)
    seen = []

    def do_GET(self):  # noqa: N802
        Fake.seen.append((self.command, self.path, self.headers.get("X-Session-API-Key")))
        code, body = Fake.reply
        self.send_response(code)
        if code == 302:
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/redirected")
        self.end_headers()
        if body is not None:
            self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    def do_POST(self):  # noqa: N802
        Fake.seen.append(("POST", self.path, None))
        self.send_response(500)
        self.end_headers()

    def log_message(self, *args):
        pass


class Observe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        policy = a.read_json(a.POLICY)
        task = {"version": 1, "repository": "nabla-yubikey", "base_sha": "1" * 40, "head_sha": "2" * 40,
                "branch": "factory/fixture", "pr": 9, "source_id": "fixture-001",
                "objective": "Corriger le filtre des commentaires", "max_seconds": 300, "max_iterations": 10}
        binding = {"agent_profile_id": "11111111-2222-4333-8444-555555555555",
                   "api_revision": policy["api_revisions"]["openhands"]}
        self.plan = a.prepare("openhands", task, binding, policy)
        self.cid = self.plan["create"]["json"]["conversation_id"]
        Fake.seen = []

    def run_case(self, code, body=None, key="k"):
        Fake.reply = (code, body)
        observation, reason = o.observe(self.plan, self.url, key, timeout=2)
        return observation, reason, a.reconcile(self.plan, observation)["status"]

    def test_tags_are_accepted_by_openhands_1_67(self):
        self.assertTrue(all(k.isalnum() and k.islower() for k in self.plan["create"]["json"]["tags"]))

    def test_found_conversation_reconciles_as_matched(self):
        tags = self.plan["create"]["json"]["tags"]
        _, reason, status = self.run_case(200, {"id": self.cid, "tags": tags, "execution_status": "idle"})
        self.assertEqual((reason, status), ("TROUVEE", "MATCHED_NATIVE_RUN"))
        self.assertEqual(Fake.seen, [("GET", f"/api/conversations/{self.cid}", "k")])

    def test_confirmed_404_is_absent_and_never_creates(self):
        _, reason, status = self.run_case(404)
        self.assertEqual((reason, status), ("ABSENT_404", "ABSENT_REVIEW_REQUIRED"))
        self.assertNotIn("POST", [m for m, *_ in Fake.seen])

    def test_auth_errors_and_foreign_tags_stay_incomplete(self):
        for code, body in ((401, None), (403, None), (500, None), (200, {"id": self.cid, "tags": {}})):
            with self.subTest(code=code):
                observation, _, status = self.run_case(code, body)
                self.assertEqual((observation["complete"], status), (False, "UNVERIFIED_INCOMPLETE"))

    def test_missing_key_and_closed_port_stay_incomplete(self):
        self.assertEqual(self.run_case(404, key="")[1], "CLE_ABSENTE")
        self.assertEqual(Fake.seen, [])
        closed = o.observe(self.plan, "http://127.0.0.1:19", "k", timeout=1)
        self.assertEqual((closed[0]["complete"], closed[1]), (False, "TRANSPORT_INCOMPLET"))

    def test_only_a_loopback_url_and_a_prepared_plan_are_accepted(self):
        for url in ("http://10.0.0.1:8000", "https://127.0.0.1:8000", "http://127.0.0.1:8000/x", "http://localhost:8000"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "URL_NON_LOCALE"):
                o.observe(self.plan, url, "k")
        with self.assertRaisesRegex(ValueError, "PLAN_INVALIDE"):
            o.observe({**self.plan, "lookup": {"method": "GET", "path": "/api/conversations/../x"}}, self.url, "k")


    def test_redirect_never_followed(self):
        observation, reason, status = self.run_case(302)
        self.assertEqual((observation["complete"], reason, status), (False, "HTTP_302", "UNVERIFIED_INCOMPLETE"))
        self.assertEqual(len(Fake.seen), 1)

    def test_environment_proxy_ignored(self):
        with patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1", "http_proxy": "http://127.0.0.1:1",
                                     "NO_PROXY": "", "no_proxy": ""}):
            self.assertEqual(self.run_case(404)[1], "ABSENT_404")
        self.assertEqual(len(Fake.seen), 1)

    def test_non_200_success_and_malformed_json_incomplete(self):
        for code, body in ((201, None), (204, None), (200, b'{"a":1,"a":2}'),
                           (200, b'{"a":NaN}'), (200, b" " * (o.MAX_RESPONSE + 1))):
            with self.subTest(code=code):
                self.assertEqual(self.run_case(code, body)[2], "UNVERIFIED_INCOMPLETE")

    def test_unexpected_identity_and_invalid_status(self):
        tags = self.plan["create"]["json"]["tags"]
        for body in ({"id": "foreign", "tags": tags, "execution_status": "idle"},
                     {"id": self.cid, "tags": tags, "execution_status": None}):
            self.assertEqual(self.run_case(200, body)[2], "UNVERIFIED_INCOMPLETE")

    def test_valid_foreign_tags_are_conflict_not_absence(self):
        tags = {**self.plan["create"]["json"]["tags"], o.TASK_TAG: "f" * 64}
        self.assertEqual(self.run_case(200, {"id": self.cid, "tags": tags,
                                             "execution_status": "idle"})[2], "CONFLICT_IDENTITY")

    def test_lookup_must_match_prepared_conversation(self):
        lookup = {**self.plan["lookup"], "path": "/api/conversations/22222222-2222-4333-8444-555555555555"}
        with self.assertRaisesRegex(ValueError, "PLAN_INVALIDE"):
            o.observe({**self.plan, "lookup": lookup}, self.url, "k")
        with self.assertRaisesRegex(ValueError, "URL_NON_LOCALE"):
            o.observe(self.plan, "http://127.0.0.1:99999", "k")
        self.assertEqual(Fake.seen, [])

    def test_plan_that_would_start_is_refused(self):
        body = self.plan["create"]["json"]
        started = {**body, "initial_message": {**body["initial_message"], "run": True}}
        with self.assertRaisesRegex(ValueError, "PLAN_INVALIDE"):
            o.observe({**self.plan, "create": {**self.plan["create"], "json": started}}, self.url, "k")
        self.assertEqual(Fake.seen, [])


if __name__ == "__main__":
    unittest.main()
