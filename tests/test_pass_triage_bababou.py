"""PT-01 (BB-10) : extension Bababou du moteur commun, tests hermétiques et parité opt-in.

Hermétique (toujours exécuté) : clone Git local, origin local, faux gh/just, HOME vide ;
aucun accès réseau, LAN ni dépôt Bababou. L'adaptateur testé est la copie de référence
scripts/coder/plugins/bababou_roadmap.py, octet pour octet celle que le dépôt Bababou
devra commiter pour que l'empreinte épinglée dans PLUGINS corresponde.

Parité (opt-in) : compare le moteur à l'ancien scripts/agent/pass_triage.py de Bababou,
lu en lecture seule dans un objet Git exact, sur les mêmes scénarios simulés :

    BABABOU_PARITY_ROOT=/chemin/absolu/nabla-site-bababou \\
    BABABOU_PARITY_REF=<sha de 40 caractères> \\
      python3 -m unittest discover -s tests -p test_pass_triage_bababou.py -v

Ne prouve ni les vraies portes (just p0, Quality), ni le runtime : NOT_RUN.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import test_pass_triage_local as fixtures

SPEC = importlib.util.spec_from_file_location("pass_triage_bababou", fixtures.SCRIPT)
ENGINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ENGINE)
ADAPTER = Path(__file__).resolve().parents[1] / "scripts/coder/plugins/bababou_roadmap.py"
PLUGIN = "bababou-roadmap-v1"
PATH = "scripts/agent_plugins/bababou_roadmap.py"
WORKFLOW = "CI (Quality and Security)"
IDS = ("BB-02", "BB-03", "BB-09", "BB-05", "BB-11", "BB-10", "BB-01", "BB-06", "BB-07", "BB-08", "BB-04")
FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
d = json.load(open(os.environ["FAKE_GH"]))
a = sys.argv[1:]
if a[:2] == ["pr", "list"]: print(json.dumps(d["prs"]))
elif a[:2] == ["run", "list"]: print(json.dumps(d["quality"] if "--workflow" in a else d["runs"]))
else: sys.exit(1)
"""
AGENT_TEST = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_policy(self):\n        self.assertEqual(1, 2)\n"


def roadmap(accepted=()):
    rows = "".join(f"| **{i}** | périmètre | **{'ACCEPTED' if i in accepted else 'PARTIEL'}** | preuve |\n" for i in IDS)
    return ("# Roadmap\n\n**Nouvel ordre approuvé : A (BB-02) → B (BB-03/09/05/11) → E (BB-10) → D (BB-01/06/07)"
            " → C (BB-08), puis BB-04 (NO-GO).**\n\n| ID | Périmètre | État | Preuve |\n| --- | --- | --- | --- |\n" + rows)


def runs(sha, kind):
    """Faits de master simulés, identiques pour le moteur et pour l'ancien script."""
    status, conclusion = {"green": ("completed", "success"), "red": ("completed", "failure"),
                          "running": ("in_progress", None), "skipped": ("completed", "skipped")}[kind]
    return status, conclusion


