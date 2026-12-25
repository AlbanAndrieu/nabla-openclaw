"""Score de confiance et d'efficacité des PR de l'agent (scripts/coder/pr-scorecard.py)."""
import base64
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("scorecard", ROOT / "scripts/coder/pr-scorecard.py")
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)
spec = importlib.util.spec_from_file_location("triage", ROOT / "scripts/coder/devbox-pass-triage.py")
triage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(triage)


class Langfuse(unittest.TestCase):
    PASS = {"version": 1, "pass_id": "nabla-compose-20261224-abcdef0", "repo": "nabla-compose", "mode": "roadmap",
            "started": 1000, "ended": 2000, "head": "a" * 40, "pr": 7, "gate": "PASS", "items": [
                {"prefix": "CODE", "started": 1000, "ended": 1500, "sha": "b" * 40, "outcome": "commit"},
                {"prefix": "ROADMAP", "started": 1500, "ended": None, "sha": None, "outcome": "bloqué"}]}

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "passes.jsonl"
        self.write(self.PASS)
        self.sent, self.scores, self.keys = [], [], {"LANGFUSE_PASS_PUBLIC_KEY": "pub", "LANGFUSE_PASS_SECRET_KEY": "sec"}

    def write(self, *passes):
        self.file.write_text("".join(json.dumps(p) + "\n" for p in passes), encoding="utf-8")

    def accept(self, path, payload, *_):
        (self.sent if path == sc.OTLP_PATH else self.scores).append(payload)

    def export(self, now=10_000, read=lambda query: {}, send=None, env=None, history=()):
        rows = self.file.with_name("history.jsonl")
        rows.write_text("".join(json.dumps(r) + "\n" for r in history), encoding="utf-8")
        with patch.dict(os.environ, self.keys if env is None else env):
            return sc.export_passes(self.file, now=now, read=read, send=send or self.accept, history=rows)

    def spans(self, n=0):
        return self.sent[n]["resourceSpans"][0]["scopeSpans"][0]["spans"]

    @staticmethod
    def attrs(span):
        return {a["key"]: a["value"].get("stringValue") for a in span["attributes"]}

    def test_one_trace_per_pass_one_span_per_item_with_its_cost(self):
        first = sc.item_windows(self.PASS)[0][0]
        self.assertEqual(self.export(read=lambda query: {first: {"model": "gpt-4.1", "requests": 3, "usd": 0.5}}), 0)
        root, code, blocked = self.spans()
        self.assertEqual({s["traceId"] for s in (root, code, blocked)}, {sc.trace_id(self.PASS)})
        self.assertEqual({code["parentSpanId"], blocked["parentSpanId"]}, {root["spanId"]})
        self.assertEqual(self.attrs(root)["langfuse.session.id"], "nabla-compose")
        meta = "langfuse.observation.metadata."
        self.assertEqual([self.attrs(code)[meta + k] for k in ("outcome", "model", "requests", "usd")], ["commit", "gpt-4.1", "3", "0.5"])
        self.assertEqual((blocked["endTimeUnixNano"], self.attrs(blocked)[meta + "requests"]), (str(2000 * 10**9), "0"))
        # LiteLLM trace déjà le coût : ne jamais l'ajouter aux totaux de Langfuse.
        self.assertNotIn("cost_details", json.dumps(self.sent))

    def test_routing_uses_measured_cost_and_separates_functional_delivery(self):
        item = self.PASS["items"][0] | {"routing": "pass-routing/v1", "type": "DOC", "lane": "maintenance",
                                         "functional_delivery": False, "model_requested": "litellm_proxy/gpt-4.1-code",
                                         "models_observed": ["gpt-4.1-code"], "cost": 0.12, "tokens": "NOT_RUN",
                                         "skills": "NOT_RUN"}
        self.write(self.PASS | {"items": [item]})
        def no_legacy_spend(_):
            self.fail("v1 must not attribute worker cost to devbox")
        self.assertEqual(self.export(read=no_legacy_spend), 0)
        attrs = self.attrs(self.spans()[1])
        self.assertEqual(attrs["langfuse.observation.metadata.cost"], "0.12")
        self.assertEqual(attrs["langfuse.observation.metadata.tokens"], "NOT_RUN")
        self.assertEqual([x["value"] for x in self.scores if x["name"] == "functional_delivery"], [0.0])

    def test_replayed_export_sends_nothing_and_ids_are_stable(self):
        self.export()
        self.export()
        self.assertEqual(len(self.sent), 1)
        again = self.PASS | {"started": 1001}  # même PASS_ID, autre passe
        self.write(self.PASS, again)
        self.export()
        self.assertEqual({s["traceId"] for s in self.spans(1)}, {sc.trace_id(again)})
        self.assertNotEqual(sc.trace_id(again), sc.trace_id(self.PASS))

    def test_a_running_pass_waits(self):
        self.assertEqual(self.export(now=2000 + sc.SETTLED - 1), 0)
        self.assertEqual(self.sent, [])

    def test_unreadable_spendlogs_never_estimate_a_cost(self):
        def broken(query):
            raise subprocess.CalledProcessError(255, "ssh")
        self.assertEqual(self.export(read=broken), 0)
        items = [self.attrs(s) for s in self.spans()[1:]]
        self.assertEqual({a["langfuse.observation.metadata.cost"] for a in items}, {"NOT_RUN"})
        self.assertFalse(any("langfuse.observation.metadata.usd" in a for a in items))

    def test_missing_key_or_failed_send_marks_nothing_exported(self):
        self.assertEqual(self.export(env={"LANGFUSE_PASS_PUBLIC_KEY": "", "LANGFUSE_PASS_SECRET_KEY": ""}), 3)

        def refused(*_):
            raise ValueError("HTTP_401")
        self.assertEqual(self.export(send=refused), 1)
        self.assertEqual(self.export(), 0)
        self.assertEqual(len(self.sent), 1)

    def test_each_item_gets_its_outcome_score(self):
        items = [{"prefix": "X", "started": 1000, "ended": 1500, "sha": None, "outcome": o}
                 for o in ("commit", "recette", "question", "parqué", "bloqué", "NOT_RUN")]
        self.write(self.PASS | {"items": items})
        self.export()
        spans = [s["spanId"] for s in self.spans()[1:]]
        self.assertEqual([(s["observationId"], s["value"]) for s in self.scores],
                         list(zip(spans, (1.0, 0.5, 0.5, 0.0, 0.0))))  # NOT_RUN : aucune note

    def test_pr_scores_wait_for_the_pr_to_close_and_go_to_its_last_pass(self):
        later = self.PASS | {"started": 1200}
        self.write(later, self.PASS)
        row = {"pr": "nabla-compose#7", "state": "OPEN", "confidence": 4, "efficiency": 8, "usd": 2.0}
        self.export(history=[row])
        self.assertEqual({s["name"] for s in self.scores}, {"outcome"})
        self.scores.clear()
        closed = [row, row | {"state": "MERGED", "confidence": 9}]
        self.export(history=closed)
        self.assertEqual({s["name"]: s["value"] for s in self.scores}, {"confidence": 9, "efficiency": 8, "usd_per_point": 0.25})
        self.assertEqual({s["traceId"] for s in self.scores}, {sc.trace_id(later)})
        self.export(history=closed)
        self.assertEqual((len(self.sent), len(self.scores)), (1, 3))

    def test_an_interrupted_export_resumes_without_sending_twice(self):
        def cut(path, payload, *_):
            if self.scores:
                raise OSError("coupure")
            self.accept(path, payload)
        self.assertEqual(self.export(send=cut), 1)
        self.assertEqual(self.export(), 0)
        self.assertEqual((len(self.sent), len({s["id"] for s in self.scores}), len(self.scores)), (1, 2, 2))

    def test_a_suspicious_field_is_masked_and_its_item_reported(self):
        token = "gh" + "p_" + "a" * 36
        self.write(self.PASS | {"items": [self.PASS["items"][0], self.PASS["items"][1] | {"outcome": token}]})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.export()
        self.assertNotIn(token, json.dumps(self.sent) + json.dumps(self.scores) + out.getvalue())
        self.assertEqual(self.attrs(self.spans()[2])["langfuse.observation.metadata.outcome"], "<expurgé>")
        self.assertIn("item 2", out.getvalue())

    def test_transport_sends_basic_auth_and_refuses_partial_success(self):
        seen, answers = [], [(200, b"{}"), (200, b'{"partialSuccess":{"rejectedSpans":"1"}}'), (401, b"sec")]

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                seen.append((self.path, self.headers["Authorization"], self.rfile.read(int(self.headers["Content-Length"]))))
                status, body = answers[len(seen) - 1]
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            sc.post(sc.OTLP_PATH, {"resourceSpans": []}, "pub", "sec", server.server_address)
            for reason in ("SPANS_REFUSES", "HTTP_401"):
                with self.assertRaisesRegex(ValueError, f"^{reason}$"):
                    sc.post(sc.OTLP_PATH, {}, "pub", "sec", server.server_address)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
        self.assertEqual(seen[0], (sc.OTLP_PATH, "Basic " + base64.b64encode(b"pub:sec").decode(), b'{"resourceSpans": []}'))


