import assert from "node:assert/strict";
import { test } from "node:test";
import { readdirSync } from "node:fs";
import { CRON_MESSAGES, LITELLM_UI, checks, coderBudgetFrom, coderBudgetLine, coderStatus, collect, devboxBudgetArgs, diff, dropDuplicates, dockerAnomalies, failingCoderJobs, timeoutDiag, hollowCoderRuns, jobRef, linksLine, listLines, masterPushRuns, passRouteFrom, render, sandboxSyncRuns, unreachableReason } from "./homelab-health.mjs";

const NOON = Date.parse("2026-11-04T11:00:00Z");

test("only changes are reported, then silence", () => {
  const first = diff({}, [["gatus:a", "warn", "Sonde a en échec"]], NOON);
  assert.equal(render(first, NOON), "🟠 **Homelab : 1 nouvelle anomalie** · 04/11 12:00\n\n**Nouveau**\n🟠 Sonde a en échec\n\n🔗 [Gatus](https://gatus.albandrieu.com)");
  const second = diff({ seen: first.seen }, [["gatus:a", "warn", "Sonde a en échec"]], NOON + 1);
  assert.equal(render(second, NOON + 1), "NO_REPLY");
  assert.equal(second.seen["gatus:a"].since, NOON);
  const absent = diff({ seen: second.seen }, [], NOON + 2);
  assert.equal(render(absent, NOON + 2), "NO_REPLY"); // première absence : peut-être un clignotement
  assert.deepEqual(coderStatus(absent.seen, NOON).anomalies, []);
  const back = diff({ seen: absent.seen }, [["gatus:a", "warn", "Sonde a en échec"]], NOON + 3);
  assert.equal(render(back, NOON + 3), "NO_REPLY");
  assert.equal(back.seen["gatus:a"].since, NOON);
  const third = diff({ seen: absent.seen }, [], NOON + 3);
  assert.equal(render(third, NOON + 3), "NO_REPLY"); // avertissement seul : pas de message
  third.gone[0].sev = "crit";
  assert.equal(render(third, NOON + 3), "✅ **Homelab : 1 anomalie résolue** · 04/11 12:00\n\n**Résolu**\n✅ Sonde a en échec");
});

test("an unreachable source keeps its anomalies instead of resolving them", async (t) => {
  const prev = { seen: { "gatus:a": { sev: "warn", text: "Sonde a", since: 1 } } };
  for (const name of Object.keys(checks)) {
    t.mock.method(checks, name, async () => (name === "gatus" ? Promise.reject(new Error("timeout")) : []));
  }
  const current = await collect(prev);
  assert.deepEqual(current, [["gatus:unreachable", "unknown", "Source gatus injoignable (délai dépassé)"], ["gatus:a", "warn", "Sonde a"]]);
  assert.equal(diff(prev, current, NOON).gone.length, 0);
});

test("un même budget ne donne qu'une ligne, qui nomme la clé ou le modèle", async (t) => {
  const alert = (alertname, label) => ({ state: "firing", labels: { alertname, ...label, owner: "nabla-platform", severity: "warning" } });
  const all = [alert("LiteLLMKeyBudgetLow", { api_key_alias: "openhands" }),
    alert("LiteLLMKeyBudgetLow", { api_key_alias: "openhands-pass" }), alert("LiteLLMKeyBudgetExhausted", { api_key_alias: "openhands-pass" }),
    alert("LiteLLMKeyBudgetLow", { api_key_alias: "openclaw-pass" }),
    alert("LiteLLMRouteBudgetLow", { requested_model: "gpt-6-astra" }), alert("LiteLLMRouteBudgetExhausted", { requested_model: "gpt-6-astra" })];
  const alerts = await checks.alerts(async () => ({ data: { alerts: all } }));
  const texts = (current) => dropDuplicates(current).map(([, , text]) => text);
  assert.deepEqual(texts(alerts), ["Budget presque épuisé : clé openhands, moins de 20 % restant",
    "Budget épuisé : clé openhands-pass, ses requêtes sont refusées",
    "Budget presque épuisé : clé openclaw-pass, moins de 20 % restant",
    "Budget dépassé : modèle gpt-6-astra, sur 7 jours glissants"]);
  const coder = [["coderbudget:high", "warn", "clé"], ["coderroute:gpt-6-astra", "warn", "route"]];
  assert.deepEqual(texts([...alerts, ...coder]).slice(2), ["clé", "route"]);
  // Passer de « presque épuisé » à « épuisé » n'annonce pas une résolution.
  const high = diff({}, [["coderbudget:high", "warn", "80 %"]], NOON);
  const over = [["coderbudget:exhausted", "crit", "100 %"]];
  const next = diff({ seen: high.seen }, over, NOON + 1);
  assert.equal(diff({ seen: next.seen }, over, NOON + 2).gone.length, 0);
  // collect applique la règle.
  for (const name of Object.keys(checks)) t.mock.method(checks, name, async () => (name === "alerts" ? alerts : name === "coderbudget" ? coder : []));
  assert.equal((await collect({})).length, 4);
});

