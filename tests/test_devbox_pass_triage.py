"""pass-triage (scripts/coder/devbox-pass-triage.py): the deterministic part of a coder roadmap pass."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/coder/devbox-pass-triage.py"
SPEC = importlib.util.spec_from_file_location("pass_triage", SCRIPT)
triage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(triage)
NODE = "tests/test_roadmap.py::test_short"
OLD = {"GIT_AUTHOR_DATE": "2026-01-01T00:00:00", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00"}

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
d = json.load(open(os.path.join(os.environ["FAKE"], "gh.json")))
if a[:2] == ["pr", "list"]:
    head = a[a.index("--head") + 1] if "--head" in a else None
    print(json.dumps([p for p in d["prs"] if head in (None, p["headRefName"])]))
elif a[:2] == ["run", "list"]:
    print(json.dumps(d["runs"]))
elif a[:2] == ["run", "view"]:
    sys.stdout.write(d["logs"].get(a[2], ""))
else:
    sys.exit(1)
"""
FAKE_UV = """#!/bin/sh
case "$1" in
  run) echo "1 passed"; exit "$(cat "$FAKE/pytest.code" 2>/dev/null || echo 0)" ;;
esac
"""
FAKE_JUST = """#!/bin/sh
if [ -f "$FAKE/broken-env" ] && [ -L .venv ]; then echo "error: Failed to spawn: pytest"; exit 2; fi
sleep "$(cat "$FAKE/gate.sleep" 2>/dev/null || echo 0)"
cat "$FAKE/gate.out" 2>/dev/null
exit "$(cat "$FAKE/gate.code" 2>/dev/null || echo 0)"
"""


