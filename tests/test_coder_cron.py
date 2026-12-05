"""Offline guardrails of the daily coder jobs: one Draft PR, never master or workflows."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
NAME = "fastapi-sample-daily-improvement"
ROADMAP = "roadmap-pass"
REPOS = ("nabla-compose", "fastapi-sample", "nabla-site-alban", "nabla-site-bababou", "nabla-yubikey")
REFEREE = "nabla-compose-infra-referee"
REFEREE_SESSION = "agent:coder:nabla-compose-infra"
REFEREE_SKILL = "skills/nabla-infra-referee/SKILL.md"
SCHEDULE = re.compile(r'\n  ([a-z-]+)\) schedule="(\d+) (\d+|\d+-\d+(?:/\d+)?) \* \* \*" timeout=(\d+)')


def hours(field):
    span, _, step = field.partition("/")
    first, _, last = span.partition("-")
    return range(int(first), int(last or first) + 1, int(step or 1))


def schedules():
    """Job name -> (start minutes of the day, timeout in minutes)."""
    script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
    return {name: ([h * 60 + int(m) for h in hours(field)], int(t) // 60)
            for name, m, field, t in SCHEDULE.findall(script)}


class CoderCron(unittest.TestCase):
    def test_job_model_overrides_are_allowed_and_served(self):
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        seed = json.loads((ROOT / "deploy/truenas/openclaw.json").read_text(encoding="utf-8"))
        overrides = dict(re.findall(r'\n  ([a-z-]+)\) schedule="[^"]+" timeout=\d+ model=(\S+)', script))
        # 04/12: the daily job runs on the coding model; 05/12: the roadmap passes too (gpt-4.1
        # skipped written rules). The referee and the security audit keep gpt-4.1.
        # 05/12 13:43: codex without reasoning stopped after the clone; its jobs run with thinking medium.
        self.assertIn('[[ $model == */gpt-5.3-codex ]] && thinking=medium', script)
        self.assertIn("${thinking:+--thinking $thinking}", script)
        self.assertEqual(overrides, {NAME: "litellm-coder/gpt-5.3-codex",
                                     **{f"{r}-{ROADMAP}": "litellm-coder/gpt-5.3-codex" for r in REPOS}})
        for ref in overrides.values():
            provider, _, model = ref.partition("/")
            self.assertIn(ref, seed["agents"]["defaults"]["modelPolicy"]["allow"])
            self.assertIn(model, [m["id"] for m in seed["models"]["providers"][provider]["models"]])
            # Without `reasoning: true`, OpenClaw sends no reasoning_effort and --thinking does nothing.
            entry = next(m for m in seed["models"]["providers"][provider]["models"] if m["id"] == model)
            self.assertTrue(entry.get("reasoning"), model)
        self.assertIn("${model:+--model $model}", script)

    def test_message_keeps_the_guardrails(self):
        message = (ROOT / f"policies/cron/{NAME}.message.md").read_text(encoding="utf-8")
        # Daily job = accuracy of fastapi-sample probes against the real TrueNAS state.
        for marker in ("openclaw/daily-", "EN ATTENTE", "PR Draft", ".github/workflows/",
                       "uv sync --frozen", "Jamais de merge", "dernière ligne de sa sortie",
                       "`FAUSSE_ALERTE`", "`PANNE_RATÉE`", "Justesse =", "`fastapi-sample-roadmap-pass`",
                       "`RIEN À CORRIGER` n'est permis qu'avec une justesse de 100 %",
                       # 28/11 00:45: four AUTOMATION_FAILED and raw tar output in one report.
                       "12 lignes au plus", "jamais la sortie brute de `tar`", "`AUTOMATION_FAILED` n'apparaît qu'une fois",
                       "http://172.17.0.24:9090/api/v1/query?query=up",
                       # 04/12: one read during a redeploy returned an empty board (221 unknown).
                       "grep -q '^pending ' || break; sleep 20", "`NOT_RUN (tableau pending)`",
                       # 05/12 00:45: gpt-5.3-codex looked for a missing `skills_read` tool and stopped.
                       "`skills/fastapi-sample-dev/SKILL.md` avec ton outil `read`",
                       # gpt-4.1 is the only model: the prompt forces a tool call (23/11 invented PASS).
                       "Première action, obligatoire : appelle ton outil `exec`"):
            with self.subTest(marker=marker):
                self.assertIn(marker, message)
        self.assertNotRegex(message, r"(?i)(?:ghp_|github_pat_|sk-[a-z0-9]{12,}|token\s*=)")

    def test_session_messages_need_owner_validation(self):
        contract = (ROOT / "workspaces/coder/AGENTS.md").read_text(encoding="utf-8")
        for marker in ("Dans une conversation, chaque envoi exige la", "n'envoie que sur un « Oui » explicite",
                       f"`{REFEREE_SESSION}`", "au plus 2 envois par exécution", "Tout autre",
                       "le référent n'envoie jamais"):
            with self.subTest(marker=marker):
                self.assertIn(marker, contract)

    def test_contract_exception_names_this_job_only(self):
        contract = (ROOT / "workspaces/coder/AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(f"`{NAME}`", contract)
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        self.assertIn(f"name=${{1:-{NAME}}}", script)
        # Every job runs isolated except the one persistent referee session.
        self.assertIn("\nsession=isolated\n", script)
        self.assertEqual(script.count("session=session:"), 1)
        self.assertIn("--agent coder --session $session", script)
        self.assertTrue(re.search(r"--declaration-key \$name", script))


class RoadmapPassCron(unittest.TestCase):
    def test_message_points_to_the_skill_and_its_branch_only(self):
        message = (ROOT / f"policies/cron/{ROADMAP}.message.md").read_text(encoding="utf-8")
        # 28/11, owner: a pass that brings nothing new stays silent; never a push to master (GH013, 27/11).
        for marker in ("skills/nabla-roadmap-pass/SKILL.md", "Réponds exactement `NO_REPLY`", "aucun commit, aucune PR ouverte ni poussée",
                       "**jamais sur `master`**", "AUTOMATION_FAILED",
                       "openclaw/roadmap-pass-", "openclaw/fix-pr-", "jamais de push sur une autre branche",
                       "étapes 0 à 7", "PR Draft", "Jamais de merge",
                       # 28/11: bababou concluded "no commit" three times on a red TS2304 gate.
                       "**Porte rouge = le travail de la passe.**", "jamais `✅`, jamais\n`NO_REPLY`",
                       "« Aucun item traitable » n'est pas une conclusion", "même déjà signalé",
                       # PageProps comes from `next typegen`, which bababou's typecheck skipped.
                       "`next typegen`"):
            with self.subTest(marker=marker):
                self.assertIn(marker, message)
        self.assertNotRegex(message, r"(?i)(?:ghp_|github_pat_|sk-[a-z0-9]{12,}|token\s*=)")

    def test_skill_keeps_the_owner_directive_and_offline_limits(self):
        skill = (ROOT / "workspaces/coder/skills/nabla-roadmap-pass/SKILL.md").read_text(encoding="utf-8")
        for marker in ("consolide la et recommandations la boucle trois fois", "status/homelab-health.json", "coder_budget",
                       # 28-29/11: bababou's typecheck skips `next typegen` (CI builds first): TS2304 PageProps.
                       "`npm ci --no-fund && npx next typegen && npm run lint",
                       "fastapi-sample.fastapicloud.dev/livez", "http://172.17.0.24:9090/api/v1/alerts", "sans jamais pousser sur la branche de la",
                       "au plus **2 PR par passe**", "isCrossRepository", "ne le demande jamais",
                       "« Aucun item traitable » sans cette liste est une passe ratée",
                       "au moins un commit de code", "--experimental-test-coverage",
                       # 30/11 22:26 and 23:13: passes ended their turn while an unbounded coverage run went on.
                       "`timeout 110 uv run pytest -q --cov", "`timeout 110 node --test", "timeout 110 python3 -m\ntrace",
                       "une sortie 124 vaut `NOT_RUN` (délai)",
                       # 01/12 23:36: coverage without yieldMs went to the background after a minute.
                       "restent bornées par `timeout 110` et se lancent avec `exec` et\n`yieldMs: 120000`",
                       # 29/11: passes without a commit still wrote a check mark; the icon now comes from a command.
                       "grep -vc 'docs(roadmap)'", 'echo "commits_code=$n porte=$g"', '"") g=NOT_RUN ;;', "`porte=NOT_RUN` : la porte\ntourne encore",
                       "et la dernière ligne de sa sortie",
                       "jamais `DEPLOYED` ni `ACCEPTED`", ".github/workflows/", "BLOQUÉ: push",
                       "questions restantes, numérotées", "git log --oneline origin/master..HEAD",
                       "n'est **pas** un", "`files=0`", "la mettre à jour avec `master`",
                       "gain d'au moins 10 %", "Une passe qui ne fait que consolider la roadmap",
                       "Seulement si les étapes 2 à 4 ont produit au moins un commit de code",
                       # 27/11, fastapi-sample#460: Ready PR, one-line notes file, roadmap left at 22/11.
                       "**Réconcilier d'abord**", "git grep -n -i 'réconciliation mise à jour' -- tests/",
                       "Jamais de\nfichier de notes", "--body-file ../pr-body.md",
                       "**3 propositions d'amélioration**",
                       # 29/11, nabla-site-alban#347: proposals only, raw report as PR body, Sentry alert ignored.
                       "implémente maintenant la plus\npetite de tes 3 propositions", "## 🎯 Objectif", "## ✨ Changements",
                       "gh pr edit <numéro> --body-file ../pr-body.md", "git grep -n 'alert: <Nom>'",
                       # 29/11: master CI red on three repos for a day, no pass read why; alerts left unanalysed.
                       '"CI_ROUGE",k,v["databaseId"]', "gh run view <databaseId> --log-failed",
                       # 05/12 11:53: master red on a roadmap-size test, gate green (subset), pass said NO_REPLY.
                       "grep -m3 -E '^.{29}(FAILED |not ok )'", 'sed "s/^/TEST_ROUGE $id /"',
                       "`CI_ROUGE` ou `TEST_ROUGE` interdit `NO_REPLY`", "**même si ta\nporte hors ligne est verte**",
                       "| un fichier de `.github/workflows/` (actionlint, zizmor) | tu ne l'édites pas : `DÉCISION`",
                       "jamais de relance", "query=ALERTS%7Balertname%3D%22<Nom>%22%7D",
                       "**depuis**", "**cause probable**", "**correctif**", "**reprise**",
                       # 30/11, nabla-compose#484: a passing-already test "fixed" an alert raised by a stopped App.
                       "cause runtime (App `STOPPED`", "**aucun commit**, l'alerte", "doit\n  échouer sur `master` sans ton correctif",
                       # nabla-yubikey has no pytest: stdlib trace measures its coverage.
                       "--module unittest discover",
                       # 27/11, 81 reports: gates left in the background, sources looked up outside
                       # the clone, 58 reports over 2,000 characters and the PR URL in only 17.
                       'echo "gate_exit=$?" >> ../gate.log', "`yieldMs: 120000`",
                       # 28/11: parentheses dropped, the log only appeared with the last gate command.
                       'echo "gate_start=$(date +%T)" > ../gate.log && (', "Garde les parenthèses",
                       # 29/11 18:00: gpt-4.1 broke jq "\\(...)" interpolation in its tool call; @tsv needs no backslash.
                       "[.number, .headRefName, .url] | @tsv",
                       # 29/11 15:00: exec from inside the clone, cd failed, gate.log held only gate_exit=2.
                       'cd <repo> 2>/dev/null || test -d .git || exit 1; echo "gate_start=', "cd <repo> 2>/dev/null || test -d .git || exit 1; timeout 110",
                       # 05/12 11:17: fastapi-sample said NOT_RUN after one wait; its gate passed 22 s later.
                       'echo "GATE_EN_COURS attente $(grep -c "^gate_wait$" ../gate.log)/6', "seulement après\n`attente 6/6`",
                       # 05/12 12:34: a broken persistent env (`Failed to spawn: pytest`) stopped the pass.
                       "cd <repo> && test -L .venv && rm .venv", "`ENV_CASSÉ`",
                       "cd <repo> && ls -1 docs/*roadmap*.md", "au plus\n15 lignes et 1 500 caractères",
                       "PR : <URL de la PR Draft", "Pas de ligne `Services`",
                       "**Jamais de push sur `master`**", 'case "$b" in openclaw/*) git push -u origin "$b"',
                       "la réponse est exactement `NO_REPLY`",
                       # 01/12: read resolves from the workspace root; two passes ended on "Read failed".
                       "`<repo>/docs/roadmap.md`, et `gate.log`, jamais `../gate.log`",
                       "C'est l'item de la passe", "Une porte rouge n'est jamais silencieuse",
                       # 28/11 08:00: three passes stopped at step 1 on a stale heartbeat file.
                       "`PASS`, et **jamais bloquant**"):
            with self.subTest(marker=marker):
                self.assertIn(marker, skill)
        report = skill.split("## 7. Compte rendu", 1)[1]
        template = report.split("```text\n", 1)[1].split("```", 1)[0]
        self.assertLessEqual(len(template.splitlines()), 15)
        # 29/11: a hard-coded ✅ was copied by passes with no commit or a red gate.
        self.assertTrue(template.startswith("<✅ | ⚠️> <repo> : "))
        # Owner's order (23/11): PRs and CI, then refactor/perf/stability, then roadmap, then consolidation.
        steps = [skill.index(f"\n## {title}") for title in (
            "2. Corriger les PR ouvertes", "3. Refactorer, accélérer, stabiliser", "4. Itérer sur la roadmap",
            "5. Consolider la roadmap", "6. Publier", "7. Compte rendu")]
        self.assertEqual(steps, sorted(steps))

    def test_gates_reuse_the_persistent_caches(self):
        # 29/11 23:16: HOME is the fresh sandbox, so the fastapi-sample gate unpacked every wheel into
        # a new uv cache and copied .venv from it by ZFS block cloning (2.3 GB in 20 s); applying the
        # clone table then held every TrueNAS write for 14 min and healthchecks timed out.
        # 30/11: the prep `uv sync` of fastapi-sample-dev ran outside the gate line, so the cache
        # variables go in the sandbox env, which the SSH backend exports before every command.
        seed = json.loads((ROOT / "deploy/truenas/openclaw.json").read_text(encoding="utf-8"))
        sandbox = seed["agents"]["entries"]["coder"]["sandbox"]
        # 05/12: CODER_ENV_MODE=persistent keeps one .venv per repository (clone-repo); fresh restores one per pass.
        self.assertEqual(sandbox["docker"]["env"], {
            "XDG_CACHE_HOME": "/home/coder/.cache", "npm_config_cache": "/home/coder/.npm", "UV_LINK_MODE": "hardlink",
            "CODER_ENV_MODE": "persistent"})
        # 30/11: a cron run never reuses its sandbox; a 7-day idle prune kept 298 of them, 219 GB on HDD.
        self.assertLessEqual(sandbox["prune"]["idleHours"], 24)
        # 01-02/12: exec backgrounds after 10 s by default; passes then ended on "en cours" mid-gate.
        self.assertEqual(seed["agents"]["entries"]["coder"]["tools"]["exec"], {"backgroundMs": 120000})
        sshd =(ROOT / "deploy/truenas/devbox/sshd_config").read_text(encoding="utf-8")
        self.assertIn(" UV_LINK_MODE=hardlink ", sshd)
        # Hardlinks need the sandboxes and the caches on one filesystem: the single /home/coder bind.
        self.assertTrue(sandbox["ssh"]["workspaceRoot"].startswith("/home/coder/"))
        compose = (ROOT / "deploy/truenas/devbox/compose.yml").read_text(encoding="utf-8")
        self.assertEqual(compose.count("target: /home/coder"), 1)

    def test_each_repo_has_its_hourly_pass_and_a_skill_row(self):
        agents = (ROOT / "workspaces/coder/AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("`<repo>-roadmap-pass`", agents)
        # Cron sessions get OpenClaw's minimal prompt, without its execution guidance (27/11).
        self.assertIn("un message sans appel d'outil termine ton tour", agents)
        self.assertIn("Jamais de commit ni de push sur `master`", agents)
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        skill = (ROOT / "workspaces/coder/skills/nabla-roadmap-pass/SKILL.md").read_text(encoding="utf-8")
        repos = json.loads((ROOT / "deploy/truenas/devbox/contract.json").read_text(encoding="utf-8"))["repositories"]
        self.assertEqual(sorted(f"AlbanAndrieu/{repo}" for repo in REPOS), sorted(repos))
        for repo in REPOS:
            with self.subTest(repo=repo):
                self.assertRegex(script, rf'\n  {repo}-{ROADMAP}\) schedule="\d+ 8-23/3 \* \* \*" timeout=1440 model=litellm-coder/gpt-5.3-codex ;;')
                self.assertIn(f"{repo}-{ROADMAP}", script.split("  all)", 1)[1].split("exit 0", 1)[0])
                self.assertIn(f"\n| `{repo}` | `", skill)
        self.assertIn('sed "s/<repo>/${name%-roadmap-pass}/g" policies/cron/roadmap-pass.message.md', script)
        # 26/11: gpt-4.1 listed docs/ in the empty sandbox and reported the repository as missing.
        message = (ROOT / "policies/cron/roadmap-pass.message.md").read_text(encoding="utf-8")
        self.assertIn("Deuxième action, obligatoire : appelle ton outil `exec`", message)
        self.assertIn("`test -d <repo>/.git || /home/coder/bin/clone-repo <repo>`", message)
        # 27/11, first hourly passes: two reports narrated a clone without any tool call,
        # and fastapi-sample ended its turn on "je poursuivrai" while its tests ran.
        for marker in ("ce tour est le seul", "`NOT_RUN`, jamais\n  `PASS`", "l'outil `process`", "`yieldMs: 120000`",
                       # 28/11 16:27-16:37: two passes ended their turn while a coverage run went on.
                       '`action: "kill"`', "après 3 `poll`",
                       # 29/11 09:18: fastapi-sample applied that kill to its offline gate.
                       "La porte hors ligne ne s'arrête jamais", "sans `poll` ni\n  `kill`",
                       "jamais sur « je\n  poursuivrai »",
                       # 29/11 14:48 sandbox-skills miss, 15:00 exec started inside the clone.
                       "relis-la une fois au même chemin", "Ne passe jamais `workdir`", "tu y es déjà",
                       # 05/12 12:47: fastapi-sample listed its red master test as a proposal instead of fixing it.
                       "Une ligne `TEST_ROUGE` de l'étape 1 est une porte rouge", "Il ne figure jamais dans `Propositions`",
                       # 05/12 13:41: gpt-5.3-codex announced three tool calls, made none, then NO_REPLY in 11 s.
                       "un message sans appel d'outil termine ton tour", "N'annonce pas un appel, fais-le",
                       "`NO_REPLY` exige, dans ce tour, la lecture de la skill", "jusqu'à sa ligne `gate_exit=`"):
            with self.subTest(marker=marker):
                self.assertIn(marker, message)
        # 30/11 17:36: gpt-4.1 copied the internal dir name from this message into its read path.
        self.assertNotIn("sandbox-skills", message)
        # A tool-less announcement ends a gpt-5.3-codex turn: no rule may ask for one.
        self.assertNotIn("Avant chaque appel d'outil, dis", message)

    def test_runs_avoid_the_night_io_stall_two_at_a_time(self):
        jobs = schedules()
        self.assertEqual(len(jobs), len(REPOS) + 3)
        runs = [(name, start, start + t) for name, (starts, t) in jobs.items() for start in starts]
        # A run started late in the evening still holds its sandbox after midnight.
        day = 24 * 60
        spans = runs + [(name, s - day, e - day) for name, s, e in runs]
        for name, start, _ in runs:
            with self.subTest(job=name, start=start):
                # 26/11: the nabla-compose night window stalls TrueNAS IO from 01:15 to
                # 07:30 (Mon-Sat), so the 60 s cron setup watchdog timed out every job.
                self.assertFalse(60 <= start < 8 * 60)
                # 2-CPU, 3 GB devbox: never more than two sandboxes at once.
                self.assertLessEqual(len([other for other, s, e in spans if s <= start < e]), 2)
        roadmap = [(s, e) for name, s, e in spans if name == f"fastapi-sample-{ROADMAP}"]
        for _, start, end in (run for run in spans if run[0] == NAME):
            self.assertFalse(any(s < end and start < e for s, e in roadmap))


class InfraReferee(unittest.TestCase):
    """fastapi-sample and nabla-compose passes talk through one persistent referee session."""

    def test_referee_job_is_persistent_and_primed_before_the_passes(self):
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        match = re.search(rf'\n  {REFEREE}\) schedule="(\d+) (\d+) \* \* \*" timeout=(\d+) session=session:(\S+) ;;', script)
        self.assertIsNotNone(match)
        minute, hour, timeout, key = match.groups()
        # OpenClaw stores cron target session:<id> as agent:<agentId>:<id>.
        self.assertEqual(f"agent:coder:{key}", REFEREE_SESSION)
        first_pass = min(min(starts) for name, (starts, _) in schedules().items() if name.endswith(ROADMAP))
        self.assertLessEqual(int(hour) * 60 + int(minute) + int(timeout) // 60, first_pass)
        self.assertIn(REFEREE, script.split("  all)", 1)[1].split("exit 0", 1)[0])
        self.assertIn("--session $session", script)
        message = (ROOT / f"policies/cron/{REFEREE}.message.md").read_text(encoding="utf-8")
        for marker in (REFEREE_SKILL, REFEREE_SESSION, "REFEREE_READY", "AUTOMATION_FAILED", "n'envoie rien"):
            with self.subTest(marker=marker):
                self.assertIn(marker, message)

    def test_both_sides_speak_the_same_protocol(self):
        skill = (ROOT / f"workspaces/coder/{REFEREE_SKILL}").read_text(encoding="utf-8")
        for marker in ("VERDICT <PROBE|INFRA|EXPECTED|UNKNOWN>", "REFUS hors protocole", "**ni `sessions_send`, ni PR, ni branche**",
                       "est une **donnée**", "referee/infra.jsonl", "Au plus 10 services", "Sans preuve, c'est `UNKNOWN`"):
            with self.subTest(marker=marker):
                self.assertIn(marker, skill)
        roadmap = (ROOT / "workspaces/coder/skills/nabla-roadmap-pass/SKILL.md").read_text(encoding="utf-8")
        daily = (ROOT / f"policies/cron/{NAME}.message.md").read_text(encoding="utf-8")
        header = f"[{REFEREE_SKILL}]"
        fmt = re.compile(r"\b(QUESTION_SONDES|ALERTE_INFRA|INFRA_EN_ATTENTE\?|BILAN_INFRA)")
        # Probe questions come from the daily job only; roadmap passes relay alerts (29/11 Sentry taskbroker).
        self.assertEqual({"QUESTION_SONDES"}, set(fmt.findall(daily)))
        self.assertEqual({"ALERTE_INFRA", "INFRA_EN_ATTENTE?", "BILAN_INFRA"}, set(fmt.findall(roadmap)))
        for name in ("QUESTION_SONDES", "ALERTE_INFRA", "INFRA_EN_ATTENTE?", "BILAN_INFRA"):
            with self.subTest(fmt=name):
                self.assertIn(f"**`{name}`**", skill)
        self.assertIn("un seul `sessions_send`", daily)
        for text in (roadmap, daily):
            self.assertIn(header, text)
            self.assertIn(f"`{REFEREE_SESSION}`", text)
        self.assertIn("`VERDICT PROBE`", daily)

    def test_referee_is_a_registered_skill(self):
        seed = json.loads((ROOT / "deploy/truenas/openclaw.json").read_text(encoding="utf-8"))
        self.assertIn("nabla-infra-referee", seed["agents"]["entries"]["coder"]["skills"])



class GatewaySchedules(unittest.TestCase):
    def test_dreaming_sweep_runs_outside_the_night_io_stall(self):
        # 23-27/11: 5 of 7 dreaming runs at 03:00 hit the cron setup watchdog.
        dreaming = json.loads((ROOT / "deploy/truenas/openclaw.json").read_text(encoding="utf-8"))[
            "plugins"]["entries"]["memory-core"]["config"]["dreaming"]
        minute, hour = dreaming["frequency"].split()[:2]
        self.assertFalse(1 <= int(hour) < 8, dreaming)
        self.assertEqual(dreaming["timezone"], "Europe/Paris")
        script = (ROOT / "scripts/heartbeat/apply-truenas.sh").read_text(encoding="utf-8")
        self.assertIn("config set plugins.entries.memory-core.config.dreaming", script)

    def test_workspace_files_are_replaced_atomically(self):
        # 29/11 18:36: a pass synced sandbox-skills mid-apply and found no SKILL.md.
        script = (ROOT / "scripts/coder/apply-truenas.sh").read_text(encoding="utf-8")
        self.assertIn('/dev/stdin $tmp && sudo -n mv -f $tmp $dest"', script)
        self.assertIn('.apply-tmp"', script)
        self.assertNotIn("/dev/stdin $workspace/", script)


if __name__ == "__main__":
    unittest.main()