test("alerts name the exporter by its job, not its IP:port", async () => {
  const labels = { alertname: "NablaExporterTargetDown", instance: "172.17.0.24:9114", job: "opensearch", severity: "warning" };
  const get = async () => ({ data: { alerts: [{ state: "firing", labels }] } });
  assert.deepEqual(await checks.alerts(get), [["alerts:alertname=NablaExporterTargetDown,instance=172.17.0.24:9114,job=opensearch",
    "warn", "Mesures de opensearch absentes : leur collecteur ne répond plus"]]);
});

test("alerts: a sentence for a human, once per fact", async () => {
  const alert = (alertname, extra, summary) => ({ state: "firing", labels: { alertname, severity: "warning", ...extra }, annotations: { summary } });
  const alerts = await checks.alerts(async () => ({ data: { alerts: [
    alert("RedisDown", { job: "redis" }, "Redis down"), alert("NablaServiceProbeFailing", { job: "gatus" }), alert("ResticBackupStale", {})] } }));
  assert.deepEqual(alerts.map(([, , text]) => text), ["Alerte Redis down (redis)", "Un service surveillé ne répond plus",
    "Sauvegarde de la Workstation : aucune réussite depuis plus de 26 h"]);
  assert.equal(dropDuplicates(alerts).length, 3); // sans ligne plus précise, l'alerte reste
  const precise = [["gatus:web_a", "warn", "a ne répond plus"], ["backup:Workstation:stale", "warn", "il y a 44 h"]];
  assert.deepEqual(dropDuplicates([...alerts, ...precise]).map(([, , text]) => text), ["Alerte Redis down (redis)", "a ne répond plus", "il y a 44 h"]);
});

test("targets: planned exporters and alerted instances are not reported", async () => {
  const target = (job, extra = {}) => ({ health: "down", labels: { job, instance: `172.17.0.24:${job.length}`, ...extra } });
  const get = async (url) => (url.includes("/targets") ? { data: { activeTargets: [
    target("jellyfin", { operational_state: "planned" }), target("haproxy"), target("opensearch"),
    { health: "up", labels: { job: "node", instance: "x" } }] } }
    : { data: { alerts: [{ labels: { instance: "172.17.0.24:10" } }] } });
  assert.deepEqual(await checks.targets(get), [["targets:haproxy", "warn", "Mesures de haproxy absentes : Prometheus ne peut pas les lire"]]);
});

test("list lines: the last single item replaces its overflow line", () => {
  const items = (n) => Array.from({ length: n }, (_, i) => ({ sev: "warn", text: `a${i}` }));
  assert.deepEqual(listLines(items(3), undefined, 2), ["🟠 a0", "🟠 a1", "🟠 a2"]);
  assert.deepEqual(listLines(items(4), undefined, 2), ["🟠 a0", "🟠 a1", "… et 2 autres"]);
});

test("hosts: a device mounted twice is reported once, at its shortest mountpoint", async () => {
  const sample = (metric, v) => ({ metric, value: [0, String(v)] });
  const get = async (url) => {
    const q = decodeURIComponent(url.split("query=")[1]);
    const result = q.startsWith("node_memory_MemTotal_bytes") ? [sample({}, 1)]
      : q.includes(">= 85") ? [sample({ device: "/dev/vg/docker", mountpoint: "/var/lib/containerd" }, 90),
        sample({ device: "/dev/vg/docker", mountpoint: "/docker" }, 90)]
      : [];
    return { data: { result } };
  };
  assert.deepEqual((await checks.hosts(get)).map(([, , text]) => text),
    ["TrueNAS : disque /docker plein à 90 %", "Workstation : disque /docker plein à 90 %"]);
});

test("hosts: RAM counts the reclaimable ZFS ARC as available, with a MemAvailable fallback", async () => {
  const queries = [];
  const get = async (url) => {
    const q = decodeURIComponent(url.split("query=")[1]);
    queries.push(q);
    return { data: { result: q.startsWith("node_memory_MemTotal_bytes") ? [{ metric: {}, value: [0, "1"] }] : [] } };
  };
  await checks.hosts(get);
  const mem = queries.find((q) => q.includes("MemAvailable") && q.startsWith("100 *"));
  assert.match(mem, /clamp_min\(node_zfs_arc_size\{job="truenas_node"\} - node_zfs_arc_c_min\{job="truenas_node"\}, 0\)/);
  assert.match(mem, / or node_memory_MemAvailable_bytes\{job="truenas_node"\} \* 0\)/);
});

