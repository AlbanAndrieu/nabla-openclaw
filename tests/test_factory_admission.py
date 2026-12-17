"""SF-04 : admission Telegram hors réseau, PR relue par un faux GitHub."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a = load("factory_adapters_adm", "scripts/factory/adapters.py")
m = load("factory_admission", "scripts/factory/admission.py")
OWNER, SALT = 4242, b"s" * 32


class Admission(unittest.TestCase):
    def setUp(self):
        self.policy = a.read_json(a.POLICY)
        self.event = {"channel": "telegram", "sender_id": OWNER, "chat_type": "private", "message_id": 7,
                      "repository": "nabla-yubikey", "pr": 9, "objective": "Corriger le filtre"}
        self.pr = {"state": "open", "draft": True, "base_ref": "master", "base_sha": "1" * 40,
                   "head_sha": "2" * 40, "head_ref": "fix/filtre"}
        self.reads = []

    def admit(self, **changes):
        def read_pr(repository, pr):
            self.reads.append((repository, pr))
            return self.pr
        return m.admit({**self.event, **changes}, owner_ids={OWNER}, salt=SALT, policy=self.policy, read_pr=read_pr)

    def test_owner_draft_becomes_a_preparable_task(self):
        task = self.admit()
        self.assertEqual((task["head_sha"], task["branch"], task["pr"]), ("2" * 40, "fix/filtre", 9))
        binding = {"agent_profile_id": "11111111-2222-4333-8444-555555555555",
                   "api_revision": self.policy["api_revisions"]["openhands"]}
        plan = a.prepare("openhands", task, binding, self.policy)
        self.assertEqual(plan["status"], "PREPARED_NOT_RUN")
        self.assertIs(plan["start_authorized"], False)

    def test_source_id_is_stable_opaque_and_per_message(self):
        first, again, other = self.admit(), self.admit(), self.admit(message_id=8)
        self.assertEqual(first["source_id"], again["source_id"])
        self.assertNotEqual(first["source_id"], other["source_id"])
        self.assertNotIn(str(OWNER), json.dumps(first))
        self.assertTrue(a.short_id(first["source_id"]))

    def test_refusals_never_read_github(self):
        for changes, reason in (({"sender_id": 1}, "EXPEDITEUR_NON_AUTORISE"),
                                ({"sender_id": True}, "EVENEMENT_INVALIDE"),
                                ({"chat_type": "group"}, "CANAL_NON_AUTORISE"),
                                ({"channel": "slack"}, "CANAL_NON_AUTORISE"),
                                ({"repository": "dotfiles"}, "DEPOT_NON_AUTORISE"),
                                ({"pr": None}, "PR_REQUISE"),
                                ({"head_sha": "3" * 40}, "EVENEMENT_INVALIDE")):
            with self.subTest(reason=reason), self.assertRaisesRegex(m.AdmissionError, reason):
                self.admit(**changes)
        self.assertEqual(self.reads, [])

    def test_pr_state_comes_from_github(self):
        for changes, reason in (({"draft": False}, "PR_NON_DRAFT"), ({"state": "closed"}, "PR_NON_DRAFT"),
                                ({"base_ref": "release"}, "BASE_INATTENDUE")):
            with self.subTest(reason=reason), self.assertRaisesRegex(m.AdmissionError, reason):
                self.pr = {**self.pr, **changes}
                self.admit()
            self.setUp()

    def test_protected_head_or_bad_sha_is_refused_by_the_task_contract(self):
        for changes in ({"head_ref": "master"}, {"head_sha": "0" * 40}, {"head_sha": None}):
            with self.subTest(changes=changes), self.assertRaises(a.ContractError):
                self.pr = {**self.pr, **changes}
                a.task_identity(self.admit(), self.policy)

    def test_short_salt_is_refused(self):
        with self.assertRaisesRegex(m.AdmissionError, "SEL_INVALIDE"):
            m.admit(self.event, owner_ids={OWNER}, salt=b"court", policy=self.policy, read_pr=lambda *_: self.pr)


if __name__ == "__main__":
    unittest.main()