class Engine:
    """Moteur commun + extension, sur un clone de fixture nommé comme Bababou."""

    def __init__(self, case, master="green", gate=0, roadmap_text=None, adapter=None):
        f = self.f = fixtures.LocalFlow("test_explicit_root_main_profile_and_private_cache")
        f.setUp()
        case.addCleanup(f.doCleanups)
        self.case, self.clone = case, f.clone
        f.url.write_text("https://github.com/AlbanAndrieu/nabla-site-bababou.git")
        f.write_bin("just", f"#!/bin/sh\nexit {gate}\n")
        f.write_bin("gh", FAKE_GH)
        f.write_bin("npm", "#!/bin/sh\nexit 0\n")  # porte de publication du profil : déterministe, aucun vrai npm
        (self.clone / "docs").mkdir(exist_ok=True)
        (self.clone / "docs/roadmap.md").write_text(roadmap() if roadmap_text is None else roadmap_text)
        (self.clone / "docs/engineering-roadmap.md").write_text("# Critères\n")
        (self.clone / "scripts/agent_plugins").mkdir(parents=True)
        if adapter is not False:
            (self.clone / PATH).write_bytes(ADAPTER.read_bytes() if adapter is None else adapter)
        (self.clone / "unit-tests").mkdir()
        (self.clone / "unit-tests/test_agent_ok.py").write_text(
            "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_policy(self):\n        self.assertTrue(True)\n")
        f.git(self.clone, "add", ".")
        f.git(self.clone, "commit", "-qm", "fixture bababou")
        f.git(self.clone, "push", "-q", "origin", "HEAD:master")
        f.git(self.clone, "fetch", "-q", "origin", "master")
        f.sha = self.sha = f.git(self.clone, "rev-parse", "HEAD")
        self.gh(master)

    def gh(self, master="green", prs=(), pair=("a", "b")):
        status, conclusion = runs(self.sha, master) if master != "none" else (None, None)
        rows = [] if master == "none" else [{"workflowName": WORKFLOW, "status": status, "conclusion": conclusion,
                                              "databaseId": 1, "headSha": self.sha}]
        quality = [] if master == "none" else [{"status": status, "conclusion": conclusion, "headSha": ch * 40} for ch in pair]
        self.f.data.write_text(json.dumps({"prs": list(prs), "runs": rows, "quality": quality}))

    def tool(self, action, plugin=PLUGIN):
        args = [sys.executable, str(fixtures.SCRIPT), action, "--root", str(self.clone)] + (["--plugin", plugin] if plugin else [])
        p = subprocess.run(args, cwd=self.f.root, env=self.f.env, text=True, capture_output=True, timeout=60)
        return p.stdout + p.stderr

    def commit(self, name, text="x\n"):
        path = self.clone / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.f.git(self.clone, "add", name)
        self.f.git(self.clone, "commit", "-qm", "change " + name)
        return self.f.git(self.clone, "rev-parse", "HEAD")