test("services: Workstation postgres and redis health, stale or missing file", async () => {
  const sample = (metric, v) => ({ metric, value: [0, String(v)] });
  const fake = ({ health, age = 30, up = 1 }) => async (url) => {
    const q = decodeURIComponent(url.split("query=")[1]);
    const result = q.startsWith("workstation_container_healthy") ? health
      : q.startsWith("time()") ? [sample({}, age)] : [sample({}, up)];
    return { data: { result } };
  };
  const texts = async (opts) => (await checks.services(fake(opts))).map(([, , text]) => text);
  const both = [sample({ container: "postgres" }, 1), sample({ container: "redis" }, 0)];
  assert.deepEqual(await texts({ health: both }), ["Workstation : conteneur redis arrêté ou non sain"]);
  assert.deepEqual(await texts({ health: both, age: 900 }), ["Workstation : santé de postgres et redis figée depuis 15 min"]);
  assert.deepEqual(await texts({ health: [] }), ["Workstation : santé de postgres et redis non collectée"]);
  assert.deepEqual(await texts({ health: [], up: 0 }), []);
});

test("backup: Workstation Restic freshness from the textfile mtime", async () => {
  const sample = (v) => ({ metric: {}, value: [0, String(v)] });
  const fake = ({ age, up = 1 }) => async (url) => {
    const q = decodeURIComponent(url.split("query=")[1]);
    const result = q.startsWith("time()") ? (age === undefined ? [] : [sample(age)]) : [sample(up)];
    return { data: { result } };
  };
  const found = async (opts) => (await checks.backup(fake(opts))).map(([, sev, text]) => [sev, text]);
  assert.deepEqual(await found({ age: 3 * 3600 }), []);
  assert.deepEqual(await found({ age: 30 * 3600 }), [["warn", "Workstation : dernière sauvegarde Restic réussie il y a 30 h"]]);
  assert.deepEqual(await found({ age: 80 * 3600 }), [["crit", "Workstation : dernière sauvegarde Restic réussie il y a 80 h"]]);
  assert.deepEqual(await found({}), [["unknown", "Workstation : aucune sauvegarde Restic réussie connue"]]);
  assert.deepEqual(await found({ up: 0 }), []);
});

test("docker: crashed, unhealthy and restarting containers only", () => {
  const found = dockerAnomalies([
    { Names: ["/ok"], State: "running", Status: "Up 2 hours (healthy)", Health: { Status: "healthy" } },
    { Names: ["/init"], State: "exited", Status: "Exited (0) 3 hours ago" },
    { Names: ["/sync"], State: "exited", Status: "Exited (2) 3 hours ago" },
    { Names: ["/web"], State: "running", Status: "Up 1 hour (unhealthy)", Health: { Status: "unhealthy" } },
    { Names: ["/loop"], State: "restarting", Status: "Restarting (1) 5 seconds ago" },
  ]);
  assert.deepEqual(found.map(([, , text]) => text), [
    "Application TrueNAS sync : arrêté (code 2)",
    "Application TrueNAS web : contrôle de santé en échec",
    "Application TrueNAS loop : redémarre en boucle",
  ]);
});

test("heartbeat passes previous state to the Vercel snapshot check without network", async (t) => {
  const previous = { seen: { "vercel:cpu:WATCH": { sev: "warn", text: "previous", since: 1 } } };
  let visited = false;
  for (const name of Object.keys(checks)) {
    t.mock.method(checks, name, async (_get, prev) => {
      if (name === "vercel") {
        visited = true;
        assert.equal(prev, previous);
      }
      return [];
    });
  }
  assert.deepEqual(await collect(previous, () => { throw Error("HTTP must not run"); }), []);
  assert.equal(visited, true);
});

test("coder status: anomalies ranked by severity, counted, dated, nothing else", () => {
  const seen = {
    "gatus:a": { sev: "warn", text: "Sonde Gatus web/a en échec", since: 1_000 },
    "litellm:TrueNAS": { sev: "crit", text: "LiteLLM TrueNAS : down, base ?", since: 2_000 },
  };
  const status = coderStatus(seen, 3_000);
  assert.equal(status.generated_at, new Date(3_000).toISOString());
  assert.deepEqual(status.counts, { crit: 1, warn: 1, unknown: 0 });
  assert.deepEqual(status.anomalies.map((a) => a.sev), ["crit", "warn"]);
  assert.deepEqual(Object.keys(status.anomalies[0]), ["sev", "text", "since"]);
  assert.ok(status.sources.includes("gatus") && status.sources.includes("alerts"));
});

