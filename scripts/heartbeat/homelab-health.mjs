#!/usr/bin/env node
// Homelab health collector for the OpenClaw heartbeat (TrueNAS and Workstation).
// Read-only HTTP probes. Prints NO_REPLY unless an anomaly appeared or cleared;
// the model only relays this text. Ongoing anomalies are recalled (5 at most) under
// each change and listed in full by the morning briefing.
import { execFile, execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";
import { promisify } from "node:util";
import { vercelFinopsCheck, vercelReportPath } from "./vercel-finops.mjs";

const TRUENAS = "172.17.0.24";
export const WORKSTATION = "172.17.0.57";
const PROM = `http://${TRUENAS}:9090`;
const HOSTS = { TrueNAS: 'job="truenas_node"', Workstation: `instance="${WORKSTATION}:9100"` };
const FS = 'fstype!~"tmpfs|devtmpfs|overlay|squashfs|ramfs|nsfs|tracefs|fusectl|autofs|fuse.lxcfs"';
const LITELLM = { TrueNAS: "http://litellm:4000", Workstation: `http://${WORKSTATION}:4000` };
export const STATE = process.env.HOMELAB_HEALTH_STATE
  ?? join(process.env.HOME ?? ".", ".openclaw/nabla-heartbeat/homelab-health.json");
// The coder agent cannot reach the LAN: each of its sessions is seeded from
// this workspace, so the heartbeat leaves it the current anomalies there.
export const CODER_STATUS = process.env.CODER_STATUS_FILE
  ?? join(process.env.HOME ?? ".", ".openclaw/workspace-coder/status/homelab-health.json");
// The coder's own LiteLLM key (file SecretRef): /key/info on it returns only
// its spend and budget. The key is sent to LiteLLM and nowhere else.
export const CODER_KEY = process.env.CODER_LITELLM_KEY_FILE
  ?? join(process.env.HOME ?? ".", ".openclaw/credentials/litellm/coder.key");
// The 09:00 tech digest archives the titles it publishes: no archive means its
// model answered without running the pipeline (invented digests, 20 and 23/11).
export const DIGEST_ARCHIVE = join(process.env.HOME ?? ".", ".openclaw/workspace/archive/tech-news-digest");
let coderBudgetSeen = null;
// Last page of `cron runs` read by the coderruns check (null: not measured), for the briefing.
export let coderRunsSeen = null;
const ICON = { crit: "🔴", warn: "🟠", unknown: "⚪" };
const RANK = { crit: 0, warn: 1, unknown: 2 };
const MAX_LINES = 40;
const ONGOING_LINES = 5;
// Tableau de bord à ouvrir pour chaque contrôle : hostnames publics du catalogue nabla-compose
// (catalog/generated/entities.json), derrière Cloudflare Access. Sans interface exposée, pas de lien.
const GRAFANA = ["Grafana", "https://grafana.albandrieu.com"];
const REPO = "https://github.com/AlbanAndrieu/nabla-openclaw/blob/master";
export const DASHBOARDS = {
  alerts: ["Alertes Prometheus", "https://prometheus.albandrieu.com/alerts"],
  targets: ["Cibles Prometheus", "https://prometheus.albandrieu.com/targets"],
  hosts: GRAFANA, services: GRAFANA, backup: GRAFANA,
  gatus: ["Gatus", "https://gatus.albandrieu.com"],
  docker: ["Portainer", "https://portainer.albandrieu.com"],
  smart: ["Scrutiny", "https://scrutiny.albandrieu.com"],
  "vercel:evidence": ["Recette Vercel", `${REPO}/docs/recettes/vercel-fluid-memory.md`],
};
// Interface LiteLLM de TrueNAS, qui porte la clé du coder : réseau local seulement, la route publique
// litellm.albandrieu.com est retirée depuis le 05/11/2026. En v1.114.2, /ui/api-keys/ liste les clés,
// leur dépense et leur budget ; aucun identifiant de clé dans l'URL.
export const LITELLM_UI = `http://${TRUENAS}:4000/ui/api-keys/`;
// Consignes des jobs cron (policies/cron/<nom>.message.md) : un test compare cette liste au dépôt.
export const CRON_MESSAGES = new Set(["daily-tech-news-digest", "fastapi-sample-daily-improvement", "morning-briefing",
  "nabla-compose-infra-referee", "openspec-pass", "roadmap-pass", "security-audit-daily"]);
// Nom de job lié à sa consigne, choisie comme dans apply-cron-truenas.sh ; nom inconnu ou douteux : texte seul.
export function jobRef(name) {
  const file = /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name ?? "") && String(name).replace(/^.+-(roadmap-pass|openspec-pass)$/, "$1");
  return CRON_MESSAGES.has(file) ? `[${name}](${REPO}/policies/cron/${file}.message.md)` : name;
}
// Gateway CLI of the packaged image (`cd /app && node openclaw.mjs`). Not read from
// $OPENCLAW_CLI: OpenClaw's exec tool sets it to "1" as a child-shell marker, so the
// heartbeat ran `node 1` and the coderruns check never worked (25/11).
export const OPENCLAW_CLI = "/app/openclaw.mjs";
// A coder run recorded "ok" below either bound ran no tool: on 23/11 the
// fastapi-sample job reported PASS in 17-30 s with ~180 output tokens (the
// report alone), while its `pytest --cov` takes ~80 s by itself.
export const HOLLOW_RUN = { minMs: 60_000, minOutputTokens: 400, minReadTokens: 60_000 };