def pr(title, files, state="MERGED", ci="SUCCESS", add=40, body=""):
    return {"title": title, "files": [{"path": f} for f in files], "state": state, "additions": add, "deletions": 0,
            "statusCheckRollup": [{"conclusion": ci}], "body": body}


class Scorecard(unittest.TestCase):
    def test_code_with_tests_beats_docs_only(self):
        code = sc.score(pr("feat(h05): collecteur", ["scripts/a.py", "tests/test_a.py"]))
        docs = sc.score(pr("docs(roadmap): H05 parqué", ["docs/roadmap.md"]))
        self.assertEqual((code["confidence"], code["efficiency"]), (10, 9))
        self.assertTrue(docs["docs_only"])
        self.assertLessEqual(docs["efficiency"], 3)  # le homelab ne gagne rien à une PR de docs seules
        self.assertEqual(docs["confidence"], 10)

    def test_red_closed_or_taken_over_pr_loses_confidence(self):
        self.assertEqual(sc.score(pr("fix: x", ["a.py"], state="CLOSED", ci="FAILURE"))["confidence"], 2)
        taken = sc.score(pr("fix: x", ["a.py"], body="🤖 Generated with [Claude Code](https://claude.com/claude-code)"))
        self.assertEqual(taken["confidence"], 9)
        # Notre propre pied ne compte pas comme une reprise humaine.
        own = sc.score(pr("fix: x", ["a.py"], body="corps\n\n" + sc.MARK + "\nClaude Code\n" + sc.END))
        self.assertFalse(own["takeover"])

    def test_footer_is_replaced_not_duplicated(self):
        row = {"confidence": 8, "efficiency": 7, "model": "gpt-6-astra", "requests": 23,
               "tokens_in": 705707, "tokens_out": 2300, "usd": 1.98}
        once = sc.with_footer("Résumé", sc.footer(row))
        twice = sc.with_footer(once, sc.footer(row | {"confidence": 10}))
        self.assertEqual(twice.count(sc.MARK), 1)
        self.assertIn("| 10/10 | 7/10 | gpt-6-astra | 23 |", twice)
        self.assertIn("0.283 USD", once)  # coût par point d'efficacité
        self.assertTrue(twice.startswith("Résumé"))

    def test_spend_keeps_the_dominant_model_and_sums(self):
        out = "nabla-compose#1|gpt-6-astra|20|700|20|1.5\nnabla-compose#1|gpt-4.1|3|100|5|0.1\nbad line\n"
        self.assertEqual(sc.parse_spend(out)["nabla-compose#1"],
                         {"model": "gpt-6-astra", "requests": 23, "tokens_in": 800, "tokens_out": 25, "usd": 1.6})

    def test_each_pr_is_charged_to_its_executor_key_only(self):
        at = "2026-12-20T01:00:00Z"
        sql = sc.spend_query([{"repo": "r", "number": 1, "createdAt": at, "headRefName": "openclaw/roadmap-pass-1"},
                              {"repo": "r", "number": 2, "createdAt": at, "headRefName": "openhands/roadmap-pass-1"}])
        self.assertIn(f"('r#1', timestamptz '{at}' - interval '30 minutes', timestamptz '{at}', 'openclaw-pass')", sql)
        self.assertIn(f"('r#2', timestamptz '{at}' - interval '30 minutes', timestamptz '{at}', 'openhands')", sql)
        self.assertIn("v.key_alias = w.k ", sql)
        self.assertNotIn("key_alias = '", sql)  # aucune clé commune à toutes les PR
        row = {"confidence": 5, "efficiency": 5, "executor": "openhands"}
        self.assertIn("(clé `openhands`)", sc.footer(row))

    def test_unmeasured_prs_do_not_lower_the_average_cost(self):
        base = {"created": "2026-12-22T10:00:00Z", "job": "j", "confidence": 5, "efficiency": 5}
        data = sc.trend([base | {"pr": "r#1", "usd": 2.0}, base | {"pr": "r#2"},
                         base | {"pr": "r#3", "executor": "openhands"}], datetime(2026, 12, 23, tzinfo=timezone.utc))
        line = sc.qualification_line(data)
        self.assertIn("devbox 2 PR 5.0/5.0 2.00 USD/PR (1 mesurées)", line)
        self.assertIn("openhands 1 PR 5.0/5.0 coût non mesuré", line)

    def test_openhands_prs_are_scored_apart_from_the_devbox(self):
        self.assertEqual(sc.executor_of("openhands/roadmap-pass-20261223"), "openhands")
        self.assertEqual(sc.executor_of("openclaw/openhands-x"), "openhands")
        self.assertEqual(sc.executor_of("openclaw/roadmap-pass-1"), "devbox")
        self.assertEqual(sc.job_of("nabla-compose", "openhands/roadmap-pass-1"), "nabla-compose-roadmap-pass")
        now = datetime(2026, 12, 23, tzinfo=timezone.utc)
        base = {"created": "2026-12-22T10:00:00Z", "job": "j", "efficiency": 5}
        data = sc.trend([base | {"pr": "r#1", "confidence": 9},  # ancien relevé sans exécutant : devbox
                         base | {"pr": "r#2", "confidence": 3, "executor": "openhands"}], now)
        self.assertEqual(data["last7"]["exécutant:devbox"]["confidence"], 9.0)
        self.assertEqual(data["last7"]["exécutant:openhands"]["confidence"], 3.0)

    def test_sf04_qualification_needs_volume_and_parity(self):
        dev = {"prs": 15, "confidence": 8.9, "efficiency": 6.3}
        line = lambda oh: sc.qualification_line({"last7": {"exécutant:openhands": oh, "exécutant:devbox": dev}})  # noqa: E731
        self.assertIn("QUALIFIÉE", line({"prs": 6, "confidence": 9.0, "efficiency": 6.3}))
        low = line({"prs": 4, "confidence": 7.2, "efficiency": 4.5})
        self.assertIn("non qualifiée (4/5 PR OpenHands, confidence 7.2 < 8.9, efficiency 4.5 < 6.3)", low)
        self.assertIn("non qualifiée (confidence", line({"prs": 9, "confidence": 8.0, "efficiency": 7.0}))
        self.assertIn("NOT_RUN", sc.qualification_line({"last7": {"exécutant:devbox": dev}}))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.json"
            self.assertIsNone(triage.qualification_line(f))
            f.write_text(json.dumps({"lines": {"tout": "x"}}))
            self.assertIsNone(triage.qualification_line(f))
            f.write_text(json.dumps({"lines": {"qualification": low}}))
            self.assertEqual(triage.qualification_line(f), low)

    def test_collect_keeps_exact_prefixes_without_duplicates(self):
        pages = {"openclaw/": [{"number": 1, "headRefName": "openclaw/roadmap-pass-1"},
                               {"number": 2, "headRefName": "feat/openclaw/x"}],
                 "openhands/": [{"number": 3, "headRefName": "openhands/roadmap-pass-1"},
                                {"number": 3, "headRefName": "openhands/roadmap-pass-1"}]}

        def fake_run(cmd, **_):
            prefix = cmd[cmd.index("--search") + 1].split()[0].removeprefix("head:")
            return subprocess.CompletedProcess(cmd, 0, json.dumps(pages[prefix] if "nabla-compose" in cmd[4] else []))

        orig, sc.subprocess.run = sc.subprocess.run, fake_run
        try:
            got = sorted(p["number"] for p in sc.collect("2026-12-01"))
        finally:
            sc.subprocess.run = orig
        self.assertEqual(got, [1, 3])

    def test_trend_compares_last_week_with_the_previous_one(self):
        now = datetime(2026, 12, 20, tzinfo=timezone.utc)
        rows = [{"pr": "r#1", "created": "2026-12-18T10:00:00Z", "job": "r-roadmap-pass", "model": "gpt-6-astra",
                 "confidence": 9, "efficiency": 8, "usd": 2.0},
                {"pr": "r#2", "created": "2026-12-10T10:00:00Z", "job": "r-roadmap-pass", "model": "gpt-4.1",
                 "confidence": 6, "efficiency": 3, "usd": 1.0}]
        data = sc.trend(rows + [rows[0] | {"confidence": 10}], now)  # dernier relevé d'une PR retenu
        self.assertEqual(data["last7"]["tout"]["confidence"], 10.0)
        line = sc.trend_line(data, "job:r-roadmap-pass")
        self.assertIn("confiance 10.0 (+4.0)", line)
        self.assertIn("efficacité 8.0 (+5.0)", line)

    def test_pass_report_prints_the_precomputed_trend_or_not_run(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.json"
            self.assertIn("NOT_RUN", triage.scorecard_line("r", f))
            f.write_text(json.dumps({"lines": {"job:r-roadmap-pass": "Tendance 7 j (job:r-roadmap-pass) : 2 PR"}}))
            self.assertEqual(triage.scorecard_line("r", f), "Tendance 7 j (job:r-roadmap-pass) : 2 PR")
            f.write_text("{")
            self.assertIn("NOT_RUN", triage.scorecard_line("r", f))


    def test_low_efficiency_job_gets_a_code_only_instruction(self):
        low = "Tendance 7 j (job:r-roadmap-pass) : 3 PR, confiance 9.0, efficacité 0.7, coût 1.97 USD"
        self.assertIn("EFFICACITÉ_BASSE", triage.efficiency_note(low))
        self.assertIsNone(triage.efficiency_note(low.replace("efficacité 0.7", "efficacité 8.1")))
        self.assertIsNone(triage.efficiency_note(low.replace("3 PR", "2 PR")))  # trop peu de PR pour juger
        self.assertIsNone(triage.efficiency_note("Tendance : NOT_RUN (aucun relevé pr-scorecard)"))


class DocChurn(unittest.TestCase):
    """nabla-yubikey#25 : commits « revérifier » sur des lots inchangés et runbook verbeux."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "r"
        self.repo.mkdir()
        # Le gabarit git global appelle pre-commit : un faux, neutre, pour ce dépôt jetable.
        fake = Path(self.tmp.name) / "bin"
        fake.mkdir()
        (fake / "pre-commit").write_text("#!/bin/sh\nexit 0\n")
        (fake / "pre-commit").chmod(0o755)
        self.env = dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}")
        self.git("init", "-q", "-b", "master")
        self.commit({"scripts/a.py": "x = 1\n"}, "init")
        self.start = self.git("rev-parse", "HEAD").strip()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.repo,
                              env=self.env, check=True, capture_output=True, text=True).stdout

    def commit(self, files, message):
        for name, text in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        self.git("add", *files)
        self.git("commit", "-q", "-m", message)

    def test_code_pass_with_two_doc_commits_is_accepted(self):
        self.commit({"scripts/a.py": "x = 2\n", "docs/roadmap.md": "lot 5\n"}, "fix: lot 5")
        self.commit({"docs/roadmap.md": "lot 5 preuve\n"}, "docs: preuve")
        self.commit({"README.md": "x\n"}, "docs: lien")
        self.assertEqual(triage.doc_churn(self.repo, self.start), [])

    def test_reverify_commits_and_long_runbook_are_refused(self):
        for i in range(3):
            self.commit({"docs/roadmap.md": f"lot {i} revérifié\n"}, f"docs: revérifier {i}")
        self.commit({"docs/runbooks/pass.md": "constat\n" * 121}, "docs: runbook")
        reasons = triage.doc_churn(self.repo, self.start)
        self.assertTrue(any(r.startswith("COMMITS_DOCUMENTAIRES : 4 commits") for r in reasons), reasons)
        self.assertTrue(any(r.startswith("RUNBOOK_VERBEUX : +121") for r in reasons), reasons)
        self.assertIn(f"git reset --soft {self.start[:12]}", reasons[0])

    def test_unreadable_history_blocks(self):
        self.assertEqual(triage.doc_churn(self.repo, "0" * 40), ["journal documentaire de la passe non vérifié"])


if __name__ == "__main__":
    unittest.main()