test("coder runs: the latest ok run of a coder job that ran no tool is flagged", async () => {
  const run = (jobId, ts, durationMs, output_tokens, extra) => ({ jobId, jobName: jobId, ts, status: "ok", durationMs,
    usage: { output_tokens }, sessionKey: `agent:coder:cron:${jobId}:run:s${ts}`, ...extra });
  const entries = [
    run("daily", 1, 600_000, 5_000), // an older real run does not hide the latest one
    run("daily", 2, 23_000, 180), // 23/11: PASS in 23 s, report only
    run("daily", 3, 70_000, 900, { status: "error" }),
    run("pass", 3, 548_000, 6_000), // nabla-compose pass with real tool calls
    run("terse", 3, 90_000, 150), // long enough, but no tool call could fit in 150 tokens
    run("nousage", 3, 120_000, undefined),
    // 24/11: one model call, invented SHA and PR; a real pass reads its prompt back from cache.
    run("onecall", 3, 65_000, 795, { usage: { input_tokens: 8_760, output_tokens: 795 } }),
    run("toolloop", 3, 548_000, 2_152, { usage: { input_tokens: 45_573, output_tokens: 2_152, cache_read_tokens: 588_416 } }),
    run("digest", 3, 5_000, 100, { sessionKey: "agent:main:cron:digest:run:s3" }),
    // 28/11: a pass with nothing new answers NO_REPLY, so a hollow one is silent on Telegram.
    run("silent", 3, 9_000, 120, { summary: "NO_REPLY" }),
    run("quiet", 3, 600_000, 7_000, { summary: "NO_REPLY", usage: { input_tokens: 9_000, output_tokens: 7_000, cache_read_tokens: 400_000 } }),
    // 10/12 08:12 : passe bloquée en 35 s, mais outils exécutés (cache relu) : pas creuse.
    run("blocked", 3, 35_000, 1_443, { usage: { input_tokens: 14, output_tokens: 1_443, cache_read_tokens: 97_904 } }),
    // 22/12 : relais Astra sans lecture de cache, 2 appels d'outils ou plus : pas creuse.
    run("nocache", 3, 223_000, 520, { usage: { input_tokens: 72_870, output_tokens: 520 } }),
  ];
  const flagged = hollowCoderRuns(entries);
  assert.deepEqual(flagged.map(([key, sev]) => [key, sev]),
    [["coderruns:daily", "warn"], ["coderruns:terse", "warn"], ["coderruns:onecall", "warn"], ["coderruns:silent", "warn"]]);
  assert.equal(flagged[0][2], "Job coder daily : compte rendu non fiable, aucun outil exécuté (23 s, 180 tokens)");
  assert.deepEqual(hollowCoderRuns([...entries, run("daily", 4, 300_000, 4_000)]).map(([key]) => key),
    ["coderruns:terse", "coderruns:onecall", "coderruns:silent"]);

  const { mkdtempSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  let args;
  const cli = async (a) => { args = a; return JSON.stringify({ entries }); };
  assert.deepEqual(await checks.coderruns(null, {}, cli, "/nonexistent/workspace-coder"), []);
  assert.equal(args, undefined);
  assert.equal((await checks.coderruns(null, {}, cli, mkdtempSync(`${tmpdir()}/coder-`))).length, 4);
  assert.deepEqual(args.slice(0, 5), ["cron", "runs", "--all", "--limit", "200"]);
});

test("coder runs: a push refused on master in the last 24 h is flagged, whatever the status", () => {
  const now = Date.parse("2026-11-27T23:00:00Z");
  const run = (jobId, hoursAgo, summary, status = "error") => ({ jobId, jobName: jobId, ts: now - hoursAgo * 3600_000, status,
    summary, sessionKey: `agent:coder:cron:${jobId}:run:s1` });
  const flagged = masterPushRuns([
    // 27/11, quoted from the reports.
    run("bababou", 13, "Push refusé sur `master` par les règles du dépôt (`Changes must be made through a pull request`)"),
    run("yubikey", 8, "le push direct est refusé (GH013, repository rule violations)"),
    run("alban", 1, "Aucun commit, aucune PR (BLOQUÉ: push sur master refusé)", "ok"),
    run("old", 30, "GH013"),
    run("clean", 1, "PR : https://github.com/AlbanAndrieu/x/pull/3, jamais de push sur master", "ok"),
    { ...run("main", 1, "GH013"), sessionKey: "agent:main:cron:x" },
  ], now);
  assert.deepEqual(flagged.map(([key]) => key), ["coderruns:push:bababou", "coderruns:push:yubikey", "coderruns:push:alban"]);
  assert.equal(flagged[1][2], "Run coder yubikey du 27/11/2026 16:00 : push refusé sur master, la passe doit pousser sa branche et ouvrir une PR");
});

test("coder runs: a sandbox skills sync race in the last 24 h is flagged", () => {
  const now = Date.parse("2026-11-28T01:00:00Z");
  const run = (jobId, hoursAgo, summary) => ({ jobId, jobName: jobId, ts: now - hoursAgo * 3600_000, status: "ok",
    summary, sessionKey: `agent:coder:cron:${jobId}:run:s1` });
  const flagged = sandboxSyncRuns([
    // 28/11 00:45, quoted from the daily report.
    run("daily", 0.25, "Erreur : rm: cannot remove '/home/coder/sandboxes/openclaw-ssh-workspace-6258/workspace/.openclaw/sandbox-skills/skills': Directory not empty"),
    run("referee", 2, "tar: ./skills/nabla-compose-dev/SKILL.md: Cannot open: File exists"),
    run("old", 30, "tar: ./skills/x/SKILL.md: Cannot open: File exists"),
    run("clean", 1, "Porte : PASS (just test) : 117 passed"),
  ], now);
  assert.deepEqual(flagged.map(([key]) => key), ["coderruns:sandbox:daily", "coderruns:sandbox:referee"]);
  assert.match(flagged[0][2], /^Run coder daily du 28\/11\/2026 01:45 : synchro de la sandbox devbox en échec/);
});

test("coder jobs: an enabled job failing two runs in a row stays open with its cause", async () => {
  const job = (id, consecutiveErrors, extra) => ({ id, name: id, enabled: true,
    state: { consecutiveErrors, lastError: "cron: isolated agent setup timed out before runner start" }, ...extra });
  const jobs = [
    job("compose", 6), // 20-26/11: setup watchdog every night
    job("yubikey", 5, { state: { consecutiveErrors: 5, lastError: `${"x".repeat(200)}\nActions tentées :` } }),
    job("referee", 0),
    job("once", 1), // a single failure is OpenClaw's own alert business
    job("off", 4, { enabled: false }),
  ];
  const flagged = failingCoderJobs(jobs);
  assert.deepEqual(flagged.map(([key, sev]) => [key, sev]), [["coderjobs:compose", "warn"], ["coderjobs:yubikey", "warn"]]);
  assert.equal(flagged[0][2], "Job coder compose en échec 6 fois de suite : cron: isolated agent setup timed out before runner start");
  assert.equal(flagged[1][2], `Job coder yubikey en échec 5 fois de suite : ${"x".repeat(160)}`);
  // Timeout : commande de diagnostic sur la fenêtre du dernier run (heure de Paris, délai du job).
  const audit = job("security-audit-daily", 4, { payload: { timeoutSeconds: 1500 }, state: { consecutiveErrors: 4,
    lastError: "cron: job execution timed out (last phase: model-call-started)", lastRunAtMs: Date.UTC(2026, 11, 22, 20, 30) } });
  assert.match(failingCoderJobs([audit])[0][2], /en échec 4 fois de suite : cron: job execution timed out \(last phase: model-call-started\) · diagnostic : `just coder-timeout-diag "2026-12-22 21:30" 25`$/);
  assert.equal(timeoutDiag({ state: { lastRunAtMs: 0 } }, "budget exceeded"), "");

  const { mkdtempSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  let args;
  const cli = async (a) => { args = a; return JSON.stringify({ jobs, total: jobs.length, hasMore: false }); };
  assert.deepEqual(await checks.coderjobs(null, {}, cli, "/nonexistent/workspace-coder"), []);
  assert.equal(args, undefined);
  assert.equal((await checks.coderjobs(null, {}, cli, mkdtempSync(`${tmpdir()}/coder-`))).length, 2);
  assert.deepEqual(args.slice(0, 4), ["cron", "list", "--agent", "coder"]);
});

test("coder budget: spend and cap from /key/info, nothing else, junk refused", () => {
  const payload = { key: "hashed", info: { key_alias: "openclaw-coder", spend: 3.14159, max_budget: 11,
    budget_duration: "7d", budget_reset_at: "2026-11-25T00:00:00Z", token: "never-copied" } };
  const budget = coderBudgetFrom(payload);
  assert.deepEqual(budget, { spend: 3.14, max_budget: 11, budget_duration: "7d", budget_reset_at: "2026-11-25T00:00:00.000Z" });
  assert.match(coderBudgetLine(budget), /^✅ \[Budget LiteLLM\]\(http:\/\/172\.17\.0\.24:4000\/ui\/api-keys\/\) du coder : 3\.14 \/ 11 USD \(29 %\), remise à zéro le 25\/11\/2026$/);
  assert.match(coderBudgetLine({ ...budget, spend: 9 }), /^🟠 /);
  assert.match(coderBudgetLine({ ...budget, spend: 11 }), /^🔴 /);
  assert.equal(coderBudgetLine(null), "⚪ [Budget LiteLLM](http://172.17.0.24:4000/ui/api-keys/) du coder : non mesuré");
  for (const info of [{}, { spend: -1, max_budget: 11 }, { spend: 1, max_budget: 0 }, { spend: Number.NaN, max_budget: 11 }]) {
    assert.equal(coderBudgetFrom({ info }), null);
  }
});

test("coder budget check: silent without a key file, warns from 80 %", async (t) => {
  assert.deepEqual(await checks.coderbudget(null, {}, "/nonexistent/coder.key"), []);
  const { mkdtempSync, writeFileSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const keyFile = `${mkdtempSync(`${tmpdir()}/coder-`)}/coder.key`;
  writeFileSync(keyFile, "sk-test\n");
  let auth;
  t.mock.method(globalThis, "fetch", async (url, init) => {
    auth = init.headers.Authorization;
    assert.match(String(url), /\/key\/info$/);
    return new Response(JSON.stringify({ info: { spend: 9.5, max_budget: 11 } }));
  });
  const [[key, sev, text]] = await checks.coderbudget(null, {}, keyFile);
  assert.equal(auth, "Bearer sk-test");
  assert.equal(key, "coderbudget:high");
  assert.equal(sev, "warn");
  assert.match(text, /^\[Budget LiteLLM\]\(.*\) du coder : 9\.50 \/ 11 USD \(86 %\)$/);
  assert.equal(coderStatus({}, 0).coder_budget.spend, 9.5);
});

test("coder budget check: exhausted pass route warns and travels to the devbox", async (t) => {
  // 22/12 : Astra à 121/120 USD sur 7 j, passes servies par bonsai-2:9b local sans alerte côté passes.
  const prom = (v) => [{ metric: {}, value: [0, String(v)] }];
  assert.deepEqual(passRouteFrom("gpt-6-astra", prom(121.456), prom(120)), { model: "gpt-6-astra", spend: 121.46, max_budget: 120, spend_24h: 0 });
  assert.equal(passRouteFrom("gpt-6-astra", prom(30), prom(120), prom(17.144)).spend_24h, 17.14);
  for (const [spend, max] of [[[], prom(120)], [prom(1), []], [prom(1), prom(0)], [prom("NaN"), prom(120)]]) {
    assert.equal(passRouteFrom("gpt-6-astra", spend, max), null);
  }
  const { mkdtempSync, writeFileSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const keyFile = `${mkdtempSync(`${tmpdir()}/coder-`)}/coder.key`;
  writeFileSync(keyFile, "sk-test\n");
  t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ info: { spend: 1, max_budget: 90 } })));
  const queries = [];
  let day = 20;
  const get = async (url) => {
    const expr = decodeURIComponent(String(url).split("query=")[1]);
    queries.push(expr);
    return { data: { result: prom(expr.startsWith("litellm:route_spend_usd:7d") ? 121 : expr.startsWith("sum(") ? day : 120) } };
  };
  // 24/12 : au-dessus du plafond glissant mais encore servie depuis 24 h, la route n'est pas épuisée.
  assert.deepEqual(await checks.coderbudget(get, {}, keyFile), []);
  day = 0;
  queries.length = 0;
  const [[key, sev, text]] = await checks.coderbudget(get, {}, keyFile);
  assert.deepEqual(queries, ['litellm:route_spend_usd:7d{requested_model="gpt-6-astra"}',
    'litellm:route_max_budget_usd:7d{requested_model="gpt-6-astra"}',
    'sum(increase(litellm_spend_metric_total{job="litellm_budgets",requested_model="gpt-6-astra"}[24h]))']);
  assert.equal(key, "coderroute:gpt-6-astra");
  assert.equal(sev, "warn");
  assert.match(text, /^Route gpt-6-astra des passes épuisée \(121\/120 USD sur 7 j\)/);
  assert.deepEqual(coderStatus({}, 0).coder_budget.route, { model: "gpt-6-astra", spend: 121, max_budget: 120, spend_24h: 0 });
  // Prometheus injoignable : pas de route, le budget de la clé reste mesuré.
  assert.deepEqual(await checks.coderbudget(async () => { throw new Error("down"); }, {}, keyFile), []);
  assert.equal(coderStatus({}, 0).coder_budget.route, null);
});