class Hermetic(unittest.TestCase):
    def test_registry_pins_the_reviewed_adapter(self):
        spec = ENGINE.PLUGINS[PLUGIN]
        self.assertEqual(spec.sha256, hashlib.sha256(ADAPTER.read_bytes()).hexdigest())
        self.assertEqual(spec.repo, "nabla-site-bababou")
        self.assertNotIn("BB-04", spec.candidates)  # NO-GO : jamais un chantier imposé
        with self.assertRaises(ENGINE.PluginError):
            ENGINE.plugin_identity("fastapi-sample", PLUGIN)  # un seul dépôt autorisé
        with self.assertRaises(ENGINE.PluginError):
            ENGINE.plugin_identity("nabla-site-bababou", "fastapi-roadmap-v1")

    def test_nominal_selects_first_bb_and_never_claims_more_than_tested(self):
        e = Engine(self)
        start = e.tool("start")
        self.assertEqual(sum(line.startswith("ITEM :") for line in start.splitlines()), 1)
        self.assertIn("ITEM : ROADMAP : traite l'item `BB-02`", start)
        self.assertIn("Extension : PASS", start)
        self.assertIn("Tests de politique : N/A", start)
        report = e.tool("report")
        for expected in ("État tests : TESTED", "NO_REPLY : interdit", "DEPLOYED : NOT_RUN | ACCEPTED : NOT_RUN",
                         "Quality master (2 SHA distincts) : PASS", "Icône : ⚠️"):
            self.assertIn(expected, report)
        self.assertNotIn("PUBLICATION_AUTORISÉE", report)

    def test_accepted_bb02_advances_but_negated_state_does_not(self):
        self.assertIn("traite l'item `BB-03`", Engine(self, roadmap_text=roadmap(accepted=("BB-02",))).tool("start"))
        text = roadmap().replace("**PARTIEL**", "**NOT ACCEPTED**", 1)
        self.assertIn("traite l'item `BB-02`", Engine(self, roadmap_text=text).tool("start"))

    def test_inconsistent_or_exhausted_roadmap_is_never_an_implicit_choice(self):
        for text in (roadmap().replace("| **BB-09** |", "| **BB-99** |"),  # ordre incohérent avec le tableau
                     roadmap(accepted=IDS[:-1]),                          # tout est ACCEPTED sauf BB-04 hors file
                     roadmap().replace("A (BB-02) →", "")):                # ordre absent
            start = Engine(self, roadmap_text=text).tool("start")
            self.assertIn("Extension : NOT_RUN", start)
            self.assertIn("PLUGIN_BLOQUÉ", start)
            self.assertNotIn("ITEM : ROADMAP", start)

    def test_red_master_is_first_red_icon_and_never_silent(self):
        e = Engine(self, master="red")
        self.assertIn("ITEM : CI_ROUGE", e.tool("start"))
        report = e.tool("report")
        self.assertIn("Icône : ❌", report)
        self.assertIn("NO_REPLY : interdit", report)

    def test_missing_running_or_skipped_required_workflow_is_not_green(self):
        for kind in ("none", "running", "skipped"):
            e = Engine(self, master=kind)
            self.assertIn("ITEM : CI_NON_VÉRIFIÉE", e.tool("start"), kind)
            report = e.tool("report")
            self.assertNotIn("CI master : verte", report, kind)
            self.assertNotIn("Icône : ✅", report, kind)
            self.assertNotIn("Icône : ❌", report, kind)  # non vérifié n'est pas rouge

    def test_other_workflow_cannot_replace_the_required_quality_workflow(self):
        e = Engine(self)
        data = json.loads(e.f.data.read_text())
        data["runs"][0]["workflowName"] = "Preview"
        e.f.data.write_text(json.dumps(data))
        self.assertIn("ITEM : CI_NON_VÉRIFIÉE", e.tool("start"))

    def test_quality_master_needs_two_distinct_shas(self):
        for pair, expected in ((("a", "a"), "NOT_RUN"), (("a", "b"), "PASS")):
            e = Engine(self)
            e.gh("green", pair=pair)
            e.tool("start")
            report = e.tool("report")
            self.assertIn(f"Quality master (2 SHA distincts) : {expected}", report)
            self.assertEqual("Quality master : deux derniers runs" in report, expected == "NOT_RUN")
        e = Engine(self)
        data = json.loads(e.f.data.read_text())
        data["quality"] = data["quality"][:1]  # un seul run : jamais « deux derniers »
        e.f.data.write_text(json.dumps(data))
        e.tool("start")
        self.assertIn("(2 SHA distincts) : NOT_RUN", e.tool("report"))

    def test_policy_tests_required_only_when_agent_rules_change(self):
        e = Engine(self)
        e.tool("start")
        e.commit("README.md")  # hors chemins de politique
        self.assertIn("Tests de politique : N/A", e.tool("check"))
        self.assertIn("État tests : TESTED", e.tool("report"))
        e.commit("AGENTS.md")  # chemin de politique, tests verts
        checked = e.tool("check")
        self.assertIn("Tests de politique : PASS", checked)
        self.assertIn("État tests : TESTED", e.tool("report"))

    def test_red_policy_tests_are_an_item_a_red_icon_and_never_tested(self):
        e = Engine(self)
        e.tool("start")
        (e.clone / "unit-tests/test_agent_ok.py").write_text(AGENT_TEST)
        e.f.git(e.clone, "commit", "-qam", "tests de politique rouges")
        e.commit("AGENTS.md")
        checked = e.tool("check")
        self.assertIn("Tests de politique : FAIL", checked)
        self.assertIn("POLICY_TESTS : FAIL", checked)
        report = e.tool("report")
        self.assertIn("Icône : ❌", report)
        self.assertIn("État tests : NOT_RUN", report)
        self.assertIn("tests de politique agent non vérifiés", report)
        self.assertIn("NO_REPLY : interdit", report)

    def test_private_sources_are_refused_for_bababou_only(self):
        e = Engine(self)
        e.tool("start")
        e.commit(".redaction-work/note.txt")
        self.assertIn("CONFIDENTIALITÉ : .redaction-work/note.txt", e.tool("report"))
        start = e.f.git(e.clone, "rev-parse", "HEAD~1")
        self.assertTrue(ENGINE.publish_violations("nabla-site-bababou", e.clone, start))
        self.assertEqual(ENGINE.publish_violations("fastapi-sample", e.clone, start), [])
        e.commit(".private-publication-source/x.json", "{}\n")
        self.assertIn("CONFIDENTIALITÉ", " ".join(ENGINE.publish_violations("nabla-site-bababou", e.clone, start)))

    def test_missing_or_modified_adapter_blocks_the_proof(self):
        for adapter, code in ((False, "PLUGIN_BLOB_MISSING"), (ADAPTER.read_bytes() + b"\n# modifie\n", "PLUGIN_DIGEST_MISMATCH")):
            start = Engine(self, adapter=adapter).tool("start")
            self.assertIn(f"Extension : NOT_RUN ({code})", start)
            self.assertIn("PLUGIN_BLOQUÉ", start)
            self.assertNotIn("Icône : ✅", start)

    def test_dirty_tree_protected_branch_and_unknown_plugin_are_refused(self):
        e = Engine(self)
        (e.clone / "sale.txt").write_text("x")
        self.assertIn("ARBRE_NON_COMMITÉ", e.tool("start"))
        (e.clone / "sale.txt").unlink()
        e.f.git(e.clone, "switch", "-q", "-c", "master")
        self.assertIn("BRANCHE_PROTEGEE_OU_DETACHEE", e.tool("start"))
        e.f.git(e.clone, "switch", "-q", "feat/fixture")
        self.assertIn("PLUGIN_NON_AUTORISE", e.tool("start", "fastapi-roadmap-v1"))

    def test_non_draft_pr_and_stale_base_stop_the_pass(self):
        e = Engine(self)
        e.f.git(e.clone, "commit", "--allow-empty", "-qm", "branche publiée")
        e.f.git(e.clone, "push", "-q", "origin", "HEAD:feat/fixture")
        head = e.f.git(e.clone, "rev-parse", "HEAD")
        pr = {"number": 7, "headRefName": "feat/fixture", "headRefOid": head, "baseRefName": "master",
              "isDraft": False, "url": "https://example.invalid/pr/7", "statusCheckRollup": []}
        e.gh("green", prs=[pr])
        self.assertIn("PR_GUARD_HEAD_BASE_DRAFT", e.tool("start"))
        # origin/master avance pendant que la branche reste en retard.
        other = Engine(self)
        other.commit("avance")
        other.f.git(other.clone, "push", "-q", "origin", "HEAD:master")
        other.f.git(other.clone, "reset", "-q", "--hard", "HEAD~1")
        self.assertIn("PR_GUARD_BASE_STALE", other.tool("start"))

    def test_pr_state_never_sticks_from_one_sha_to_the_next(self):
        e = Engine(self)
        e.tool("start")
        first = e.commit("README.md")
        pr = {"number": 7, "headRefName": "feat/fixture", "headRefOid": first, "baseRefName": "master",
              "isDraft": True, "url": "https://example.invalid/pr/7",
              "statusCheckRollup": [{"conclusion": "", "state": "PENDING"}]}
        e.gh("green", prs=[pr])
        e.f.git(e.clone, "push", "-q", "origin", "HEAD:feat/fixture")
        e.tool("check")
        running = e.tool("report")
        self.assertIn("CI PR rouge, en cours", running)
        self.assertNotIn("Icône : ❌", running)  # en cours n'est pas rouge
        second = e.commit("docs/autre.md")
        e.tool("check")
        report = e.tool("report")
        self.assertIn(f"HEAD : {second}", report)
        # une preuve par SHA (départ, premier, second) : aucune n'est réutilisée pour un autre commit
        self.assertEqual(len(list((e.clone / ".git/pass-triage-local").glob("*/check-*.json"))), 3)
        self.assertNotIn(first, report.split("HEAD :", 1)[1].splitlines()[0])  # la preuve du SHA précédent n'est pas reprise

    def test_silence_is_never_granted_in_local_mode(self):
        e = Engine(self)
        e.tool("start")
        self.assertIn("NO_REPLY : interdit", e.tool("report"))


