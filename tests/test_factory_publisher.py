"""SF-04 : publieur indépendant, faux GitHub en mémoire."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location("factory_" + name, ROOT / f"scripts/factory/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


p, create = load("publisher"), load("openhands_create")
KEY, HEAD, BASE, CANDIDATE = b"k" * 32, "a" * 40, "b" * 40, "c" * 40
TASK = {"repository": "nabla-compose", "pr": 7, "branch": "factory/x", "base_sha": BASE, "head_sha": HEAD,
        "source_id": "tg-1"}


class Publish(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.pr = {"state": "open", "draft": True, "head_sha": HEAD, "base_sha": BASE,
                   "head_ref": "factory/x", "base_ref": "master"}
        self.pushes = []

    def push(self, repository, branch, expected, sha):
        self.pushes.append((repository, branch, expected, sha))
        self.pr["head_sha"] = sha

    def publish(self, receipt=None, task=TASK, push=None, repositories=("nabla-compose",)):
        receipt = receipt or p.seal(task, CANDIDATE, p.VERIFIED, key=KEY)
        return p.publish(receipt, task, self.dir, key=KEY, repositories=repositories,
                         read_pr=lambda *_: dict(self.pr), push=push or self.push, reserve=create.reserve)

    def test_verified_candidate_advances_the_existing_draft_once(self):
        self.assertEqual(self.publish(), ("PUBLISHED_DRAFT", "TETE_RELUE"))
        self.assertEqual(self.pushes, [("nabla-compose", "factory/x", HEAD, CANDIDATE)])
        self.pr["head_sha"] = HEAD  # même si la branche revient en arrière, pas de rejeu
        self.assertEqual(self.publish(), ("REFUSED", "DEJA_TENTE"))
        self.assertEqual(len(self.pushes), 1)

    def test_only_an_authentic_receipt_of_this_task_is_accepted(self):
        good = p.seal(TASK, CANDIDATE, p.VERIFIED, key=KEY)
        cases = [
            ({**good, "candidate_sha": "d" * 40}, TASK, "RECU_NON_AUTHENTIQUE"),
            ({k: v for k, v in good.items() if k != "mac"}, TASK, "RECU_NON_AUTHENTIQUE"),
            (p.seal(TASK, CANDIDATE, p.VERIFIED, key=b"w" * 32), TASK, "RECU_NON_AUTHENTIQUE"),
            (p.seal(TASK, CANDIDATE, "FAILED", key=KEY), TASK, "CANDIDAT_NON_VERIFIE"),
            (good, {**TASK, "repository": "fastapi-sample"}, "RECU_D_UNE_AUTRE_TACHE"),
            (good, {**TASK, "base_sha": "e" * 40}, "RECU_D_UNE_AUTRE_TACHE"),
        ]
        for receipt, task, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual(self.publish(receipt, task), ("REFUSED", reason))
        self.assertEqual(self.publish(repositories=("autre",)), ("REFUSED", "DEPOT_NON_AUTORISE"))
        self.assertEqual(self.publish(task={**TASK, "pr": None}), ("REFUSED", "PR_REQUISE"))
        self.assertEqual(self.pushes, [])

    def test_a_pr_changed_since_verification_is_refused_and_stays_publishable(self):
        for field, value in (("head_sha", "f" * 40), ("base_sha", "f" * 40), ("draft", False), ("state", "closed"),
                             ("head_ref", "autre"), ("base_ref", "develop")):
            with self.subTest(field=field):
                before = self.pr[field]
                self.pr[field] = value
                self.assertEqual(self.publish(), ("REFUSED", "PR_MODIFIEE_DEPUIS_LA_VERIFICATION"))
                self.pr[field] = before
        self.assertEqual(self.pushes, [])
        self.assertEqual(self.publish()[0], "PUBLISHED_DRAFT")

    def test_default_branch_is_never_written(self):
        self.pr["head_ref"] = "master"
        self.assertEqual(self.publish(task={**TASK, "branch": "master"})[0], "REFUSED")
        self.assertEqual(self.pushes, [])

    def test_lost_push_is_ambiguous_and_never_retried(self):
        def lost(*_):
            raise OSError("coupure")
        self.assertEqual(self.publish(push=lost), ("AMBIGUOUS_REVIEW_REQUIRED", "TETE_NON_CONFIRMEE"))
        self.assertEqual(self.publish(), ("REFUSED", "DEJA_TENTE"))
        self.assertEqual(self.pushes, [])


if __name__ == "__main__":
    unittest.main()
