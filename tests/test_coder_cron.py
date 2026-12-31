"""Offline guardrails of the daily coder jobs: one Draft PR, never master or workflows."""
import json
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
NAME = "fastapi-sample-daily-improvement"
ROADMAP = "roadmap-pass"
REPOS = ("nabla-compose", "fastapi-sample", "nabla-site-alban", "nabla-site-bababou", "nabla-yubikey")
REFEREE = "nabla-compose-infra-referee"
REFEREE_SESSION = "agent:coder:nabla-compose-infra"
REFEREE_SKILL = "skills/nabla-infra-referee/SKILL.md"
SCHEDULE = re.compile(r'\n  ([a-z-]+)\) schedule="(\d+) (\d+(?:,\d+)*|\d+-\d+(?:/\d+)?) \* \* (?:\*|[0-6](?:,[0-6])*)" timeout=(\d+)')
WEEKDAYS = re.compile(r'\n  ([a-z-]+)-roadmap-pass\) schedule="\d+ [\d,]+ \* \* ([0-6](?:,[0-6])*)"')


def hours(field):
    if "," in field:  # liste d'heures (deux passes par jour, 20/12)
        return [int(h) for h in field.split(",")]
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
        # skipped written rules). 07/12: the security audit moves to Claude (on gpt-4.1 its 21:30 run
        # skipped the runner and made up its summary); 15/12: the referee too (9-27 s, 43 output tokens,
        # no cache read: the same REFEREE_READY SHA copied from its session for a week).
        # 05/12 13:43: codex without reasoning stopped after the clone; its jobs run with thinking medium.
        self.assertIn('[[ $model == */gpt-5.3-codex || $model == */gpt-6-astra ]] && thinking=medium', script)
        self.assertIn("${thinking:+--thinking $thinking}", script)
        self.assertEqual(overrides, {NAME: "litellm-coder/gpt-4.1",  # 05/12: no codex credit, weaker-model check
                                     # 20/12: Claude no longer answers on the relay; Astra served these jobs by fallback.
                                     "security-audit-daily": "litellm-coder/gpt-6-astra",
                                     REFEREE: "litellm-coder/gpt-6-astra",
                                     # 22/12 : plus de crédit Codex ; Astra servait déjà ces passes par repli.
                                     **{f"{r}-{ROADMAP}": "litellm-coder/gpt-6-astra" for r in REPOS},
                                     # 20/12 : passe OpenSpec pilote, tâche documentaire vérifiée confiée à gpt-4.1.
                                     "fastapi-sample-openspec-pass": "litellm-coder/gpt-4.1"})
        # 23/12 (propriétaire) : gpt-5.3-codex (clé NABLA_FREE) passe à la route `codex`, hors des passes.
        self.assertNotIn("litellm-coder/gpt-5.3-codex", seed["agents"]["defaults"]["modelPolicy"]["allow"])
        for ref in set(overrides.values()):
            provider, _, model = ref.partition("/")
            self.assertIn(ref, seed["agents"]["defaults"]["modelPolicy"]["allow"])
            self.assertIn(model, [m["id"] for m in seed["models"]["providers"][provider]["models"]])
            # Without `reasoning: true`, OpenClaw sends no reasoning_effort and --thinking does nothing.
            # gpt-4.1 gets no --thinking (only codex and Claude do), so it needs no reasoning flag.
            entry = next(m for m in seed["models"]["providers"][provider]["models"] if m["id"] == model)
            if model in ("gpt-5.3-codex", "gpt-6-astra"):
                self.assertTrue(entry.get("reasoning"), model)
        self.assertIn("${model:+--model $model}", script)

    def test_devbox_never_runs_on_claude(self):
        # Propriétaire, 23/12 : pas de Claude pour la devbox, ni pour pass-gate.sh (OpenHands).
        # Le 19/12, l'audit encore déployé sur claude-sonnet-5-5 n'a produit aucune dépense ni réponse.
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        seed = json.loads((ROOT / "deploy/truenas/openclaw.json").read_text(encoding="utf-8"))
        code = "\n".join(l.split("#", 1)[0] for l in script.splitlines())
        self.assertNotIn("claude", code.lower())
        coder = [m["id"] for m in seed["models"]["providers"]["litellm-coder"]["models"]]
        allow = seed["agents"]["defaults"]["modelPolicy"]["allow"]
        self.assertFalse([m for m in coder + allow if "claude" in m.lower()])

    def test_message_keeps_the_guardrails(self):
        message = (ROOT / f"policies/cron/{NAME}.message.md").read_text(encoding="utf-8")
        # Daily job = accuracy of fastapi-sample probes against the real TrueNAS state.
        for marker in ("openclaw/daily-", "proposition en attente de ta revue", "PR Draft", ".github/workflows/",
                       "uv sync --frozen", "Jamais de merge", "dernière ligne de sa sortie",
                       "`FAUSSE_ALERTE`", "`PANNE_RATÉE`", "Justesse =", "`fastapi-sample-roadmap-pass`",
                       "« rien à corriger » n'est permis qu'avec une justesse de 100 %",
                       # 28/11 00:45: four AUTOMATION_FAILED and raw tar output in one report.
                       "8 lignes au plus", "ni sortie brute", "Aucun SHA, code d'état",
                       "http://172.17.0.24:9090/api/v1/query?query=up",
                       # 04/12: one read during a redeploy returned an empty board (221 unknown).
                       "grep -qE '^(pending|stale) ' || break; sleep 20", "`NOT_RUN (tableau pending)`",
                       # 05/12 00:45: gpt-5.3-codex looked for a missing `skills_read` tool and stopped.
                       "`skills/fastapi-sample-dev/SKILL.md` avec ton outil `read`",
                       # gpt-4.1 is the only model: the prompt forces a tool call (23/11 invented PASS).
                       "Première action, obligatoire : lis", "Deuxième action : appelle ton outil `exec`"):
            with self.subTest(marker=marker):
                self.assertIn(" ".join(marker.split()), " ".join(message.split()))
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
        flat = " ".join(message.split())
        for marker in ("skills/nabla-roadmap-pass/SKILL.md", "Deuxième action, obligatoire",
                       "/home/coder/bin/pass-triage start <repo>", "yieldMs: 120000",
                       "un message sans appel d'outil termine ton tour", "N'annonce pas un appel, fais-le",
                       "racine de l'espace de travail", "PR Draft", "Jamais de push sur `master`",
                       "Recopie les faits et la sortie finale du script de ce tour"):
            self.assertIn(" ".join(marker.split()), flat)
        self.assertNotIn("NO_REPLY", message)
        self.assertNotRegex(message, r"(?i)(?:ghp_|github_pat_|sk-[a-z0-9]{12,}|token\s*=)")

    def test_telegram_report_relays_the_engine_title_without_code_blocks(self):
        # 20/12 : titres sans dépôt, SHA de 40 caractères, étiquette « Plain text », blocages republiés.
        for name in ("roadmap-pass", "openspec-pass"):
            flat = " ".join((ROOT / f"policies/cron/{name}.message.md").read_text(encoding="utf-8").split())
            for marker in ("la ligne `Titre Telegram :` du script", "`RÉPÉTITION :`", "bloc de code (```)"):
                self.assertIn(marker, flat, name)

    def test_each_repository_can_have_its_own_telegram_topic(self):
        # 20/12 : toutes les passes arrivaient dans le sujet « General » du groupe.
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        block = script[script.index("thread_id=${CODER_TELEGRAM_THREAD_ID:-}"):script.index('thread=""')]
        env = {"PATH": "/usr/bin:/bin", "CODER_TELEGRAM_THREAD_ID": "1",
               "CODER_TELEGRAM_THREADS": "nabla-site-alban=7 fastapi-sample=9"}
        for name, want in (("nabla-site-alban-roadmap-pass", "7"), ("fastapi-sample-openspec-pass", "9"),
                           ("fastapi-sample-daily-improvement", "9"), ("security-audit-daily", "1")):
            out = subprocess.run(["bash", "-euo", "pipefail", "-c", f"name={name}\n{block}echo $thread_id"],
                                 env=env, capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(out, want, name)
        self.assertIn('[[ "$thread_id" =~ ^[0-9]+$ ]]', script)

    def test_skill_keeps_the_owner_directive_and_offline_limits(self):
        skill = (ROOT / "workspaces/coder/skills/nabla-roadmap-pass/SKILL.md").read_text(encoding="utf-8")
        flat = " ".join(skill.split())
        for marker in ("chaque message appelle un outil", "relance exactement la même commande",
                       "/home/coder/bin/pass-triage start <repo>", "/home/coder/bin/pass-triage check <repo>",
                       "/home/coder/bin/pass-triage report <repo>", "consolide en trois boucles",
                       "commande de réception Workstation", "PR Draft existante d'abord",
                       "CODED", "TESTED", "DEPLOYED", "ACCEPTED", "NOT_RUN",
                       "Ne modifie pas les protections", "sans recalculer l'icône"):
            self.assertIn(" ".join(marker.split()), flat)
        self.assertLess(len(skill.encode()), 20000)
        self.assertNotRegex(skill, r"\b(?:poll|kill|NO_REPLY)\b")
        self.assertNotIn("npm ci", skill)
        self.assertNotIn("git push", skill)
        steps = [skill.index(f"\n## {i}.") for i in range(1, 8)]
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
        # 21/12 (propriétaire) : 3 jours, pour reprendre le travail d'une passe en échec ; jamais plus.
        self.assertLessEqual(sandbox["prune"]["idleHours"], 72)
        self.assertLessEqual(sandbox["prune"]["maxAgeDays"], 3)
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
                # 21/12 : deux passes (10 h, 15 h) les jours attribués au dépôt.
                self.assertRegex(script, rf'\n  {repo}-{ROADMAP}\) schedule="\d+ 10,15 \* \* [0-6,]+" timeout=2400 model=litellm-coder/gpt-6-astra ;;')
                self.assertIn(f"{repo}-{ROADMAP}", script.split("  all)", 1)[1].split("exit 0", 1)[0])
                self.assertNotIn(f"\n| `{repo}` | `", skill)
        self.assertIn('sed "s/<repo>/${name%-roadmap-pass}/g" policies/cron/roadmap-pass.message.md', script)
        # Pré-triage sans modèle (20/12) : chaque passe roadmap porte son script de condition.
        self.assertIn('sed "s/<repo>/${name%-roadmap-pass}/g" policies/cron/roadmap-pass.trigger.js', script)
        self.assertIn('trigger="--trigger-script $trigger_path"', script)
        self.assertIn("${thinking:+--thinking $thinking} $trigger", script)
        trigger = (ROOT / "policies/cron/roadmap-pass.trigger.js").read_text(encoding="utf-8")
        self.assertIn('"/home/coder/bin/pass-triage precheck <repo>"', trigger)
        message = (ROOT / "policies/cron/roadmap-pass.message.md").read_text(encoding="utf-8")
        flat = " ".join(message.split())
        self.assertLess(flat.index("Première action"), flat.index("Deuxième action"))
        self.assertIn("`/home/coder/bin/pass-triage start <repo>`", flat)
        self.assertIn("relance exactement la même commande", flat)
        self.assertNotIn("sandbox-skills", message)
        self.assertNotIn("Avant chaque appel d'outil, dis", message)
        self.assertNotRegex(message, r"\b(?:poll|kill|NO_REPLY)\b")

    def test_runs_avoid_the_night_io_stall_two_at_a_time(self):
        jobs = schedules()
        self.assertEqual(len(jobs), len(REPOS) + 4)  # + audit, arbitre, amélioration quotidienne, OpenSpec
        runs = [(name, start, start + t) for name, (starts, t) in jobs.items() for start in starts]
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        week = {f"{repo}-{ROADMAP}": {int(d) for d in field.split(",")} for repo, field in WEEKDAYS.findall(script)}
        # A run started late in the evening still holds its sandbox after midnight.
        day = 24 * 60
        spans = runs + [(name, s - day, e - day) for name, s, e in runs]
        for name, start, _ in runs:
            with self.subTest(job=name, start=start):
                # 26/11: the nabla-compose night window stalls TrueNAS IO from 01:15 to
                # 07:30 (Mon-Sat), so the 60 s cron setup watchdog timed out every job.
                self.assertFalse(60 <= start < 8 * 60)
                # 2-CPU, 3 GB devbox: never more than two sandboxes at once.
                # Jour par jour : seuls les dépôts attribués au même jour peuvent se chevaucher.
                for weekday in range(7):
                    if weekday in week.get(name, range(7)):
                        self.assertLessEqual(len([other for other, s, e in spans if s <= start < e
                                                  and weekday in week.get(other, range(7))]), 2)
        roadmap = [(s, e) for name, s, e in spans if name == f"fastapi-sample-{ROADMAP}"]
        for _, start, end in (run for run in spans if run[0] == NAME):
            self.assertFalse(any(s < end and start < e for s, e in roadmap))


    def test_roadmap_passes_are_spread_over_the_week(self):
        # 21/12 : 112 passes par semaine (50 USD par jour sur Astra) ; deux dépôts par jour au plus.
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        days = {repo: {int(d) for d in field.split(",")} for repo, field in WEEKDAYS.findall(script)}
        self.assertEqual(sorted(days), sorted(REPOS))
        for day in range(7):
            with self.subTest(day=day):
                self.assertEqual(len([r for r, d in days.items() if day in d]), 2)
        for repo, d in days.items():
            with self.subTest(repo=repo):
                self.assertGreaterEqual(len(d), 2)
        self.assertLessEqual(sum(2 * len(d) for d in days.values()), 28)

    def test_night_jobs_run_one_after_the_other_after_the_passes(self):
        # 20/12 : passes de jour et jobs de nuit se chevauchaient et ont épuisé la clé ensemble.
        jobs = schedules()
        night = sorted((starts[0], starts[0] + t, name) for name, (starts, t) in jobs.items()
                       if name in ("security-audit-daily", "fastapi-sample-openspec-pass", REFEREE, NAME))
        self.assertEqual(len(night), 4)
        for (_, end, a), (start, _, b) in zip(night, night[1:]):
            with self.subTest(before=a, after=b):
                self.assertLessEqual(end, start)
        last_pass = max(s + t for name, (starts, t) in jobs.items() if name.endswith(ROADMAP) for s in starts)
        self.assertLessEqual(last_pass, night[0][0])
        self.assertLessEqual(night[-1][1], 24 * 60)


class InfraReferee(unittest.TestCase):
    """fastapi-sample and nabla-compose passes talk through one persistent referee session."""

    def test_referee_job_is_persistent_and_primed_before_the_passes(self):
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        match = re.search(rf'\n  {REFEREE}\) schedule="(\d+) (\d+) \* \* \*" timeout=(\d+) model=\S+ session=session:(\S+) ;;', script)
        self.assertIsNotNone(match)
        minute, hour, timeout, key = match.groups()
        # OpenClaw stores cron target session:<id> as agent:<agentId>:<id>.
        self.assertEqual(f"agent:coder:{key}", REFEREE_SESSION)
        passes = [(s, s + t) for name, (starts, t) in schedules().items() if name.endswith(ROADMAP) for s in starts]
        start = int(hour) * 60 + int(minute)
        # Avant la première passe du jour, ou le soir après la dernière (chaîne de nuit, 21/12).
        self.assertTrue(start + int(timeout) // 60 <= min(s for s, _ in passes) or start >= max(e for _, e in passes))
        self.assertIn(REFEREE, script.split("  all)", 1)[1].split("exit 0", 1)[0])
        self.assertIn("--session $session", script)
        message = (ROOT / f"policies/cron/{REFEREE}.message.md").read_text(encoding="utf-8")
        for marker in (REFEREE_SKILL, REFEREE_SESSION, "Infra du homelab", "contrôle non fait", "n'envoie rien"):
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


class OpenSpecPass(unittest.TestCase):
    """20/12 : passe OpenSpec pilote, qui tire des specs vérifiables des tests existants."""

    def test_message_uses_the_engine_and_keeps_the_guardrails(self):
        script = (ROOT / "scripts/coder/apply-cron-truenas.sh").read_text(encoding="utf-8")
        self.assertIn('sed "s/<repo>/${name%-openspec-pass}/g" policies/cron/openspec-pass.message.md', script)
        message = " ".join((ROOT / "policies/cron/openspec-pass.message.md").read_text(encoding="utf-8").split())
        self.assertIn("`/home/coder/bin/pass-triage spec-start <repo>`", message)
        self.assertIn("fichier hors `openspec/`", message)
        self.assertIn("Jamais de push sur `master`, de force, de merge de PR", message)