class Adapter(unittest.TestCase):
    """L'adaptateur seul : stdin/JSON, sans fichier, réseau ni sous-processus."""

    def call(self, text, phase="collect"):
        request = {"schema": "pass-triage-plugin/v1", "plugin": PLUGIN, "repo": "nabla-site-bababou", "phase": phase,
                   "head": "a" * 40, "base": "b" * 40, "mode": "offline", "sources": {"docs/roadmap.md": text}}
        p = subprocess.run([sys.executable, "-I", "-S", "-B", str(ADAPTER)], input=json.dumps(request).encode(),
                           capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_candidate_is_anchored_on_its_roadmap_row(self):
        text = roadmap(accepted=("BB-02", "BB-03"))
        fact = self.call(text)
        row = fact["candidates"][0]
        self.assertEqual(row["id"], "BB-09")
        self.assertIn("**BB-09**", text.splitlines()[row["line"] - 1])
        for phase, check in (("validate", "priority-order"), ("evidence", "roadmap-source")):
            self.assertEqual(self.call(text, phase)["checks"], [
                {"id": check, "status": "PASS", "source": "docs/roadmap.md", "line": row["line"]}])

    def test_no_fact_without_a_complete_order(self):
        for text in ("", roadmap().replace("BB-03/09/05/11", "BB-03/09/05"), roadmap(accepted=IDS[:-1])):
            fact = self.call(text)
            self.assertEqual((fact["status"], fact["candidates"], fact["checks"]), ("NOT_RUN", [], []))

    def test_adapter_has_no_io_or_process_capability(self):
        source = ADAPTER.read_text()
        self.assertEqual(re.findall(r"^(?:import|from) (\w+)", source, re.M), ["json", "re", "sys"])
        for forbidden in ("open(", "subprocess", "socket", "os.", "eval(", "exec("):
            self.assertNotIn(forbidden, source)


# --- parité opt-in avec l'ancien scripts/agent/pass_triage.py -------------------------------------

ROOT = os.environ.get("BABABOU_PARITY_ROOT")
REF = os.environ.get("BABABOU_PARITY_REF", "")
LEGACY_GH = """#!/usr/bin/env python3
import json, os, pathlib, sys
a = sys.argv[1:]
read = lambda n: json.loads(pathlib.Path(os.environ[n]).read_text())
if a[:2] == ["pr", "list"]: print(json.dumps(read("GH_PRS")))
elif a[:2] == ["run", "list"]: print(json.dumps(read("GH_MASTER") if a[a.index("--branch") + 1] == "master" else read("GH_CURRENT")))
else: sys.exit(4)
"""


class Legacy:
    """L'ancien script, octets lus dans l'objet Git REF, sur son propre clone de fixture."""

    def __init__(self, case, master="green", gate=0):
        temp = tempfile.TemporaryDirectory(prefix="bababou-legacy-")
        case.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "nabla-site-bababou"
        self.root.mkdir()
        bin_dir = self.base / "bin"
        bin_dir.mkdir()
        (self.base / "gitconfig").write_text("")
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "GIT_CONFIG_GLOBAL": str(self.base / "gitconfig"),
                    "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(self.base), "PASS_TRIAGE_REMOTE": str(self.base / "absent.git"), "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
                    **{k: str(self.base / (k.lower() + ".json")) for k in ("GH_PRS", "GH_MASTER", "GH_CURRENT")}}
        for name, body in (("gh", LEGACY_GH), ("just", f"#!/bin/sh\nexit {gate}\n")):
            (bin_dir / name).write_text(body)
            (bin_dir / name).chmod(0o755)
        self.script = self.base / "pass_triage.py"
        self.script.write_bytes(subprocess.check_output(
            ["git", "--no-replace-objects", "show", f"{REF}:scripts/agent/pass_triage.py"], cwd=ROOT))
        self.git("init", "-q", "--bare", "--initial-branch=master", str(self.base / "o.git"), cwd=self.base)
        self.git("init", "-q", "--initial-branch=master")
        self.git("remote", "add", "origin", str(self.base / "o.git"))
        (self.root / "README.md").write_text("base\n")
        self.git("add", "README.md")
        self.git("commit", "-qm", "init")
        self.git("push", "-q", "origin", "master")
        self.git("fetch", "-q", "origin", "master")
        self.git("switch", "-q", "-c", "feat/triage")
        (self.root / "README.md").write_text("travail\n")
        self.git("commit", "-qam", "travail")
        self.sha = self.git("rev-parse", "HEAD")
        self.gh(master)

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *args], cwd=cwd or self.root, env=self.env, text=True).strip()

    def gh(self, master="green", prs=None, current=()):
        status, conclusion = runs(self.sha, master) if master != "none" else (None, None)
        rows = [] if master == "none" else [{"databaseId": 10 - i, "status": status, "conclusion": conclusion,
                                              "headSha": ch * 40} for i, ch in enumerate("ab")]
        files = {"prs": [{"number": 7, "headRefName": "feat/triage", "baseRefName": "master", "isDraft": True}]
                 if prs is None else prs, "master": rows, "current": list(current)}
        for name, value in files.items():
            (self.base / f"gh_{name}.json").write_text(json.dumps(value))

    def tool(self, action, *options):
        p = subprocess.run([sys.executable, str(self.script), action, "--root", str(self.root), *options],
                           cwd=self.root, env=self.env, text=True, capture_output=True, timeout=30)
        return p.stdout + p.stderr