class Parsing(unittest.TestCase):
    def test_missing_tool_gate_is_not_served_from_cache(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "check-x.json"
            runs = []

            def work(code):
                return lambda phase: runs.append(code) or {"exit": code, "text": str(code)}

            self.assertEqual(triage.job(path, work(127))["exit"], 127)
            # Outil installé ensuite : la porte est rejouée, pas relue du cache.
            self.assertEqual(triage.job(path, work(0))["exit"], 0)
            self.assertEqual(triage.job(path, work(1))["exit"], 0)
            self.assertEqual(runs, [127, 0])

    def test_failed_log_keeps_red_tests_and_error_lines(self):
        log = "\n".join([
            f"test\tpytest\t2026-12-05T10:00:00.1234567Z \x1b[31mFAILED\x1b[0m {NODE} - AssertionError: 17537 > 16000",
            f"test\tpytest\t2026-12-05T10:00:00.1234567Z FAILED {NODE} - AssertionError: 17537 > 16000",
            "unit\tnode\t2026-12-05T10:00:01.0000000Z not ok 3 - renders the price",
            "lint\tshellcheck\t2026-12-05T10:00:02.0000000Z ##[error]SC2129: Consider using { cmd1; cmd2; } >> file",
            'lint\tshellcheck\t2026-12-05T10:00:02.0000000Z echo "Error: only printed"',
        ])
        tests, errors = triage.parse_failed_log(log)
        self.assertEqual(tests, [{"line": f"FAILED {NODE} - AssertionError: 17537 > 16000", "node": NODE},
                                 {"line": "not ok 3 - renders the price", "node": None}])
        self.assertEqual(errors, ["##[error]SC2129: Consider using { cmd1; cmd2; } >> file"])

    def test_continue_on_error_step_is_read_from_the_full_job_log(self):
        failed = "quality\tEnforce\t2026-12-23T16:58:00.0000000Z ##[error]Process completed with exit code 1."
        full = ("quality\tRun gate\t2026-12-23T16:57:00.0000000Z Error: only a warning\n"
                "quality\tRun gate\t2026-12-23T16:57:01.0000000Z ❌ QG_LARGE_DELETION: public/wireframe.css was deleted\n"
                + failed)
        calls = []
        def fake_run(cmd, *_):
            calls.append(cmd)
            return 0, full if "--log" in cmd else failed
        runs = [{"workflowName": "CI", "conclusion": "failure", "databaseId": 7, "headSha": "abc", "status": "completed"}]
        with mock.patch.object(triage, "ref", return_value="abc"), mock.patch.object(triage, "ci_sha", return_value="abc"), \
                mock.patch.object(triage, "gh_json", return_value=runs), mock.patch.object(triage, "run", fake_run):
            issues = triage.master_ci(Path("."))
        self.assertEqual(issues[0]["errors"], ["❌ QG_LARGE_DELETION: public/wireframe.css was deleted"])
        self.assertEqual(issues[0]["cause"], "CODE")
        self.assertIn("--log", calls[-1])

    def test_node_spec_failures_are_red_tests(self):
        log = ("node\tunit\t2026-12-23T19:00:00.0000000Z ##[error]Node 24 unit tests failed; compact failure excerpts follow.\n"
               "node\tunit\t2026-12-23T19:00:00.1000000Z ✖ only the exact wireframe retirement is acknowledged (511.77ms)\n"
               "node\tunit\t2026-12-23T19:00:00.2000000Z ✖ failing tests:")
        tests, _ = triage.parse_failed_log(log)
        self.assertEqual([t["line"] for t in tests], ["✖ only the exact wireframe retirement is acknowledged (511.77ms)"])

    def test_ci_cause_separates_code_from_owner_actions(self):
        # 29/11: bash 3.2 mapfile (code), SC2129 in a workflow, Semantic Release without permission.
        self.assertEqual(triage.ci_cause("Dependabot Updates", ["Error: x"], []), "RUNTIME")
        self.assertEqual(triage.ci_cause("CI", [], [{"line": f"FAILED {NODE}", "node": NODE}]), "TEST_ROUGE")
        self.assertEqual(triage.ci_cause("Semantic Release", ["Error: Resource not accessible by integration"], []),
                         "DÉCISION_PERMISSION")
        self.assertEqual(triage.ci_cause("Security", ["##[error].github/workflows/deep.yml:12: SC2129"], []),
                         "DÉCISION_WORKFLOW")
        self.assertEqual(triage.ci_cause("CI", ["scripts/x.sh: line 3: mapfile: command not found"], []), "CODE")

    def test_pr_claimed_by_another_session_is_skipped_until_stale(self):
        # 22/12 : #723 corrigée deux fois par deux sessions ; le label claim: les sépare.
        now = time.time()
        fresh = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 600))
        stale = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 7 * 3600))
        pr = {"number": 723, "headRefName": "feat/x", "mergeable": "CONFLICTING", "statusCheckRollup": [],
              "labels": [{"name": "claim:homelab"}], "updatedAt": fresh}
        with patch.dict(os.environ, {"PASS_TRIAGE_OWNER": "devbox-1"}):
            row = triage.classify_prs([pr], "openclaw/roadmap-pass-1")[0]
            self.assertEqual((row["state"], row["owner"]), ("RÉSERVÉE", "homelab"))
            self.assertNotIn("RÉSERVÉE", triage.TO_FIX)
            self.assertEqual(triage.classify_prs([{**pr, "updatedAt": stale}], "b")[0]["state"], "CONFLIT")
        with patch.dict(os.environ, {"PASS_TRIAGE_OWNER": "homelab"}):  # son propriétaire la voit
            self.assertEqual(triage.classify_prs([pr], "b")[0]["state"], "CONFLIT")

    def test_mise_shims_complete_the_path_once_and_last(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(triage.tool_path("/usr/bin", home), "/usr/bin")  # pas de shims : inchangé
            shims = os.path.join(home, ".local/share/mise/shims")
            os.makedirs(shims)
            self.assertEqual(triage.tool_path("/usr/bin", home), "/usr/bin" + os.pathsep + shims)
            self.assertEqual(triage.tool_path("/usr/bin" + os.pathsep + shims, home), "/usr/bin" + os.pathsep + shims)

    def test_claim_labels_go_through_rest_not_pr_edit(self):
        # 23/12 : `gh pr edit` tombait sur la dépréciation de Projects (classic).
        calls = []
        fake = lambda cmd, *a, **k: (calls.append(cmd), (0, ""))[1]
        with patch.dict(os.environ, {"PASS_TRIAGE_OWNER": "ws"}), patch.object(triage, "run", fake), \
                patch.object(triage, "gh_json", lambda *a: {"labels": [], "updatedAt": "2026-12-23T00:00:00Z"}):
            self.assertEqual(triage.claim("claim", "r", 7), 0)
            self.assertEqual(triage.claim("release", "r", 7), 0)
        self.assertFalse([c for c in calls if c[1:3] == ["pr", "edit"]])
        self.assertIn(["gh", "api", "-X", "POST", "repos/AlbanAndrieu/r/issues/7/labels", "-f", "labels[]=claim:ws"], calls)
        self.assertEqual(calls[-1], ["gh", "api", "-X", "DELETE", "repos/AlbanAndrieu/r/issues/7/labels/claim:ws"])

    def test_open_prs_follow_the_owner_order_and_skip_forks(self):
        red = [{"name": "test", "conclusion": "FAILURE", "detailsUrl": "https://github.com/o/r/actions/runs/42/job/7"}]
        prs = [
            {"number": 1, "title": "fork", "headRefName": "x", "isCrossRepository": True, "mergeable": "CONFLICTING"},
            {"number": 2, "title": "a", "headRefName": "feat/a", "mergeable": "CONFLICTING", "statusCheckRollup": red},
            {"number": 3, "title": "b", "headRefName": "feat/b", "mergeable": "MERGEABLE", "statusCheckRollup": red},
            {"number": 4, "title": "c", "headRefName": "feat/c", "mergeable": "MERGEABLE", "mergeStateStatus": "BEHIND"},
            {"number": 5, "title": "d", "headRefName": "feat/d", "mergeable": "CONFLICTING"},
            {"number": 6, "title": "fix 5", "headRefName": "openclaw/fix-pr-5-20261205", "baseRefName": "feat/d"},
            {"number": 7, "title": "pass", "headRefName": "openclaw/roadmap-pass-20261204", "mergeable": "CONFLICTING"},
        ]
        rows = {r["number"]: r for r in triage.classify_prs(prs, "openclaw/roadmap-pass-20261204")}
        self.assertEqual({n: r["state"] for n, r in rows.items()}, {
            2: "CONFLIT", 3: "CHECK_ROUGE", 4: "BEHIND", 5: "CORRECTION_EN_ATTENTE", 6: "OK", 7: "OK"})
        self.assertEqual(rows[3]["run"], "42")

    def test_reconciliation_is_due_unless_the_header_is_dated_today(self):
        with tempfile.TemporaryDirectory() as d:
            clone, now = Path(d), time.strptime("2026-12-05", "%Y-%m-%d")
            (clone / "docs").mkdir()
            (clone / "docs/b.md").write_text("> Réconciliation mise à jour le 5 décembre 2026 (master abc)\n")
            self.assertEqual(triage.reconciliation(clone, ["docs/a.md", "docs/b.md"], now)["status"], "déjà du jour")
            (clone / "docs/b.md").write_text("> Réconciliation mise à jour le 2026-12-04\n")
            self.assertEqual(triage.reconciliation(clone, ["docs/b.md"], now)["status"], "à faire")
            self.assertEqual(triage.reconciliation(clone, ["docs/a.md"], now)["status"], "FAIL")

    def test_roadmap_imposes_the_first_open_item_not_parked(self):
        # 05/12 14:47: gpt-4.1 picked an item itself, "verified" it and committed nothing.
        doc = "\n".join([
            "> Réconciliation mise à jour le 2026-12-05", "## P0 — Priorités",
            "| ID | Travail | Preuve |", "| --- | --- | --- |",
            "| **H05** — FastAPI | **Couverture** Cloud ↔ TrueNAS, [runbook](r.md) | GET |",
            "| **H17** — Compose | Réconciliation Backstage V2 | test |",
            "| **H02** | Ancien lot | **Fait** le 03/11 |",
            "| **H21** | FreshRSS → Langfuse | GET |",
            "## Décisions terminées — ne pas rouvrir", "| ID | Décision | Date |", "| --- | --- | --- |",
            "| **H01** | Retenu | 01/11 |"])
        with tempfile.TemporaryDirectory() as d:
            clone = Path(d)
            subprocess.run(["git", "init", "-q"], cwd=clone, check=True)
            (clone / "docs/runbooks").mkdir(parents=True)
            (clone / "docs/roadmap.md").write_text(doc)
            (clone / "docs/runbooks/2026-12-04-openclaw-roadmap-pass.md").write_text(
                "| item | classe | blocage | commande |\n|---|---|---|---|\n| H05 | RUNTIME | TrueNAS | `curl` |\n")
            (clone / "x.py").write_text("# TODO: retry on timeout\n")
            (clone / "y.py").write_text('focus = f"TODO : {x}"\nfixture = "# TODO: dans une chaîne"\n')
            (clone / "tests").mkdir()
            (clone / "tests/test_x.py").write_text("# TODO: fixture de test\n")
            subprocess.run(["git", "add", "."], cwd=clone, check=True)
            rm = triage.roadmap(clone, ["docs/roadmap.md", "docs/absent.md"])
        self.assertEqual([i["id"] for i in rm["open"]], ["H05 — FastAPI", "H17 — Compose", "H21"])
        self.assertEqual(rm["open"][0]["title"], "Couverture Cloud ↔ TrueNAS, runbook")
        self.assertEqual((rm["next"]["id"], rm["parked"]), ("H17 — Compose", ["H05"]))
        # 11/12 : un rang numérique se parque aussi, sans masquer les rangs voisins.
        with tempfile.TemporaryDirectory() as d:
            clone = Path(d)
            (clone / "docs/runbooks").mkdir(parents=True)
            (clone / "docs/roadmap.md").write_text("## P1\n| Ordre | Action | Gate |\n|---|---|---|\n| 10 | Retirer | lot |\n| 1 | Autre | test |\n")
            (clone / "docs/runbooks/2026-12-11-roadmap-loop-state.md").write_text("| item | classe |\n|---|---|\n| 10 | DÉCISION |\n")
            subprocess.run(["git", "init", "-q"], cwd=clone, check=True)
            numeric = triage.roadmap(clone, ["docs/roadmap.md"])
        self.assertEqual((numeric["next"]["id"], numeric["parked"]), ("1", ["10"]))
        # bababou #343 (19/12) : « FinOps » d'un relevé d'état était réimposé et reparqué à chaque passe.
        with tempfile.TemporaryDirectory() as d:
            clone = Path(d)
            (clone / "docs/runbooks").mkdir(parents=True)
            (clone / "docs/roadmap.md").write_text(
                "## Situation réconciliée — derniers contrôles\n| Axe | État | Suite |\n|---|---|---|\n"
                "| **FinOps** | MESURÉ | remesurer |\n## Backlog\n| ID | Périmètre | État |\n|---|---|---|\n"
                "| **BB-02** | CI | PARTIEL |\n| Infra | reste | PARTIEL |\n| **BB-03** | Accueil | PARTIEL |\n")
            (clone / "docs/runbooks/2026-12-05-openclaw-roadmap-pass.md").write_text(
                "| item | classe |\n|---|---|\n| BB-02 | RUNTIME |\n| Infra | RUNTIME |\n")
            subprocess.run(["git", "init", "-q"], cwd=clone, check=True)
            status = triage.roadmap(clone, ["docs/roadmap.md"])
        self.assertNotIn("FinOps", [i["id"] for i in status["open"]])
        self.assertEqual(status["next"]["id"], "BB-03")  # « Infra », intitulé court, est parqué par égalité exacte
        # nabla-yubikey : `| P0 | 0b — lot |`, la priorité n'identifie pas la ligne.
        with tempfile.TemporaryDirectory() as d:
            clone = Path(d)
            (clone / "docs/runbooks").mkdir(parents=True)
            (clone / "docs/roadmap.md").write_text("## File\n| Priorité | Lot | Livrable | Gate |\n|---|---|---|---|\n"
                                                   "| **P0 — maintenant** | 0 — Vaultwarden | sous-clé | à faire |\n"
                                                   "| **P0 — maintenant** | 0b — paire | liste | en cours |\n| P0 | 2 — lecture | sondes | copié |\n")
            (clone / "docs/runbooks/2026-12-11-roadmap-pass.md").write_text("| item | classe |\n|---|---|\n| 0 | RUNTIME |\n| 0b | DÉCISION |\n")
            subprocess.run(["git", "init", "-q"], cwd=clone, check=True)
            lots = triage.roadmap(clone, ["docs/roadmap.md"])
        self.assertEqual([i["id"] for i in lots["open"]], ["0 — Vaultwarden", "0b — paire", "2 — lecture"])
        self.assertEqual((lots["next"]["id"], lots["parked"]), ("2 — lecture", ["0", "0b"]))
        # ansible-workstation : item sans code, mis de côté par son intitulé exact.
        with tempfile.TemporaryDirectory() as d:
            clone = Path(d)
            (clone / "docs/runbooks").mkdir(parents=True)
            (clone / "docs/roadmap.md").write_text("## Suivi\n| Chantier | Gate | État |\n|---|---|---|\n"
                                                   "| Stockage : sortir les écritures du SSD | archive | étapes 6-7 |\n"
                                                   "| Stockage NFS | plan | à faire |\n")
            (clone / "docs/runbooks/2026-12-11-roadmap-pass.md").write_text(
                "| item | classe |\n|---|---|\n| Stockage : sortir les écritures du SSD | DÉCISION |\n")
            subprocess.run(["git", "init", "-q"], cwd=clone, check=True)
            prose = triage.roadmap(clone, ["docs/roadmap.md"])
        self.assertEqual(prose["next"]["id"], "Stockage NFS")
        # Un journal daté n'est pas une file de travail ; un portefeuille daté en fin de titre l'est.
        journal = ("## Portefeuille priorisé — 21 novembre 2026\n| ID | Livrable | État |\n|---|---|---|\n| W11 | Nettoyage | relevé |\n"
                   "## 9 novembre 2026 — stockage\n| Disque | Usure | Heures |\n|---|---|---|\n| sda | 66 % | 35 700 h |\n")
        self.assertEqual([i["id"] for i in triage.open_items(journal)], ["W11"])
        # Cases à cocher (nabla-openclaw) : la case fait foi, même si l'intitulé dit ACCEPTED.
        boxes = ("## P0 — Google\n- [ ] **GOOGLE-01 — ACCEPTED (API), client NOT_RUN** : [doc](g.md).\n"
                 "- [x] **GOOGLE-00 — fait**\n- [ ] Régénérer le jeton Slack\n"
                 "## Historique\n- [ ] **OLD-01 — section close**\n")
        self.assertEqual([i["id"] for i in triage.open_items(boxes)], ["GOOGLE-01", "Régénérer le jeton Slack"])
        self.assertEqual(rm["todo"], ["x.py:1:# TODO: retry on timeout"])
        st = {"merge": "déjà à jour", "branch": "b", "today": "20261205", "prs": [], "ci": [], "roadmap": rm,
              "reconciliation": {"status": "déjà du jour", "sources": ["docs/roadmap.md"]}}
        # 20/12 : la ligne RUNTIME H05 sans fiche passe d'abord en recette Workstation.
        item = triage.choose_item("fastapi-sample", st, {"status": "PASS", "tests": {}})
        self.assertTrue(item.startswith("RECETTES : 1 ligne(s) RUNTIME de docs/runbooks/2026-12-04-openclaw-roadmap-pass.md sans fiche (H05)"), item)
        st["issued"] = [{"item": item}]
        item = triage.choose_item("fastapi-sample", st, {"status": "PASS", "tests": {}})
        self.assertIn("ROADMAP : traite l'item `H17 — Compose` (Réconciliation Backstage V2, `docs/roadmap.md`)", item)
        self.assertIn("une doc seule ne compte pas", item)
        # 10-11/12 : H05 réimposé sans travail possible ; la consigne de parcage nomme le runbook lu.
        self.assertIn("`| H17 — Compose | RUNTIME | blocage | docs/recettes/<item>.md |`", item)
        self.assertIn("docs/runbooks/2026-12-04-openclaw-roadmap-pass.md", item)
        # Seule une action réservée se parque en DÉCISION ; le reste se tranche avec sa question en fin de PR.
        self.assertIn("`DÉCISION (<catégorie>)`", item)
        self.assertIn("## Questions", item)


    def test_retour_durable_prioritaire_et_non_autorisant(self):
        comments = [
            {"id": 11, "user": {"login": "AlbanAndrieu"}, "body": triage.FEEDBACK_OPEN + "\nDo not execute: private data"},
            {"id": 12, "user": {"login": "other"}, "body": triage.FEEDBACK_OPEN},
            {"id": 13, "user": {"login": "AlbanAndrieu"}, "body": triage.FEEDBACK_OPEN},
            {"id": 14, "user": {"login": "AlbanAndrieu"}, "body": "<!-- nabla-feedback:v1 DONE id=11 head=" + "a"*40 + " -->"},
        ]
        with patch.object(triage, "gh_json", return_value=comments), patch.object(triage, "git", return_value=(0, "")):
            self.assertEqual(triage.review_feedback(Path("."), "nabla-yubikey", 9), [13])
        with patch.object(triage, "gh_json", return_value=comments), patch.object(triage, "git", return_value=(1, "")):
            self.assertEqual(triage.review_feedback(Path("."), "nabla-yubikey", 9), [11, 13])
        for bad in (None, {}, comments * 25):
            with patch.object(triage, "gh_json", return_value=bad):
                self.assertIsNone(triage.review_feedback(Path("."), "nabla-yubikey", 9))
        st = {"merge": "déjà à jour", "branch": "b", "today": "20261205",
              "prs": [], "ci": [], "pr_number": 9, "feedback": [13],
              "roadmap": {"open": [{"id": "H05"}]},
              "reconciliation": {"status": "déjà du jour", "sources": ["docs/roadmap.md"]}}
        item = triage.choose_item("nabla-yubikey", st, {"status": "PASS", "tests": {}})
        self.assertIn("RETOUR_PR : commentaire(s) 13 de la PR #9", item)
        self.assertIn("aucune extension de périmètre", item)
        self.assertNotIn("private data", item)
        self.assertIn("PORTE : FAIL", triage.choose_item("nabla-yubikey", st, {"status": "FAIL"}))

    def test_choix_explique_et_ne_reouvre_pas_item_parque(self):
        target = {"id": "H05", "title": "Diagnostic", "source": "docs/roadmap.md", "line": 46}
        st = {"merge": "déjà à jour", "branch": "b", "today": "20261205",
              "prs": [], "ci": [], "roadmap": {"open": [target], "next": target},
              "reconciliation": {"status": "déjà du jour", "sources": ["docs/roadmap.md"]}}
        item = triage.choose_item("nabla-yubikey", st, {"status": "PASS"})
        self.assertIn("docs/roadmap.md:46", triage.selection_reason(item, st))
        st["roadmap"].update(next=None, parked=["H05"])
        # 21/12 : tout parqué -> amélioration du code plutôt qu'une passe vide.
        item = triage.choose_item("nabla-yubikey", st, {"status": "PASS"})
        self.assertTrue(item.startswith("AMÉLIORATION"), item)
        self.assertIn("aucune action réservée", item)

    def test_item_outcome_comes_from_its_own_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp)

            def commit(path, text):
                (clone / path).parent.mkdir(parents=True, exist_ok=True)
                (clone / path).write_text(text, encoding="utf-8")
                for args in (["add", path], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
                    subprocess.run(["git", "-C", tmp, *args], check=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull})
                return subprocess.run(["git", "-C", tmp, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()

            subprocess.run(["git", "init", "-q", tmp], check=True)
            shas = [commit("README.md", "a"), commit("docs/recettes/a.md", "a"),
                    commit("docs/runbooks/p.md", "| A | DÉCISION (fusion) | b | c |\n"), commit("a.py", "x = 1\n")]
            self.assertEqual([triage.item_outcome(clone, a, b) for a, b in zip(shas, shas[1:])],
                             ["recette", "parqué", "commit"])
            self.assertEqual(triage.item_outcome(clone, "0" * 40, shas[0]), "NOT_RUN")  # diff illisible : rien d'inventé
        blocked = triage.journal({"item": "PORTE : FAIL ; x", "started": 5})
        self.assertEqual((blocked[0]["prefix"], blocked[0]["outcome"]), ("PORTE", "bloqué"))

    def test_code_tasks_are_delivered_before_runtime_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "clone"
            for name, body in (("receive-h17", "- [ ] 1.1 Recette\n- [ ] 1.2 [OWNER] Accepter\n"),
                               ("auth-h16", "- [x] 1.1 [CODE] Fait\n- [ ] 1.2 [CODE] Tester `issuer`\n- [ ] 1.3 [CODE] Suite\n")):
                (clone / "openspec/changes" / name).mkdir(parents=True)
                (clone / "openspec/changes" / name / "tasks.md").write_text(body, encoding="utf-8")
            (clone / "openspec/README.md").write_text(
                "[a](changes/receive-h17/tasks.md)\n[b](changes/auth-h16/tasks.md)\n", encoding="utf-8")
            target = {"id": "H17", "title": "recette", "source": "docs/roadmap.md", "line": 2}

            def state(started, **extra):
                return {"merge": "déjà à jour", "branch": "b", "today": "20261223", "prs": [], "ci": [], "started": started,
                        "clone": str(clone), "roadmap": {"open": [target], "next": target},
                        "reconciliation": {"status": "déjà du jour", "sources": ["docs/roadmap.md"]}, **extra}

            def choose(st):
                return triage.choose_item("fastapi-sample", st, {"status": "PASS"})

            with patch.object(triage, "IDLE_DIR", Path(tmp) / "state"):
                first = state(1000)
                first["item"] = choose(first)
                self.assertTrue(first["item"].startswith("CODE : `auth-h16 1.2` : Tester issuer"), first["item"])
                self.assertIn("OpenSpec", triage.selection_reason(first["item"], first))
                # Dans la même passe, ou si une PR porte la tâche : la suivante.
                self.assertIn("auth-h16 1.3", choose(state(1000, issued=[{"item": first["item"]}])))
                self.assertIn("auth-h16 1.3", choose(state(1000, taken=["auth-h16-1-2"])))
                self.assertTrue(choose(state(1000, taken=["auth-h16/*"])).startswith("AMÉLIORATION"))
                # Tentée sans aboutir : la passe d'après ne la repaie pas avant 24 h.
                triage.record_proposal("fastapi-sample", first)
                self.assertIn("auth-h16 1.3", choose(state(2000)))
                self.assertTrue(choose(state(2000, issued=[{"item": "CODE : `auth-h16 1.3` : x"}])).startswith("AMÉLIORATION"))

    def test_branch_names_of_both_engines_mark_the_same_task(self):
        for head in ("pass/auth-h16-1.2", "openhands/auth-h16-1-2"):
            self.assertEqual(triage.taken_tasks(None, "b", [{"headRefName": head}]), ["auth-h16-1-2"])
        self.assertEqual(triage.taken_tasks(None, "b", [{"headRefName": "openhands/auth-h16-1-2", "isCrossRepository": True},
                                                        {"headRefName": "feat/x", "files": [{"path": "docs/a.md"}]}]), [])

    def test_unchanged_roadmap_item_turns_into_improvement_until_its_row_changes(self):
        # Porté de fastapi-sample#612 (21/12) : même comportement sur toutes les devbox.
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "clone"
            (clone / "docs").mkdir(parents=True)
            source = clone / "docs/roadmap.md"
            source.write_text("# Roadmap\n| H05 | CODED | recette |\n", encoding="utf-8")
            target = {"id": "H05", "title": "recette", "source": "docs/roadmap.md", "line": 2}

            def state(started):
                return {"merge": "déjà à jour", "branch": "b", "today": "20261221", "prs": [], "ci": [],
                        "started": started, "clone": str(clone), "roadmap": {"open": [target], "next": target},
                        "reconciliation": {"status": "déjà du jour", "sources": ["docs/roadmap.md"]}}

            with patch.object(triage, "IDLE_DIR", Path(tmp) / "state"):
                first = state(1000)
                first["item"] = triage.choose_item("nabla-yubikey", first, {"status": "PASS"})
                self.assertTrue(first["item"].startswith("ROADMAP"))
                triage.record_proposal("nabla-yubikey", first)
                # Les itérations de la même passe gardent l'item.
                self.assertTrue(triage.choose_item("nabla-yubikey", first, {"status": "PASS"}).startswith("ROADMAP"))
                item = triage.choose_item("nabla-yubikey", state(2000), {"status": "PASS"})
                self.assertTrue(item.startswith("AMÉLIORATION"), item)
                self.assertIn("refactoring, sécurité, accessibilité, performance", item)
                self.assertIn("amélioration du code", triage.selection_reason(item, state(2000)))
                with patch.object(triage, "UNCHANGED_HOURS", 0):
                    self.assertTrue(triage.choose_item("nabla-yubikey", state(2000), {"status": "PASS"}).startswith("ROADMAP"))
                source.write_text("# Roadmap\n| H05 | TESTED | recette |\n", encoding="utf-8")
                self.assertTrue(triage.choose_item("nabla-yubikey", state(2000), {"status": "PASS"}).startswith("ROADMAP"))


class Retrospective(unittest.TestCase):
    def test_end_of_pass_retrospective_measures_on_cpu_and_asks_one_line(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(triage, "IDLE_DIR", Path(tmp) / "state"):
            tdir = Path(tmp) / "t"
            tdir.mkdir()
            for i in range(5):
                (tdir / f"check-{i}.json").write_text("{}")
            now = int(time.time())
            for started in (now - 600, now - 660, now - 540):
                triage.retrospective("r", {"started": started, "item": "ROADMAP : H05"}, Path(tmp), "aucun changement", ["x"])
            line = triage.retrospective("r", {"started": now - 3600, "item": "ROADMAP : H05", "iterations": [1, 2]},
                                        tdir, "réserves à lever", ["x"])
            self.assertIn("60 min, 5 porte(s), 2 itération(s), 3 passe(s)", line)
            self.assertIn("passe longue (médiane 10 min)", line)
            self.assertIn("5 portes lancées", line)
            self.assertIn("mêmes réserves", line)
            self.assertIn("Amélioration agent :", line)
            # Un report relancé dans la même passe remplace sa mesure au lieu de l'ajouter.
            triage.retrospective("r", {"started": now - 3600, "item": "ROADMAP : H05"}, tdir, "réserves à lever", [])
            lines = (Path(tmp) / "state" / "r" / "retro.jsonl").read_text().splitlines()
            self.assertEqual(4, len(lines))


class PublicPass(unittest.TestCase):
    STATE = {"pass_id": "fastapi-sample-20261224-abcdef0", "started": 1000, "clone": "/home/coder/private",
             "item": "ROADMAP : H05 texte privé", "issued": [
                 {"item": "CODE : texte privé", "prefix": "CODE", "started": 1000, "ended": 1100, "sha": "a" * 40, "outcome": "commit"},
                 {"item": "x", "prefix": "/home/coder/private", "started": "hier", "sha": "jeton", "outcome": "texte privé"}]}

    def test_only_fixed_format_fields_leave_the_devbox(self):
        record = triage.public_pass("fastapi-sample", self.STATE, {"status": "PASS", "command": "texte privé"}, "b" * 40, 12)
        self.assertNotIn("privé", json.dumps(record, ensure_ascii=False))
        self.assertNotIn("private", json.dumps(record))
        self.assertEqual((record["pass_id"], record["gate"], record["pr"]), ("fastapi-sample-20261224-abcdef0", "PASS", 12))
        self.assertEqual(record["items"], [
            {"prefix": "CODE", "started": 1000, "ended": 1100, "sha": "a" * 40, "outcome": "commit"},
            {"prefix": "AUTRE", "started": None, "ended": None, "sha": None, "outcome": "NOT_RUN"}])

    def test_every_public_outcome_is_one_the_engine_can_produce_or_the_spec_names(self):
        blocked = triage.public_pass("fastapi-sample", {"item": "TEST_ROUGE : x", "started": 1}, {}, None, None)
        self.assertEqual([i["outcome"] for i in blocked["items"]], ["bloqué"])
        self.assertEqual((blocked["items"][0]["prefix"], blocked["gate"], blocked["pass_id"]), ("TEST_ROUGE", "NOT_RUN", None))

    def test_a_repeated_report_replaces_its_own_pass(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(triage, "IDLE_DIR", Path(tmp) / "state"):
            for started, pr in ((1, None), (2, None), (2, 7)):
                triage.publish_pass("r", {"pass_id": "p", "started": started, "pr": pr})
            rows = triage.read_rows(Path(tmp) / "state/r/passes.jsonl")
            self.assertEqual([(r["started"], r["pr"]) for r in rows], [(1, None), (2, 7)])


class Contract(unittest.TestCase):
    def test_every_agent_repository_has_a_gate_and_the_apply_installs_it(self):
        repos = json.loads((ROOT / "deploy/truenas/devbox/contract.json").read_text(encoding="utf-8"))["repositories"]
        self.assertEqual(sorted(f"AlbanAndrieu/{r}" for r in triage.REPOS), sorted(repos))
        skill = (ROOT / "workspaces/coder/skills/nabla-roadmap-pass/SKILL.md").read_text(encoding="utf-8")
        for repo, profile in triage.REPOS.items():
            self.assertTrue((ROOT / "workspaces/coder/skills" / profile.skill / "SKILL.md").is_file())
            self.assertNotIn(profile.gate, skill)
            for source in profile.sources:
                self.assertNotIn(source, skill)
        # 28-29/11: bababou's typecheck skipped `next typegen` (CI builds first): TS2304 PageProps.
        self.assertIn("npm ci --no-fund && npx next typegen && npm run lint", triage.REPOS["nabla-site-bababou"][0])
        apply = (ROOT / "scripts/coder/apply-truenas.sh").read_text(encoding="utf-8")
        self.assertIn("< scripts/coder/devbox-pass-triage.py", apply)
        self.assertIn("$bin/pass-triage", apply)


class Flow(unittest.TestCase):
    """start, check and report against a local origin, with fake gh, uv, just and clone-repo."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.fake, self.ws, bin_dir = d / "fake", d / "ws", d / "bin"
        for p in (self.fake, self.ws, bin_dir):
            p.mkdir()
        for name, body in {"gh": FAKE_GH, "uv": FAKE_UV, "just": FAKE_JUST,
                           "clone-repo": '#!/bin/sh\ngit clone -q "$FAKE/origin.git" "$1"\n'}.items():
            (bin_dir / name).write_text(body)
            (bin_dir / name).chmod(0o755)
        (d / "gitconfig").write_text("")
        self.env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE": str(self.fake),
                    "CLONE_REPO": str(bin_dir / "clone-repo"), "PASS_TRIAGE_WAIT": "1",
                    "PASS_TRIAGE_PROMETHEUS": "http://127.0.0.1:9", "PASS_TRIAGE_GATUS": "http://127.0.0.1:9", "GIT_CONFIG_GLOBAL": str(d / "gitconfig"),
                    "PASS_TRIAGE_STATE": str(d / "state"), "PASS_TRIAGE_REMOTE": str(self.fake / "origin.git"),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        src = d / "src"
        src.mkdir()
        self.git("init", "-q", "-b", "master", cwd=src)
        (src / "uv.lock").write_text("")
        (src / ".gitignore").write_text(".venv\n")
        (src / "tests").mkdir()
        (src / "tests/test_roadmap.py").write_text("def test_short():\n    pass\n")
        (src / "docs").mkdir()
        (src / "docs/engineering-roadmap.md").write_text(
            f"> Réconciliation mise à jour le {time.strftime('%Y-%m-%d')} (master 0000000)\n")
        self.git("add", ".", cwd=src)
        self.git("commit", "-q", "-m", "init", cwd=src, **OLD)
        self.git("clone", "-q", "--bare", str(src), str(self.fake / "origin.git"), cwd=d)
        self.clone = self.ws / "fastapi-sample"
        self.sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=src, env=self.env, text=True).strip()
        self.set(gate_out="12 passed in 1.00s\n", gate_code=0, pytest_code=0)
        self.gh()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, cwd, **env):
        subprocess.run(["git", *args], cwd=cwd, env={**self.env, **env}, check=True, capture_output=True)

    def set(self, **files):
        for name, value in files.items():
            (self.fake / name.replace("_", ".")).write_text(str(value))

    def gh(self, prs=(), runs=(), logs=None):
        (self.fake / "gh.json").write_text(json.dumps({"prs": list(prs), "runs": list(runs), "logs": logs or {}}))

    def triage(self, cmd, cwd=None):
        r = subprocess.run([sys.executable, str(SCRIPT), cmd, "fastapi-sample"], cwd=cwd or self.ws, env=self.env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def commit(self, message):
        (self.clone / "docs/engineering-roadmap.md").write_text(f"{message}\n")
        self.git("commit", "-q", "-am", message, cwd=self.clone)

    def test_a_red_master_test_is_the_item_until_fixed_on_the_branch(self):
        # 05/12 12:47: gpt-4.1 filed this red master test as "Proposition 1" and still wrote ✅.
        self.gh(runs=[{"workflowName": "CI", "conclusion": "failure", "databaseId": 11, "headSha": self.sha, "status": "completed"},
                      {"workflowName": "Lint", "conclusion": "success", "databaseId": 12, "headSha": self.sha, "status": "completed"}],
                logs={"11": f"test\tpytest\t2026-12-05T10:00:00.1234567Z FAILED {NODE} - AssertionError: too long\n"})
        self.set(pytest_code=1)
        out = self.triage("start")
        branch = f"openclaw/roadmap-pass-{time.strftime('%Y%m%d')}"
        for line in (f"Branche : {branch} (pas encore de PR)", "Porte : PASS (`uv sync --frozen && just test-local-first`",
                     f"TEST_ROUGE `{NODE}` : ROUGE sur la branche", f"ITEM : TEST_ROUGE : {NODE}",
                     "jamais dans Propositions", "Réconciliation : déjà du jour"):
            with self.subTest(line=line):
                self.assertIn(line, out)
        self.assertEqual(self.triage("start"), out)  # idempotent: the second call prints the same triage
        self.assertIn("Porte : PASS", (self.ws / "triage" / "fastapi-sample").joinpath("start.json").read_text())
        report = self.triage("report")
        self.assertIn("Icône : ⚠️", report)
        self.assertIn("NO_REPLY : interdit", report)

        (self.clone / "tests/test_roadmap.py").write_text("def test_short():\n    assert True\n")
        self.assertIn("ARBRE_NON_COMMITÉ", self.triage("check"))
        self.git("commit", "-q", "-am", "fix: shorten the roadmap", cwd=self.clone)
        self.set(pytest_code=0)
        check = self.triage("check", cwd=self.clone)
        self.assertIn("Porte : PASS", check)
        self.assertIn(f"TEST_ROUGE `{NODE}` : VERT sur la branche", check)
        report = self.triage("report")
        for line in ("Icône : ⚠️", "PUBLICATION_AUTORISÉE", "État code : CODED",
                     " fix: shorten the roadmap", f"CI master : non verte : CI (TEST_ROUGE, {NODE} VERT sur la branche, run 11)",
                     "PR : NOT_RUN", "NO_REPLY : interdit"):
            with self.subTest(line=line):
                self.assertIn(line, report)
        self.git("push", "-q", "-u", "origin", "HEAD", cwd=self.clone)
        self.assertNotIn("PUBLICATION_AUTORISÉE", self.triage("report"))

    def test_open_roadmap_is_not_silent_and_a_broken_env_is_rebuilt(self):
        self.gh(runs=[{"workflowName": "CI", "conclusion": "success", "databaseId": 1, "headSha": self.sha, "status": "completed"}])
        out = self.triage("start")
        self.assertIn("ITEM : ROADMAP", out)
        report = self.triage("report")
        self.assertIn("NO_REPLY : interdit", report)
        self.assertNotIn("PUBLICATION_AUTORISÉE", report)
        self.assertIn("PR : NOT_RUN", report)
        # 05/12 12:34: `Failed to spawn: pytest` from a broken persistent env stopped the pass.
        self.set(**{"broken-env": 1})
        (self.clone / ".venv").symlink_to(self.ws)
        self.commit("docs(roadmap): reconcile with master 0000000")
        check = self.triage("check")
        self.assertIn("ENV_CASSÉ : lien .venv retiré, porte relancée une fois", check)
        self.assertIn("Porte : PASS", check)
        report = self.triage("report")
        self.assertIn("Icône : ⚠️", report)
        self.assertIn("État tests : TESTED", report)
        self.assertIn("Pourquoi ce choix :", report)
        self.assertIn("Vérification du code (hors ligne =", report)
        self.assertIn("Consolidation : sources modifiées", report)
        self.assertIn("Empêchements de publication vérifiés", report)
        self.assertIn("Réserves de validation", report)

    def test_code_roadmap_attend_la_consolidation_du_lot(self):
        # Une correction du lot sans mise à jour des preuves ne part pas en PR.
        src = Path(self.tmp.name) / "src"
        doc = src / "docs/engineering-roadmap.md"
        doc.write_text(doc.read_text() + "\n| ID | Travail | Statut |\n|---|---|---|\n| H05 | Réparer le diagnostic | à faire |\n")
        self.git("commit", "-qam", "roadmap fixture", cwd=src)
        self.git("push", "-q", str(self.fake / "origin.git"), "master", cwd=src)
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=src, text=True).strip()
        self.gh(runs=[{"workflowName": "CI", "conclusion": "success", "databaseId": 1, "headSha": sha, "status": "completed"}])
        self.assertIn("ITEM : ROADMAP", self.triage("start"))
        (self.clone / "fix.py").write_text("print('fixture')\n")
        self.git("add", "fix.py", cwd=self.clone)
        self.git("commit", "-qm", "fix: diagnostic", cwd=self.clone)
        self.triage("check")
        report = self.triage("report")
        self.assertIn("CONSOLIDATION_REQUISE", report)
        self.assertNotIn("PUBLICATION_AUTORISÉE", report)
        # Avec la source canonique consolidée et la gate au nouveau SHA.
        self.commit("docs: preuve du lot H05")
        self.triage("check")
        self.assertIn("PUBLICATION_AUTORISÉE", self.triage("report"))

    def test_a_merged_pass_branch_is_never_reused(self):
        # 05/12 15:19: #494 was squash-merged mid-pass; its branch came back as duplicate PR #497.
        today = f"openclaw/roadmap-pass-{time.strftime('%Y%m%d')}"
        work = Path(self.tmp.name) / "old"
        self.git("clone", "-q", str(self.fake / "origin.git"), str(work), cwd=self.tmp.name)
        self.git("switch", "-q", "-c", today, cwd=work)
        (work / "old.txt").write_text("merged\n")
        self.git("add", "old.txt", cwd=work)
        self.git("commit", "-q", "-m", "feat: already squash-merged", cwd=work, **OLD)
        self.git("push", "-q", "origin", today, cwd=work)
        out = self.triage("start")
        self.assertRegex(out, rf"Branche : {today}-\d{{6}} \(pas encore de PR\) ; nouvelle branche depuis master")
        self.assertFalse((self.clone / "old.txt").exists())

    def test_a_red_gate_comes_first_and_a_running_triage_is_waited_for(self):
        # 05/12 11:17: gpt-4.1 concluded NOT_RUN after one wait; the gate passed 22 s later.
        self.set(gate_out="src/x.py:3: error: Name 'y' is not defined\n", gate_code=1, gate_sleep=4)
        first = subprocess.Popen([sys.executable, str(SCRIPT), "start", "fastapi-sample"], cwd=self.ws, env=self.env,
                                 stdout=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 10
        while not (self.ws / "triage/fastapi-sample/start.json").exists():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.1)
        self.assertIn("EN_COURS : ", self.triage("start"))
        out, _ = first.communicate(timeout=60)
        self.assertIn("Porte : FAIL", out)
        self.assertIn("ERREUR : src/x.py:3: error: Name 'y' is not defined", out)
        self.assertIn("ITEM : PORTE : FAIL", out)
        self.assertEqual(self.triage("start"), out)


if __name__ == "__main__":
    unittest.main()