test("digest check: no archive after 09:10 Paris flags an invented digest", async () => {
  const { mkdtempSync, writeFileSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const dir = mkdtempSync(`${tmpdir()}/digest-`);
  const at = (iso) => checks.digest(null, {}, Date.parse(iso), dir);
  assert.deepEqual(await checks.digest(null, {}, NOON, `${dir}/none`), []);
  // 09:05 Paris: today's job may still run, so yesterday's archive is checked.
  assert.equal((await at("2026-11-23T08:05:00Z"))[0][0], "digest:2026-11-22");
  writeFileSync(`${dir}/daily-2026-11-22.md`, "- [Titre]\n");
  assert.deepEqual(await at("2026-11-23T08:05:00Z"), []);
  const [[key, sev, text]] = await at("2026-11-23T08:30:00Z");
  assert.deepEqual([key, sev], ["digest:2026-11-23", "warn"]);
  assert.match(text, /^Digest tech du 2026-11-23 sans archive/);
  // Overnight the anomaly stays open instead of "resolving" at midnight.
  assert.equal((await at("2026-11-23T23:30:00Z"))[0][0], "digest:2026-11-23");
  writeFileSync(`${dir}/daily-2026-11-23.md`, "- [Titre]\n");
  assert.deepEqual(await at("2026-11-23T08:30:00Z"), []);
});

test("the Telegram message groups unreachable sources and stays plain Markdown", () => {
  const prev = { seen: {
    "docker:a": { sev: "warn", text: "Conteneur TrueNAS tika : unhealthy", since: 1, missing: true },
    "docker:unreachable": { sev: "unknown", text: "Source docker injoignable (connexion impossible)", since: 1, missing: true },
    "alerts:x": { sev: "warn", text: "Alerte X", since: 1 },
  } };
  const current = [
    ["alerts:x", "warn", "Alerte X"],
    ["disk:ws", "warn", "Workstation : disque /workspace plein à 85 %"],
    ["targets:unreachable", "unknown", `Source targets injoignable (${unreachableReason(new Error("The operation was aborted due to timeout"))})`],
    ["coderjobs:unreachable", "unknown", "Source coderjobs injoignable (délai dépassé)"],
  ];
  const text = render(diff(prev, current, NOON), NOON);
  assert.equal(text, [
    "🟠 **Homelab : 3 nouvelles anomalies, 2 résolues** · 04/11 12:00",
    "",
    "**Nouveau**",
    "🟠 Workstation : disque /workspace plein à 85 %",
    "⚪ Sources injoignables (délai dépassé) : targets, coderjobs",
    "",
    "**Résolu**",
    "✅ Conteneur TrueNAS tika : unhealthy",
    "✅ Source injoignable (connexion impossible) : docker",
    "",
    "**Toujours en cours**",
    "🟠 Alerte X",
    "",
    "🔗 [Cibles Prometheus](https://prometheus.albandrieu.com/targets) · [Alertes Prometheus](https://prometheus.albandrieu.com/alerts)",
  ].join("\n"));
  assert.doesNotMatch(text, /text_markup|^\{|```/);
});

test("the title states the worst new anomaly; links name each dashboard once", () => {
  const changes = diff({}, [["gatus:a", "warn", "Sonde a en échec"], ["smart:x", "crit", "Disque sda : SMART en échec"],
    ["coderjobs:j", "warn", "Job coder j en échec 2 fois de suite"]], NOON);
  assert.match(render(changes, NOON), /^🔴 \*\*Homelab : 3 nouvelles anomalies\*\* · 04\/11 12:00\n/);
  assert.deepEqual(linksLine(["hosts:TrueNAS:cpu", "backup:Workstation:stale", "alerts:x", "coderruns:y", "litellm:TrueNAS"]),
    ["🔗 [Grafana](https://grafana.albandrieu.com) · [Alertes Prometheus](https://prometheus.albandrieu.com/alerts)"]);
  assert.deepEqual(linksLine(["coderruns:y", "digest:2026-11-04"]), []);
  // Seules les sources injoignables : état inconnu, pas une panne.
  assert.match(render(diff({}, [["docker:unreachable", "unknown", "Source docker injoignable (délai dépassé)"]], NOON), NOON),
    /^⚪ \*\*Homelab : 1 nouvelle anomalie\*\*/);
});

test("ongoing anomalies are listed, five at most, instead of pointing to the morning briefing", () => {
  const prev = { seen: Object.fromEntries(Array.from({ length: 7 }, (_, i) => [`gatus:${i}`, { sev: "warn", text: `Sonde ${i} en échec`, since: 1 }])) };
  const text = render(diff(prev, [...Object.keys(prev.seen).map((k) => [k, "warn", prev.seen[k].text]), ["smart:x", "crit", "Disque sdb : SMART en échec"]], NOON), NOON);
  assert.match(text, /\*\*Toujours en cours\*\*\n(🟠 Sonde \d en échec\n){5}… et 2 autres\n\n🔗 \[Scrutiny\]\(.*\) · \[Gatus\]/);
  assert.doesNotMatch(text, /briefing|_/);
});

test("litellm: an unreachable relay says why, an unhealthy one shows its state, never « ? »", async () => {
  const get = async (url) => {
    if (url.includes("172.17.0.57")) throw new TypeError("fetch failed");
    return { status: "unhealthy" };
  };
  assert.deepEqual(await checks.litellm(get), [
    ["litellm:TrueNAS", "crit", "LiteLLM TrueNAS : état unhealthy, base inconnue"],
    ["litellm:Workstation", "crit", "LiteLLM Workstation indisponible (connexion impossible)"]]);
  assert.deepEqual(await checks.litellm(async () => ({ status: "healthy", db: "connected" })), []);
});

test("coder jobs: OpenClaw's how-to after the first sentence of the error is dropped", () => {
  const [[, , text]] = failingCoderJobs([{ id: "a", name: "nabla-site-alban-roadmap-pass", state: { consecutiveErrors: 3,
    lastError: "Couldn't connect to the AI service. Check your connection, then try again. For details, open Settings → Logs" } }]);
  assert.equal(text, "Job coder [nabla-site-alban-roadmap-pass](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/policies/cron/roadmap-pass.message.md)"
    + " en échec 3 fois de suite : Couldn't connect to the AI service.");
});

test("timeouts and network failures share one wording", () => {
  assert.equal(unreachableReason(new Error("The operation was aborted due to timeout")), "délai dépassé");
  assert.equal(unreachableReason(new Error("fetch failed")), "connexion impossible");
  assert.equal(unreachableReason(new Error("HTTP 500")), "HTTP 500");
});

test("links: the LiteLLM key page, without any key identifier", () => {
  assert.equal(LITELLM_UI, "http://172.17.0.24:4000/ui/api-keys/");
  assert.doesNotMatch(coderBudgetLine({ spend: 1, max_budget: 2, budget_reset_at: null }), /sk-|key=|token/);
});

test("links: a « Budget dépassé » job points to LiteLLM, another failure does not", () => {
  const [[, , over], [, , other]] = failingCoderJobs([
    { id: "a", name: "x", state: { consecutiveErrors: 6, lastError: "Budget dépassé" } },
    { id: "b", name: "y", state: { consecutiveErrors: 2, lastError: "timeout" } }]);
  assert.equal(over, "Job coder x en échec 6 fois de suite : Budget dépassé · [LiteLLM](http://172.17.0.24:4000/ui/api-keys/)");
  assert.doesNotMatch(other, /LiteLLM/);
});

test("coder jobs: an empty budget is one readable line, whatever the number of jobs", () => {
  const raw = "LLM request rejected: Budget has been exceeded! Key=openclaw-pass (sk-...xxxx) Current cost: 90.05, Max budget: 90.0 | 422";
  const lines = failingCoderJobs([
    { id: "a", name: "x", state: { consecutiveErrors: 2, lastError: raw } },
    { id: "b", name: "y", state: { consecutiveErrors: 3, lastError: "autre texte", lastErrorReason: "billing" } },
    { id: "c", name: "z", state: { consecutiveErrors: 2, lastError: "timeout" } }]);
  assert.deepEqual(lines, [
    ["coderjobs:c", "warn", "Job coder z en échec 2 fois de suite : timeout"],
    ["coderjobs:budget", "warn", `Budget épuisé, jobs du coder en attente : x, y · [LiteLLM](${LITELLM_UI})`]]);
});

test("links: a coder job links to its policy file, like apply-cron-truenas.sh picks it", () => {
  const files = readdirSync(new URL("../../policies/cron/", import.meta.url))
    .filter((f) => f.endsWith(".message.md")).map((f) => f.replace(/\.message\.md$/, ""));
  assert.deepEqual([...CRON_MESSAGES].sort(), files.sort());
  const blob = "https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/policies/cron";
  assert.equal(jobRef("nabla-compose-infra-referee"), `[nabla-compose-infra-referee](${blob}/nabla-compose-infra-referee.message.md)`);
  assert.equal(jobRef("nabla-yubikey-openspec-pass"), `[nabla-yubikey-openspec-pass](${blob}/openspec-pass.message.md)`);
  // Nom inconnu, identifiant ou caractères Markdown : jamais de lien.
  for (const name of ["daily", "0f6c2d9e-1b2a-4c3d-9e8f-001122334455", "x](https://evil.example)", "../roadmap-pass", undefined]) {
    assert.equal(jobRef(name), name);
  }
  const [[, , text]] = hollowCoderRuns([{ jobId: "u", jobName: "nabla-compose-infra-referee", status: "ok", ts: 1,
    sessionKey: "agent:coder:x", durationMs: 25_000, usage: { output_tokens: 43 } }]);
  assert.match(text, /^Job coder \[nabla-compose-infra-referee\]\(https:\/\/github\.com\/.*\) : compte rendu non fiable/);
  const [[, , push]] = masterPushRuns([{ jobId: "u", jobName: "nabla-site-alban-roadmap-pass", ts: NOON, summary: "GH013",
    sessionKey: "agent:coder:x" }], NOON);
  assert.match(push, /^Run coder \[nabla-site-alban-roadmap-pass\]\(.*\/roadmap-pass\.message\.md\) du /);
});

test("links: the Vercel evidence anomaly points to its recipe", () => {
  assert.deepEqual(linksLine(["vercel:evidence:missing", "vercel:evidence:stale"]),
    ["🔗 [Recette Vercel](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/docs/recettes/vercel-fluid-memory.md)"]);
  assert.deepEqual(linksLine(["vercel:cpu:WATCH"]), []);
});

test("links: a Prometheus alert opens the alerts page filtered on its name", () => {
  assert.deepEqual(linksLine(["alerts:alertname=LiteLLMRouteBudgetLow,job=litellm", "alerts:job=x,alertname=NodeDown"]),
    ["🔗 [LiteLLMRouteBudgetLow](https://prometheus.albandrieu.com/alerts?search=LiteLLMRouteBudgetLow)"
      + " · [NodeDown](https://prometheus.albandrieu.com/alerts?search=NodeDown)"]);
  // Nom hors grammaire Prometheus : page non filtrée.
  assert.deepEqual(linksLine(["alerts:alertname=a b&c=d"]), ["🔗 [Alertes Prometheus](https://prometheus.albandrieu.com/alerts)"]);
});

test("budget copied to the devbox through a strict ssh target, never the key", () => {
  const args = devboxBudgetArgs("coder@openclaw-devbox:2222", "/cred");
  assert.deepEqual(args.slice(0, 4), ["-p", "2222", "-i", "/cred/id_ed25519"]);
  assert.ok(args.includes("StrictHostKeyChecking=yes") && args.includes("BatchMode=yes"));
  assert.equal(args.at(-2), "coder@openclaw-devbox");
  assert.match(args.at(-1), /^umask 077 && cat > \.pass-triage-budget\.json\.tmp && mv /);
  for (const bad of ["coder@host", "coder@host:22;rm -rf /", "-oProxyCommand=x@h:1"]) assert.equal(devboxBudgetArgs(bad), null);
});