async function getJson(url) {
  const res = await fetch(url, { signal: AbortSignal.timeout(10_000) });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

const query = async (get, expr) =>
  (await get(`${PROM}/api/v1/query?query=${encodeURIComponent(expr)}`)).data.result;
const value = (sample) => Number(sample?.value[1] ?? 0);

export function dockerAnomalies(containers) {
  return containers.flatMap(({ Names, State, Status, Health }) => {
    const name = Names[0].replace(/^\//, "");
    const code = /^Exited \((\d+)\)/.exec(Status)?.[1];
    const reason = State === "restarting" ? "redémarre en boucle"
      : State === "dead" ? "mort"
      : Health?.Status === "unhealthy" || /\(unhealthy\)/.test(Status) ? "contrôle de santé en échec"
      : State === "exited" && code !== "0" ? `arrêté (code ${code ?? "?"})`
      : null;
    return reason ? [[`docker:${name}`, "warn", `Application TrueNAS ${name.replace(/^ix-/, "")} : ${reason}`]] : [];
  });
}

const usd = (n) => (typeof n === "number" && Number.isFinite(n) && n >= 0 ? n : null);

// Spend, cap and reset date only, from a LiteLLM /key/info payload.
export function coderBudgetFrom(payload) {
  const info = payload?.info ?? {};
  const spend = usd(info.spend);
  const max = usd(info.max_budget);
  if (spend === null || max === null || max === 0) return null;
  const reset = Date.parse(info.budget_reset_at ?? "");
  return { spend: Math.round(spend * 100) / 100, max_budget: max, budget_duration: info.budget_duration ?? null,
    budget_reset_at: Number.isFinite(reset) ? new Date(reset).toISOString() : null };
}

// Route des passes (22/12) : Astra à 121/120 USD sur 7 j, le routeur l'a sautée et les passes sont
// tombées par replis sur bonsai-2:9b local. Copiée dans la devbox avec le budget : le pré-triage
// saute la passe tant que la route est épuisée. Mêmes séries que l'alerte LiteLLMRouteBudgetExhausted.
export const PASS_ROUTE = process.env.CODER_PASS_ROUTE ?? "gpt-6-astra";

// spend_24h (23/12) : le pré-triage règle le rythme des passes sur max_budget / 7 par 24 h ;
// le 21/12, 17 passes à ~3 USD avaient épuisé en un jour et demi le plafond de la semaine.
export function passRouteFrom(model, spendResult, maxResult, dayResult = []) {
  const spend = usd(Number(spendResult?.[0]?.value?.[1]));
  const max = usd(Number(maxResult?.[0]?.value?.[1]));
  if (spend === null || max === null || max === 0) return null;
  const day = usd(Number(dayResult?.[0]?.value?.[1] ?? 0)) ?? 0;
  return { model, spend: Math.round(spend * 100) / 100, max_budget: max, spend_24h: Math.round(day * 100) / 100 };
}

async function passRoute(get, model = PASS_ROUTE) {
  const sel = `{requested_model="${model}"}`;
  return passRouteFrom(model, await query(get, `litellm:route_spend_usd:7d${sel}`),
    await query(get, `litellm:route_max_budget_usd:7d${sel}`),
    await query(get, `sum(increase(litellm_spend_metric_total{job="litellm_budgets",requested_model="${model}"}[24h]))`));
}

export function coderBudgetLine(budget = coderBudgetSeen) {
  if (!budget) return `⚪ [Budget LiteLLM](${LITELLM_UI}) du coder : non mesuré`;
  const pct = (100 * budget.spend) / budget.max_budget;
  const icon = pct >= 100 ? "🔴" : pct >= 80 ? "🟠" : "✅";
  const reset = budget.budget_reset_at
    ? `, remise à zéro le ${new Date(budget.budget_reset_at).toLocaleDateString("fr-FR", { timeZone: "Europe/Paris" })}` : "";
  return `${icon} [Budget LiteLLM](${LITELLM_UI}) du coder : ${budget.spend.toFixed(2)} / ${budget.max_budget} USD (${pct.toFixed(0)} %)${reset}`;
}

// Latest "ok" run of each coder job (`cron runs` entries), flagged when it ran no tool.
// It stays flagged until a later run of the same job does real work.
export function hollowCoderRuns(entries) {
  const latest = new Map();
  for (const run of entries) {
    if (run.status !== "ok" || !run.sessionKey?.startsWith("agent:coder:")) continue;
    if (!(latest.get(run.jobId)?.ts >= run.ts)) latest.set(run.jobId, run);
  }
  return [...latest.values()]
    // A single model call never reads its own prompt back from cache: on 24/11 the
    // daily job invented a SHA and a PR in one call (65 s, 795 tokens, no cache read),
    // while every run with tool round trips reads 30k-600k cached tokens.
    // La durée ne compte qu'à défaut d'usage : le 10-11/12, des passes bloquées par
    // pass-triage duraient 25-35 s avec 76k-125k tokens relus du cache (outils exécutés).
    // 22/12 : le relais Astra ne rapporte plus de lecture de cache ; des passes de 72k-386k tokens
    // d'entrée (2 à 9 appels) étaient signalées. Un seul appel lit moins de 60k tokens (24/11 : 8,7k).
    .filter((run) => run.usage?.output_tokens < HOLLOW_RUN.minOutputTokens
      || (Number.isFinite(run.usage?.input_tokens)
        ? run.usage.input_tokens + (run.usage.cache_read_tokens ?? 0) < HOLLOW_RUN.minReadTokens
        : run.durationMs < HOLLOW_RUN.minMs))
    // Le constat d'abord, la mesure ensuite (20/12 : « « ok » en 25 s, 43 tokens de sortie » illisible).
    .map((run) => [`coderruns:${run.jobId}`, "warn", `Job coder ${jobRef(run.jobName ?? run.jobId)} : compte rendu non fiable, `
      + `aucun outil exécuté (${Number.isFinite(run.durationMs) ? Math.round(run.durationMs / 1000) : "?"} s, `
      + `${run.usage?.output_tokens ?? "?"} tokens)`]);
}

// Latest coder run per job of the last 24 h, whatever its status, whose report matches `pattern`.
function latestCoderRunsMatching(entries, now, pattern) {
  const latest = new Map();
  for (const run of entries) {
    if (run.sessionKey?.startsWith("agent:coder:") && now - run.ts < 86_400_000 && pattern.test(run.summary ?? "")
      && !(latest.get(run.jobId)?.ts >= run.ts)) latest.set(run.jobId, run);
  }
  return [...latest.values()];
}
const runLabel = (run) => `Run coder ${jobRef(run.jobName ?? run.jobId)} du `
  + new Date(run.ts).toLocaleString("fr-FR", { timeZone: "Europe/Paris", dateStyle: "short", timeStyle: "short" });

// A push refused on master: on 27/11 GH013 stopped nabla-site-bababou (09:37) and nabla-yubikey (14:49).
const MASTER_PUSH = /GH013|Changes must be made through a pull request|push[^\n]{0,30}(?:sur|to|vers) `?master`?[^\n]{0,20}refus/i;
export function masterPushRuns(entries, now) {
  return latestCoderRunsMatching(entries, now, MASTER_PUSH).map((run) => [`coderruns:push:${run.jobId}`, "warn",
    `${runLabel(run)} : push refusé sur master, la passe doit pousser sa branche et ouvrir une PR`]);
}

// OpenClaw empties then re-extracts .openclaw/sandbox-skills before each exec, without a lock:
// on 28/11 at 00:45 parallel exec calls of one session raced (tar "File exists", rm "Directory
// not empty") and every probe of the daily job failed.
const SANDBOX_SYNC = /sandbox-skills|Cannot open: File exists/;
export function sandboxSyncRuns(entries, now) {
  return latestCoderRunsMatching(entries, now, SANDBOX_SYNC).map((run) => [`coderruns:sandbox:${run.jobId}`, "warn",
    `${runLabel(run)} : synchro de la sandbox devbox en échec (tar/rm sur sandbox-skills), commandes non exécutées`]);
}

// Enabled coder job whose last runs all failed. From 20 to 26/11 five jobs hit the
// cron setup watchdog 5-6 nights in a row and only OpenClaw's own failure alerts
// said so: the anomaly now stays open in the briefing until a run succeeds.
// 25-28/12 : clé des passes vide pendant deux jours, neuf jobs répétaient chacun l'erreur brute de
// LiteLLM (« LLM request rejected: … Key=… | 422 ») ; un budget vide tient désormais en une ligne.
// « billing » : motif d'OpenClaw pour le code 402 que LiteLLM renvoie (nabla-compose, 28/12).
const overBudget = ({ state }) => state.lastErrorReason === "billing" || /budget has been exceeded/i.test(state.lastError ?? "");
export function failingCoderJobs(jobs) {
  const failing = jobs.filter((job) => job.enabled !== false && job.state?.consecutiveErrors >= 2);
  const waiting = failing.filter(overBudget);
  const budget = waiting.length ? [["coderjobs:budget", "warn", `Budget épuisé, jobs du coder en attente : `
    + `${waiting.map((job) => jobRef(job.name ?? job.id)).join(", ")} · [LiteLLM](${LITELLM_UI})`]] : [];
  return failing
    .filter((job) => !waiting.includes(job))
    .map((job) => {
      // Première phrase seulement : la suite des erreurs OpenClaw est un mode d'emploi (« Check your connection… »).
      const cause = String(job.state.lastError ?? "cause inconnue").split(/\n|(?<=\.)\s/)[0].trim().slice(0, 160);
      return [`coderjobs:${job.id}`, "warn", `Job coder ${jobRef(job.name ?? job.id)} en échec `
        + `${job.state.consecutiveErrors} fois de suite : ${cause}${/budget/i.test(cause) ? ` · [LiteLLM](${LITELLM_UI})` : ""}`
        + timeoutDiag(job, cause)];
    })
    .concat(budget);
}

// 23/12 : quatre timeouts de security-audit-daily (« last phase: model-call-started ») ont demandé
// une vingtaine d'appels d'outils pour séparer saturation TrueNAS, repli local et appel bloqué ;
// l'alerte donne la commande Workstation qui refait ce recoupement sur la fenêtre du dernier run.
export function timeoutDiag(job, cause) {
  const at = job.state?.lastRunAtMs;
  if (!/timed out/i.test(cause) || !Number.isFinite(at)) return "";
  const start = new Date(at).toLocaleString("sv-SE", { timeZone: "Europe/Paris" }).slice(0, 16);
  const minutes = Math.ceil((job.payload?.timeoutSeconds ?? 1800) / 60);
  return ` · diagnostic : \`just coder-timeout-diag "${start}" ${minutes}\``;
}

// execFile's message is the command line; the cause is the CLI's first stderr line.
const openclawCli = (args) => promisify(execFile)(process.execPath, [OPENCLAW_CLI, ...args],
  { timeout: 25_000, maxBuffer: 4 << 20 }).then(({ stdout }) => stdout, (err) => {
  throw new Error(err.killed ? "délai dépassé" : err.stderr?.trim().split("\n")[0] || "CLI OpenClaw en échec");
});

// 24/12 : trois lignes « Alerte LiteLLMKeyBudgetLow » identiques, sans dire quelle clé était en cause.
// 28/12 : les autres noms de règle ne disaient rien non plus à un lecteur ; sans phrase ici, le résumé de la règle.
const ALERT_TEXT = {
  NablaExporterTargetDown: (l) => `Mesures de ${l.job} absentes : leur collecteur ne répond plus`,
  NablaServiceProbeFailing: () => "Un service surveillé ne répond plus",
  NablaManyProbesFailing: () => "Plusieurs services surveillés ne répondent plus",
  NablaCoreServiceDown: () => "Un service essentiel ne répond plus",
  ResticBackupStale: () => "Sauvegarde de la Workstation : aucune réussite depuis plus de 26 h",
  LiteLLMKeyBudgetLow: (l) => `Budget presque épuisé : clé ${l.api_key_alias}, moins de 20 % restant`,
  LiteLLMKeyBudgetExhausted: (l) => `Budget épuisé : clé ${l.api_key_alias}, ses requêtes sont refusées`,
  LiteLLMRouteBudgetLow: (l) => `Budget presque épuisé : modèle ${l.requested_model}, sur 7 jours glissants`,
  LiteLLMRouteBudgetExhausted: (l) => `Budget dépassé : modèle ${l.requested_model}, sur 7 jours glissants`,
};
// Clé LiteLLM lue par le contrôle coderbudget (alias actuel et ancien).
const CODER_ALIASES = new Set(["openclaw-pass", "openclaw-coder"]);

// Un fait, une ligne (24/12) : l'alerte « presque épuisé » s'efface devant « épuisé », et les alertes
// Prometheus devant coderbudget et coderroute, qui donnent les montants du même budget.
export function dropDuplicates(current) {
  const keys = new Set(current.map(([key]) => key));
  return current.filter(([key]) => {
    // Le service en panne et l'âge de la sauvegarde ont déjà leur ligne, plus précise que l'alerte.
    if (/^alerts:alertname=Nabla(ServiceProbeFailing|ManyProbesFailing)(,|$)/.test(key)) return !current.some(([k]) => k.startsWith("gatus:"));
    if (/^alerts:alertname=ResticBackupStale(,|$)/.test(key)) return !current.some(([k]) => k.startsWith("backup:Workstation:"));
    if (key === "coderbudget:high") return !keys.has("coderbudget:exhausted");
    if (!/^alerts:alertname=LiteLLM(Key|Route)Budget(Low|Exhausted),/.test(key)) return true;
    if (key.includes("BudgetLow,") && keys.has(key.replace("BudgetLow,", "BudgetExhausted,"))) return false;
    const label = Object.fromEntries(key.slice("alerts:".length).split(",").map((part) => part.split("=", 2)));
    if (CODER_ALIASES.has(label.api_key_alias)) return !keys.has("coderbudget:high") && !keys.has("coderbudget:exhausted");
    return !keys.has(`coderroute:${label.requested_model}`);
  });
}

// Each check returns [key, severity, text]; keys start with the check name so
// an unreachable source keeps its previous anomalies instead of "resolving" them.
export const checks = {
  async alerts(get) {
    const { data } = await get(`${PROM}/api/v1/alerts`);
    return data.alerts
      .filter((a) => a.state === "firing" && a.labels.severity !== "info")
      .map(({ labels, annotations }) => {
        const id = Object.entries(labels).filter(([k]) => k !== "severity").sort()
          .map(([k, v]) => `${k}=${v}`).join(",");
        // The job names the exporter or service; the instance is only an IP:port.
        const where = [labels.job ?? labels.instance, labels.mountpoint].filter(Boolean).join(" ");
        return [`alerts:${id}`, labels.severity === "critical" ? "crit" : "warn",
          ALERT_TEXT[labels.alertname]?.(labels) ?? `Alerte ${annotations?.summary ?? labels.alertname}${where ? ` (${where})` : ""}`];
      });
  },
  async targets(get) {
    const [{ data: targets }, { data: alerts }] = await Promise.all([
      get(`${PROM}/api/v1/targets?state=active`), get(`${PROM}/api/v1/alerts`)]);
    const alerted = new Set(alerts.alerts.map((a) => a.labels.instance));
    return targets.activeTargets
      // Exporters of apps not deployed yet (nabla-compose `operational_state: planned`) are expected down.
      .filter((t) => t.health !== "up" && t.labels.operational_state !== "planned" && !alerted.has(t.labels.instance))
      .map((t) => [`targets:${t.labels.job}`, "warn", `Mesures de ${t.labels.job} absentes : Prometheus ne peut pas les lire`]);
  },
  async hosts(get) {
    const out = [];
    for (const [host, sel] of Object.entries(HOSTS)) {
      const q = (expr) => query(get, expr);
      if (!(await q(`node_memory_MemTotal_bytes{${sel}}`)).length) {
        out.push([`hosts:${host}:metrics`, "unknown", `${host} : CPU, RAM et disque non collectés par Prometheus`]);
        continue;
      }
      const [[cpu], [mem], disks, pools, units] = await Promise.all([
        q(`100 * (1 - avg(rate(node_cpu_seconds_total{${sel},mode="idle"}[15m])))`),
        // MemAvailable leaves out the ZFS ARC the kernel reclaims down to c_min: count it as available,
        // like nabla-compose's TrueNASHostOutOfMemory rule; hosts without ZFS metrics fall back to MemAvailable.
        q(`100 * (1 - (node_memory_MemAvailable_bytes{${sel}} + (clamp_min(node_zfs_arc_size{${sel}} - node_zfs_arc_c_min{${sel}}, 0)`
          + ` or node_memory_MemAvailable_bytes{${sel}} * 0)) / node_memory_MemTotal_bytes{${sel}})`),
        q(`100 * (1 - node_filesystem_avail_bytes{${sel},${FS}} / node_filesystem_size_bytes{${sel},${FS}}) >= 85`),
        q(`node_zfs_zpool_state{${sel},state!="online"} == 1`),
        q(`node_systemd_unit_state{${sel},state="failed"} == 1`),
      ]);
      if (value(cpu) >= 90) out.push([`hosts:${host}:cpu`, "warn", `${host} : CPU ${value(cpu).toFixed(0)} % sur 15 min`]);
      if (value(mem) >= 90) out.push([`hosts:${host}:mem`, value(mem) >= 95 ? "crit" : "warn", `${host} : RAM ${value(mem).toFixed(0)} %`]);
      // Bind mounts repeat a device: report it once, under its shortest mountpoint.
      const byDevice = new Map(disks.toSorted((a, b) => b.metric.mountpoint.length - a.metric.mountpoint.length)
        .map((d) => [d.metric.device, d]));
      for (const d of byDevice.values()) {
        out.push([`hosts:${host}:disk:${d.metric.mountpoint}`, value(d) >= 95 ? "crit" : "warn",
          `${host} : disque ${d.metric.mountpoint} plein à ${value(d).toFixed(0)} %`]);
      }
      for (const p of pools) out.push([`hosts:${host}:zpool:${p.metric.zpool}`, "crit", `${host} : pool ZFS ${p.metric.zpool} ${p.metric.state}`]);
      for (const u of units) out.push([`hosts:${host}:unit:${u.metric.name}`, "warn", `${host} : service systemd ${u.metric.name} en échec`]);
    }
    return out;
  },
  async gatus(get) {
    const endpoints = await get(`http://${TRUENAS}:8085/api/v1/endpoints/statuses?page=1&pageSize=500`);
    return endpoints.filter((e) => e.results?.length && !e.results.at(-1).success)
      .map((e) => [`gatus:${e.key}`, "warn", `${e.name} ne répond plus`]);
  },
  async docker(get) {
    // The read-only proxy publishes no host port since 10/11: reached on the docker-proxy network.
    return dockerAnomalies(await get("http://docker-socket-proxy:2375/containers/json?all=1"));
  },
  async smart(get) {
    const { data } = await get(`http://${TRUENAS}:31054/api/summary`);
    return Object.entries(data.summary).filter(([, s]) => s.device.device_status !== 0)
      .map(([wwn, { device: d }]) => [`smart:${wwn}`, "crit", `Disque ${d.device_name} (${d.model_name}) : SMART en échec (Scrutiny)`]);
  },
  async vercel(_get, prev) {
    // Snapshot updated separately from an authenticated workstation.
    // Each hourly heartbeat only reads a local private 0600 report.
    return vercelFinopsCheck(prev, vercelReportPath(STATE));
  },
  async services(get) {
    const sel = HOSTS.Workstation;
    const [health, [age], [up]] = await Promise.all([
      query(get, `workstation_container_healthy{${sel}}`),
      query(get, `time() - node_textfile_mtime_seconds{${sel},file=~".*/docker-health.prom"}`),
      query(get, `up{${sel}}`),
    ]);
    // An exporter that is down is already reported by the hosts check.
    if (!health.length) {
      return value(up) === 1 ? [["services:Workstation:missing", "unknown", "Workstation : santé de postgres et redis non collectée"]] : [];
    }
    // The timer rewrites the file every minute: older values say nothing.
    if (value(age) > 300) {
      return [["services:Workstation:stale", "unknown", `Workstation : santé de postgres et redis figée depuis ${Math.round(value(age) / 60)} min`]];
    }
    return health.filter((s) => value(s) < 1)
      .map((s) => [`services:Workstation:${s.metric.container}`, "warn", `Workstation : conteneur ${s.metric.container} arrêté ou non sain`]);
  },
  // Restic touches /var/lib/restic/last-success.prom after each successful nightly
  // backup; node_exporter exports its mtime. Zabbix alerts at 26 h too.
  async backup(get) {
    const sel = HOSTS.Workstation;
    const [[age], [up]] = await Promise.all([
      query(get, `time() - node_textfile_mtime_seconds{${sel},file=~".*/last-success.prom"}`),
      query(get, `up{${sel}}`),
    ]);
    if (!age) {
      return value(up) === 1 ? [["backup:Workstation:missing", "unknown", "Workstation : aucune sauvegarde Restic réussie connue"]] : [];
    }
    const hours = value(age) / 3600;
    if (hours <= 26) return [];
    return [["backup:Workstation:stale", hours > 72 ? "crit" : "warn",
      `Workstation : dernière sauvegarde Restic réussie il y a ${Math.round(hours)} h`]];
  },
  async digest(_get, _prev, now = Date.now(), dir = DIGEST_ARCHIVE) {
    if (!existsSync(dir)) return []; // no digest job on this Gateway
    const paris = (t) => new Date(t).toLocaleString("sv-SE", { timeZone: "Europe/Paris" });
    // Before 09:10 the last expected run is yesterday's (12 h back, whatever the DST).
    const day = paris(paris(now).slice(11) >= "09:10" ? now : now - 12 * 3600_000).slice(0, 10);
    if (existsSync(join(dir, `daily-${day}.md`))) return [];
    return [[`digest:${day}`, "warn",
      `Digest tech du ${day} sans archive : pipeline non exécuté, digest livré probablement inventé`]];
  },
  async coderbudget(get, prev, keyFile = CODER_KEY) {
    let key;
    try {
      key = readFileSync(keyFile, "utf8").trim();
    } catch {
      return []; // no coder agent on this Gateway
    }
    const res = await fetch(`${LITELLM.TrueNAS}/key/info`, {
      headers: { Authorization: `Bearer ${key}` }, signal: AbortSignal.timeout(10_000),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    coderBudgetSeen = coderBudgetFrom(await res.json());
    if (!coderBudgetSeen) throw new Error("réponse /key/info sans budget");
    const route = coderBudgetSeen.route = await passRoute(get).catch(() => null);
    // Fenêtre glissante, alors que LiteLLM remet son compteur à zéro par tranche : au-delà du plafond mais
    // encore servie depuis 24 h, la route n'est pas épuisée (24/12 : 200/90 USD, Astra répondait).
    const out = route && route.spend >= route.max_budget && !route.spend_24h ? [[`coderroute:${route.model}`, "warn",
      `Route ${route.model} des passes épuisée (${route.spend.toFixed(0)}/${route.max_budget} USD sur 7 j) : `
      + "passes roadmap sautées au pré-triage plutôt que servies par un modèle local"]] : [];
    const pct = (100 * coderBudgetSeen.spend) / coderBudgetSeen.max_budget;
    if (pct < 80) return out;
    return [...out, [`coderbudget:${pct >= 100 ? "exhausted" : "high"}`, pct >= 100 ? "crit" : "warn",
      coderBudgetLine(coderBudgetSeen).replace(/^\S+ /, "")]];
  },
  async litellm(get) {
    const out = [];
    for (const [host, base] of Object.entries(LITELLM)) {
      // Unreachable LiteLLM is the anomaly itself, not a missing source.
      // 20/12 : « LiteLLM Workstation : fetch failed, base ? » mêlait la cause réseau et l'état.
      const r = await get(`${base}/health/readiness`).catch((err) => ({ error: unreachableReason(err) }));
      if (r.error) out.push([`litellm:${host}`, "crit", `LiteLLM ${host} indisponible (${r.error})`]);
      else if (r.status !== "healthy" || r.db !== "connected") {
        out.push([`litellm:${host}`, "crit", `LiteLLM ${host} : état ${r.status ?? "inconnu"}, base ${r.db ?? "inconnue"}`]);
      }
    }
    return out;
  },
  // Read-only run history (SQLite, so through the CLI). Newest first, every status:
  // ~135 runs a day (80 coder passes, 48 heartbeats), and a refused push ends some in error.
  async coderruns(_get, _prev, cli = openclawCli, workspace = dirname(dirname(CODER_STATUS)), now = Date.now()) {
    if (!existsSync(workspace)) return []; // no coder agent on this Gateway
    const page = JSON.parse(await cli(["cron", "runs", "--all", "--limit", "200", "--timeout", "20000", "--json"]));
    coderRunsSeen = page.entries ?? [];
    return [...hollowCoderRuns(coderRunsSeen), ...masterPushRuns(coderRunsSeen, now), ...sandboxSyncRuns(coderRunsSeen, now)];
  },
  async coderjobs(_get, _prev, cli = openclawCli, workspace = dirname(dirname(CODER_STATUS))) {
    if (!existsSync(workspace)) return [];
    const page = JSON.parse(await cli(["cron", "list", "--agent", "coder", "--json", "--timeout", "20000"]));
    return failingCoderJobs(page.jobs ?? []);
  },
};

export async function collect(prev, get = getJson) {
  const names = Object.keys(checks);
  const results = await Promise.allSettled(names.map((name) => checks[name](get, prev)));
  return dropDuplicates(results.flatMap((r, i) => {
    if (r.status === "fulfilled") return r.value;
    const name = names[i];
    const kept = Object.entries(prev.seen ?? {})
      .filter(([key]) => key.startsWith(`${name}:`) && key !== `${name}:unreachable`)
      .map(([key, v]) => [key, v.sev, v.text]);
    return [[`${name}:unreachable`, "unknown", `Source ${name} injoignable (${unreachableReason(r.reason)})`], ...kept];
  }));
}

// Same wording for every timeout or network failure, so that Telegram can group them.
export function unreachableReason(reason) {
  const text = String(reason?.message ?? reason);
  if (/abort|timeout|timed out|délai/i.test(text)) return "délai dépassé";
  if (/fetch failed|ECONNREFUSED|EHOSTUNREACH|ENOTFOUND|socket/i.test(text)) return "connexion impossible";
  return text;
}

export function diff(prev, current, now) {
  const seen = {};
  const fresh = [];
  const ongoing = [];
  for (const [key, sev, text] of current) {
    seen[key] = { sev, text, since: prev.seen?.[key]?.since ?? now };
    // La clé sert au lien du message, pas à l'état persisté.
    (prev.seen?.[key] ? ongoing : fresh).push({ key, ...seen[key] });
  }
  // Une résolution n'est annoncée qu'à la deuxième absence de suite (24/12) : une alerte qui clignote
  // envoyait « résolu » puis « nouveau » à une heure d'écart. Absorbée par une ligne plus précise, elle se tait.
  const gone = [];
  for (const [key, v] of Object.entries(prev.seen ?? {})) {
    if (seen[key] || !dropDuplicates([...current, [key]]).some(([k]) => k === key)) continue;
    if (v.missing) gone.push({ key, sev: v.sev, text: v.text, since: v.since });
    else seen[key] = { ...v, missing: true };
  }
  return { seen, fresh, gone, ongoing };
}

export function listLines(items, icon, max = MAX_LINES) {
  const sorted = [...items].sort((a, b) => RANK[a.sev] - RANK[b.sev]);
  // A single remaining item takes the place of its "… et 1 autre" line.
  const shown = items.length === max + 1 ? items.length : max;
  const lines = sorted.slice(0, shown).map((item) => `${icon ?? ICON[item.sev]} ${item.text}`);
  if (items.length > shown) lines.push(`… et ${items.length - shown} autres`);
  return lines;
}

const UNREACHABLE = /^Source (\S+) injoignable \((.*)\)$/;

// One line per failure reason instead of one per unreachable source.
export function groupUnreachable(items) {
  const byReason = new Map();
  const rest = [];
  for (const item of items) {
    const [, source, reason] = UNREACHABLE.exec(item.text) ?? [];
    if (!source) rest.push(item);
    else byReason.set(reason, [...(byReason.get(reason) ?? []), source]);
  }
  const grouped = [...byReason].map(([reason, sources]) => ({
    sev: "unknown",
    text: `${sources.length > 1 ? "Sources injoignables" : "Source injoignable"} (${reason}) : ${sources.join(", ")}`,
  }));
  return [...rest, ...grouped];
}

// Prometheus 3.x filtre sa page d'alertes sur le nom de la règle (`?search=`).
const ALERT_NAME = /^alerts:(?:.*,)?alertname=([A-Za-z_:][\w:]*)(?:,|$)/;
function dashboard(key) {
  const alert = ALERT_NAME.exec(key)?.[1];
  if (alert) return [alert, `${DASHBOARDS.alerts[1]}?search=${alert}`];
  return DASHBOARDS[key.split(":", 2).join(":")] ?? DASHBOARDS[key.split(":")[0]];
}

// Une ligne « 🔗 » vers les tableaux de bord des anomalies données, sans doublon.
export function linksLine(keys) {
  const links = new Map(keys.map(dashboard).filter(Boolean));
  return links.size ? [`🔗 ${[...links].map(([name, url]) => `[${name}](${url})`).join(" · ")}`] : [];
}

const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`;

// Plain Markdown (the Telegram channel renders it): bold titles, one line per anomaly.
// La première ligne dit l'état à elle seule : pire nouveauté, compteurs et heure.
export function render({ fresh, gone, ongoing }, now) {
  // Seul, le retour à la normale d'un simple avertissement ne dérange personne (24/12) : le briefing donne l'état.
  if (!fresh.length && !gone.some((item) => item.sev === "crit")) return "NO_REPLY";
  const stamp = new Date(now).toLocaleString("fr-FR",
    { timeZone: "Europe/Paris", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  const worst = fresh.reduce((sev, item) => (RANK[item.sev] < RANK[sev] ? item.sev : sev), "unknown");
  const state = [fresh.length && plural(fresh.length, "nouvelle anomalie", "nouvelles anomalies"),
    gone.length && (fresh.length ? plural(gone.length, "résolue", "résolues")
      : plural(gone.length, "anomalie résolue", "anomalies résolues"))].filter(Boolean).join(", ");
  const lines = [`${fresh.length ? ICON[worst] : "✅"} **Homelab : ${state}** · ${stamp}`];
  const section = (title, items, icon) => {
    if (items.length) lines.push("", `**${title}**`, ...listLines(groupUnreachable(items), icon));
  };
  section("Nouveau", fresh);
  section("Résolu", gone, "✅");
  // 20/12 : « Toujours en cours : 7, détail dans le briefing » renvoyait à un message de 08:00.
  if (ongoing.length) lines.push("", "**Toujours en cours**", ...listLines(groupUnreachable(ongoing), undefined, ONGOING_LINES));
  const links = linksLine([...fresh, ...ongoing].map((item) => item.key));
  if (links.length) lines.push("", ...links);
  return lines.join("\n");
}

// Severity, text and start time only: the texts never carry a credential.
export function coderStatus(seen, now, budget = coderBudgetSeen) {
  const anomalies = Object.values(seen).filter((v) => !v.missing).sort((a, b) => RANK[a.sev] - RANK[b.sev])
    .map(({ sev, text, since }) => ({ sev, text, since: new Date(since).toISOString() }));
  const counts = { crit: 0, warn: 0, unknown: 0 };
  for (const { sev } of anomalies) counts[sev] += 1;
  return { generated_at: new Date(now).toISOString(), sources: Object.keys(checks), counts, anomalies,
    coder_budget: budget };
}

// Copie du budget dans la devbox (21/12) : le pré-triage des passes roadmap y saute une passe tant
// que le reste ne couvre pas les jobs de nuit. Montants et date seulement, jamais la clé.
export const DEVBOX_SSH = (process.env.CODER_DEVBOX_SSH ?? "coder@openclaw-devbox:2222");
const DEVBOX_CRED = join(process.env.HOME ?? ".", ".openclaw/credentials/devbox");

export function devboxBudgetArgs(target = DEVBOX_SSH, cred = DEVBOX_CRED) {
  const [, user, host, port] = target.match(/^([a-z_][a-z0-9_-]*)@([A-Za-z0-9.-]+):([0-9]{1,5})$/) ?? [];
  if (!user) return null;
  return ["-p", port, "-i", join(cred, "id_ed25519"), "-o", `UserKnownHostsFile=${join(cred, "known_hosts")}`,
    "-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", `${user}@${host}`,
    "umask 077 && cat > .pass-triage-budget.json.tmp && mv .pass-triage-budget.json.tmp .pass-triage-budget.json"];
}

function pushDevboxBudget(budget, now) {
  const args = budget && existsSync(join(DEVBOX_CRED, "id_ed25519")) ? devboxBudgetArgs() : null;
  if (!args) return;
  // Au mieux : le heartbeat ne dépend jamais de la devbox.
  try {
    execFileSync("ssh", args, { input: JSON.stringify({ ...budget, at: Math.floor(now / 1000) }), timeout: 15_000, stdio: ["pipe", "ignore", "ignore"] });
  } catch {
    // devbox arrêtée ou injoignable : le pré-triage ignore un budget de plus de 3 h.
  }
}

function writeCoderStatus(seen, now) {
  pushDevboxBudget(coderBudgetSeen, now);
  if (!existsSync(dirname(dirname(CODER_STATUS)))) return; // no coder agent on this Gateway
  try {
    mkdirSync(dirname(CODER_STATUS), { recursive: true, mode: 0o700 });
    writeFileSync(`${CODER_STATUS}.tmp`, JSON.stringify(coderStatus(seen, now), null, 1), { mode: 0o600 });
    renameSync(`${CODER_STATUS}.tmp`, CODER_STATUS);
  } catch {
    // Best effort: the heartbeat itself must never fail on the coder copy.
  }
}

async function main() {
  const now = Date.now();
  let prev = {};
  try {
    prev = JSON.parse(readFileSync(STATE, "utf8"));
  } catch {
    // First run or unreadable state: every current anomaly is reported as new.
  }
  const changes = diff(prev, await collect(prev), now);
  console.log(render(changes, now));
  mkdirSync(dirname(STATE), { recursive: true, mode: 0o700 });
  writeFileSync(`${STATE}.tmp`, JSON.stringify({ seen: changes.seen }), { mode: 0o600 });
  renameSync(`${STATE}.tmp`, STATE);
  writeCoderStatus(changes.seen, now);
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) await main();