@unittest.skipUnless(ROOT and re.fullmatch(r"[0-9a-f]{40}", REF), "BABABOU_PARITY_ROOT/REF non fournis")
class LegacyParity(unittest.TestCase):
    """Mêmes faits simulés : mêmes blocages, même icône, même droit au silence, mêmes statuts."""

    def pair(self, **world):
        legacy, engine = Legacy(self, **world), Engine(self, **world)
        legacy_start = legacy.tool("start")
        return legacy, legacy_start, engine, engine.tool("start")

    def reports(self, legacy, engine):
        return legacy.tool("report"), engine.tool("report")

    def test_nominal_same_statuses(self):
        legacy, lstart, engine, estart = self.pair()
        self.assertIn("ITEM=P0", lstart)
        self.assertIn("ITEM : ROADMAP : traite l'item `BB-02`", estart)
        self.assertIn("PASS: P0", legacy.tool("check", "--wait", "5"))
        lreport, ereport = self.reports(legacy, engine)
        for old, new in (("ICONE=⚠️", "Icône : ⚠️"), ("SILENCE=INTERDIT", "NO_REPLY : interdit"),
                         ("TESTED=TESTED", "État tests : TESTED"), ("CODED=CODED", "")):
            self.assertIn(old, lreport)
            self.assertIn(new, ereport)
        self.assertIn("DEPLOYED=NOT_RUN", lreport)
        self.assertIn("ACCEPTED=NOT_RUN", lreport)
        self.assertIn("DEPLOYED : NOT_RUN | ACCEPTED : NOT_RUN", ereport)

    def test_red_master_blocks_first_with_red_icon(self):
        legacy, lstart, engine, estart = self.pair(master="red")
        self.assertIn("ITEM=MASTER_RED", lstart)
        self.assertIn("ITEM : CI_ROUGE", estart)
        lreport, ereport = self.reports(legacy, engine)
        for text in (lreport, ereport):
            self.assertIn("❌", text)
            self.assertNotIn("✅", text)
        self.assertIn("SILENCE=INTERDIT", lreport)
        self.assertIn("NO_REPLY : interdit", ereport)

    def test_missing_running_and_skipped_master_never_green(self):
        expected = {"none": "MASTER_MISSING", "running": "MASTER_RUNNING", "skipped": "P0"}
        for kind, item in expected.items():
            legacy, lstart, engine, estart = self.pair(master=kind)
            self.assertIn(f"ITEM={item}", lstart, kind)
            self.assertIn("ITEM : CI_NON_VÉRIFIÉE", estart, kind)
            lreport, ereport = self.reports(legacy, engine)
            self.assertNotIn("ICONE=✅", lreport)
            self.assertNotIn("✅", ereport)
            self.assertNotIn("CI=PASS", lreport)
            self.assertIn("SILENCE=INTERDIT", lreport)
            self.assertIn("NO_REPLY : interdit", ereport)

    def test_red_local_gate_is_a_failure_not_a_proposal(self):
        legacy, lstart, engine, estart = self.pair(gate=7)
        self.assertIn("FAILED: P0", legacy.tool("check", "--wait", "5"))
        self.assertIn("Porte : FAIL", estart)
        lreport, ereport = self.reports(legacy, engine)
        self.assertIn("TESTED=FAIL", lreport)
        self.assertIn("ICONE=❌", lreport)
        self.assertIn("Icône : ❌", ereport)
        self.assertIn("État tests : NOT_RUN", ereport)  # le moteur n'a pas de valeur FAIL : jamais TESTED

    def test_red_pr_at_exact_sha_is_red(self):
        legacy, engine = Legacy(self), Engine(self)
        legacy.gh(current=[{"databaseId": 33, "headSha": legacy.sha, "status": "completed", "conclusion": "failure"}])
        self.assertIn("ITEM=PR_RED", legacy.tool("start"))
        head = engine.commit("README.md")
        engine.f.git(engine.clone, "push", "-q", "origin", "HEAD:feat/fixture")
        engine.gh("green", prs=[{"number": 7, "headRefName": "feat/fixture", "headRefOid": head, "baseRefName": "master",
                                 "isDraft": True, "url": "https://example.invalid/pr/7",
                                 "statusCheckRollup": [{"conclusion": "FAILURE"}]}])
        self.assertIn("ITEM : PR_CHECK_ROUGE #7", engine.tool("start"))
        self.assertIn("ICONE=❌", legacy.tool("report"))
        self.assertIn("Icône : ❌", engine.tool("report"))

    def test_old_sha_pr_run_is_not_our_failure(self):
        legacy = Legacy(self)
        legacy.gh(current=[{"databaseId": 35, "headSha": "f" * 40, "status": "completed", "conclusion": "failure"}])
        self.assertIn("ITEM=P0", legacy.tool("start"))
        self.assertNotIn("ICONE=❌", legacy.tool("report"))

    def test_guards_refuse_the_same_situations(self):
        legacy, engine = Legacy(self), Engine(self)
        (legacy.root / "sale").write_text("x")
        (engine.clone / "sale").write_text("x")
        self.assertIn("ARBRE_NON_COMMITTE", legacy.tool("start"))
        self.assertIn("ARBRE_NON_COMMITÉ", engine.tool("start"))
        (legacy.root / "sale").unlink()
        (engine.clone / "sale").unlink()
        legacy.git("switch", "-q", "master")
        engine.f.git(engine.clone, "switch", "-q", "-c", "master")
        self.assertIn("BRANCHE_PROTEGEE", legacy.tool("start"))
        self.assertIn("BRANCHE_PROTEGEE", engine.tool("start"))

    def test_non_draft_pr_is_never_accepted(self):
        legacy, engine = Legacy(self), Engine(self)
        legacy.gh(prs=[{"number": 7, "headRefName": "feat/triage", "baseRefName": "master", "isDraft": False}])
        self.assertIn("ITEM=PR_NOT_DRAFT", legacy.tool("start"))
        engine.f.git(engine.clone, "commit", "--allow-empty", "-qm", "publiée")
        engine.f.git(engine.clone, "push", "-q", "origin", "HEAD:feat/fixture")
        engine.gh("green", prs=[{"number": 7, "headRefName": "feat/fixture", "baseRefName": "master", "isDraft": False,
                                 "headRefOid": engine.f.git(engine.clone, "rev-parse", "HEAD")}])
        self.assertIn("PR_GUARD_HEAD_BASE_DRAFT", engine.tool("start"))

    def test_silence_is_refused_by_both_even_when_nothing_is_left(self):
        # Constat : REPORT exige une PR propre (donc count >= 1) alors que le silence exige count == 0 ;
        # l'ancien script n'autorise donc jamais le silence. Le moteur local non plus : même verdict.
        legacy, engine = Legacy(self), Engine(self)
        legacy.git("reset", "-q", "--hard", "master")  # aucun changement, deux masters verts, Draft propre
        self.assertIn("ITEM=P0", legacy.tool("start"))
        self.assertIn("PASS: P0", legacy.tool("check", "--wait", "5"))
        self.assertIn("ITEM=REPORT", legacy.tool("start"))
        report = legacy.tool("report")
        self.assertIn("SILENCE=INTERDIT", report)
        self.assertIn("TESTED=TESTED", report)
        engine.tool("start")
        self.assertIn("NO_REPLY : interdit", engine.tool("report"))


if __name__ == "__main__":
    unittest.main()
