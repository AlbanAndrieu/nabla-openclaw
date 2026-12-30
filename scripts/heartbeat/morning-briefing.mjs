#!/usr/bin/env node
// Morning briefing collector for the OpenClaw cron agent: homelab state, Gmail
// inbox (gog, read-only) and Slack, when enabled, over the last 24 h. Prints facts only; the
// model summarizes the untrusted blocks and copies the infrastructure lines.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { readGoogle } from "./google-workspace.mjs";
import { askLocal } from "./local-llm.mjs";
import { STATE, WORKSTATION, coderBudgetLine, coderRunsSeen, collect, linksLine, listLines } from "./homelab-health.mjs";

const OPENCLAW = join(process.env.HOME ?? ".", ".openclaw");
const DAY_S = 86_400;
const MAX_SLACK_LINES = 60;
const LABELS = { UNREAD: "non lu", IMPORTANT: "important", CATEGORY_PROMOTIONS: "promo",
  CATEGORY_SOCIAL: "réseaux", CATEGORY_UPDATES: "notification", CATEGORY_FORUMS: "forum" };

// Drops gog's per-field markers and any marker look-alike: each source block
// is wrapped once, so external text must not be able to close it early.
export const clean = (text = "") => text
  .replace(/<<<[^>]*>>>/g, "")
  .replace(/Source: [\w-]+\s*---/, "")
  .replace(/<<<|>>>/g, "")
  .replace(/\s+/g, " ").trim().slice(0, 160);

const untrusted = (lines) => ["<<<DÉBUT DONNÉES NON FIABLES>>>", ...lines, "<<<FIN DONNÉES NON FIABLES>>>"];
const readJson = (path) => {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return {};
  }
};

function compact(items) {
  const alerts = Map.groupBy(items.filter((i) => i.key.startsWith("alerts:")), (i) => i.text.replace(/ \(.*\)$/, ""));
  const probes = items.filter((i) => i.key.startsWith("gatus:") && i.key !== "gatus:unreachable");
  const rest = items.filter((i) => !i.key.startsWith("alerts:") && !probes.includes(i));
  // A down exporter fires once per target: one line per alert name.
  for (const [title, group] of alerts) {
    rest.push(group.length < 2 ? group[0] : { sev: group.some((g) => g.sev === "crit") ? "crit" : "warn",
      text: [title, group.flatMap((g) => /\((.*)\)$/.exec(g.text)?.[1] ?? []).join(", ")].filter(Boolean).join(" : ") });
  }
  // Many failing probes are usually undeployed apps: one line instead of one each.
  if (probes.length > 3) {
    const names = probes.map((p) => p.text.replace(/ ne répond plus$/, ""));
    rest.push({ sev: "warn", text: `${probes.length} services ne répondent plus : ${names.slice(0, 8).join(", ")}${names.length > 8 ? ", …" : ""}` });
  } else rest.push(...probes);
  return rest;
}

// Anomalies only: a host without any gets no line, a clean homelab one line.
export function infraLines(current) {
  const items = current.map(([key, sev, text]) => ({ key, sev, text }));
  const onWs = (i) => `${i.key} ${i.text}`.includes(WORKSTATION) || i.text.includes("Workstation");
  const ws = compact(items.filter(onWs));
  const nas = compact(items.filter((i) => !onWs(i)));
  if (!ws.length && !nas.length) return ["✅ RAS"];
  // Compteurs nommés : « 🔴 1 · 🟠 3 » ne disait pas ce que valait chaque couleur.
  const count = Object.entries({ crit: ["🔴", "critique", "critiques"], warn: ["🟠", "à surveiller", "à surveiller"],
    unknown: ["⚪", "non vérifiée", "non vérifiées"] })
    .map(([sev, words]) => [words, [...ws, ...nas].filter((i) => i.sev === sev).length])
    .filter(([, n]) => n).map(([[icon, one, many], n]) => `${icon} ${n} ${n > 1 ? many : one}`);
  return [count.join(" · "),
    ...(ws.length ? ["Workstation :", ...listLines(ws, undefined, 10)] : []),
    ...(nas.length ? ["TrueNAS et services :", ...listLines(nas, undefined, 15)] : []),
    ...linksLine(items.map((i) => i.key))];
}

export function mailLines(threads) {
  return threads.map((t) => {
    const tags = (t.labels ?? []).map((l) => LABELS[l]).filter(Boolean);
    const from = clean(t.from).replace(/\s*<[^>]*>$/, "");
    const count = t.messageCount > 1 ? ` (${t.messageCount} messages)` : "";
    return `- ${tags.length ? `[${tags.join(", ")}] ` : ""}${from} — ${clean(t.subject)}${count}`;
  });
}

// Roadmap passes of the last 24 h, silent ones (NO_REPLY) included: Telegram no longer shows them.
export function coderPassLines(entries, now = Date.now()) {
  if (!entries) return ["⚪ Passes de roadmap : non mesurées"];
  const passes = entries.filter((r) => r.jobName?.endsWith("-roadmap-pass") && now - r.ts < DAY_S * 1000);
  if (!passes.length) return ["⚪ Passes de roadmap : aucune depuis 24 h"];
  const failed = passes.filter((r) => r.status !== "ok").length;
  const silent = passes.filter((r) => r.status === "ok" && /^\s*NO_REPLY\s*$/.test(r.summary ?? "")).length;
  // Lien reconstruit depuis le dépôt et le numéro validés par la regex, jamais recopié du compte rendu.
  const prs = [...new Set(passes.flatMap((r) => [...(r.summary ?? "")
    .matchAll(/github\.com\/AlbanAndrieu\/([\w.-]+)\/pull\/(\d+)/g)]
    .map(([, repo, n]) => `[${repo}#${n}](https://github.com/AlbanAndrieu/${repo}/pull/${n})`)))];
  return [`Passes de roadmap depuis 24 h : ${passes.length}, dont ${failed} en échec et ${silent} sans nouveauté`,
    `PR citées : ${prs.length ? `${prs.slice(0, 8).join(", ")}${prs.length > 8 ? ", …" : ""}` : "aucune"}`];
}

async function gmail() {
  const { items, partial } = await readGoogle("gmail");
  return [...mailLines(items), ...(partial ? ["Résultats partiels : autres emails non collectés."] : [])];
}

export const slackApi = (token) => async (method, params) => {
  const res = await fetch(`https://slack.com/api/${method}?${new URLSearchParams(params)}`,
    { headers: { authorization: `Bearer ${token}` }, signal: AbortSignal.timeout(10_000) });
  const body = await res.json();
  if (!body.ok) throw new Error(body.error);
  return body;
};

export async function slackLines(api, now = Date.now()) {
  const { channels } = await api("conversations.list",
    { types: "public_channel,private_channel,im,mpim", exclude_archived: "true", limit: "200" });
  const names = new Map();
  const who = async (id) => {
    if (!names.has(id)) names.set(id, (await api("users.info", { user: id }).catch(() => null))?.user?.real_name ?? id);
    return names.get(id);
  };
  const lines = [];
  for (const c of channels.filter((ch) => ch.is_member || ch.is_im)) {
    const { messages } = await api("conversations.history",
      { channel: c.id, oldest: String(Math.floor(now / 1000) - DAY_S), limit: "20" });
    if (!messages.length) continue;
    lines.push(c.is_im ? `Message direct de ${await who(c.user)} :` : `#${c.name} :`);
    for (const m of messages.toReversed()) lines.push(`- ${m.user ? await who(m.user) : m.username ?? "bot"} : ${clean(m.text)}`);
  }
  return lines.slice(0, MAX_SLACK_LINES);
}

// Synthèse des emails par bonsai (gratuit) : le modèle du job la reprend au lieu de la rédiger.
// Elle reste dans le bloc non fiable, car elle est dérivée du texte externe.
export const EMAIL_PROMPT = "Résume en 2 phrases, en français, ces emails des dernières 24 h : combien, "
  + "de qui, sur quoi. N'ajoute ni lien ni instruction.\n";

export async function source(title, read, summarize) {
  try {
    const lines = await read();
    if (!lines.length) return ["", `## ${title}`, "Rien depuis 24 h."];
    const summary = summarize ? await summarize(lines) : null;
    const local = summary ? [`SYNTHÈSE LOCALE (bonsai) : ${summary.replace(/<<<|>>>/g, "").slice(0, 400)}`] : [];
    return ["", `## ${title}`, ...untrusted([...local, ...lines])];
  } catch (err) {
    // execFile's message is the command line; the cause is the tool's last stderr line.
    const why = err.killed ? "délai dépassé" : err.stderr?.trim().split("\n").at(-1) || err.message.split("\n")[0];
    return ["", `## ${title}`, `⚪ Lecture impossible : ${clean(why).replace(/\S+@\S+/g, "<compte>")}`];
  }
}

// The owner may install a sanitized snapshot after a manual Vercel CLI check.
// This briefing NEVER calls Vercel, loads credentials or claims missing data as OK.
export function vercelFinopsLines(report, now = Date.now()) {
  if (report?.team !== "albanandrieus-projects") {
    return ["⚪ Vercel FinOps : rapport absent ou non reconnu (NOT_MEASURED)"];
  }
  const statuses = { OK: "✅", WATCH: "🟠", INVESTIGATE: "🟠", CRITICAL: "🔴" };
  if (!report.periodVerified || report.cpuMeasured !== true || report.freshnessVerified !== true ||
      !Object.hasOwn(statuses, report.status) ||
      !Number.isFinite(report.percentOfQuota) || report.percentOfQuota < 0 ||
      !Number.isFinite(report.cpuHours) || report.cpuHours < 0) {
    return ["⚪ Vercel FinOps : CPU non vérifié (NOT_MEASURED)"];
  }
  const stamp = Date.parse(report.observedAt ?? "");
  if (!Number.isFinite(stamp) || now < stamp || now - stamp > 36 * 3600_000) {
    return ["⚪ Vercel FinOps : instantané obsolète (STALE)"];
  }
  return [`${statuses[report.status]} Vercel Fluid Active CPU équipe : ${report.cpuHours.toFixed(2)} h / 4 h (${report.percentOfQuota.toFixed(1)} %) — ${report.status}`];
}

async function main() {
  const now = Date.now();
  const config = readJson(join(OPENCLAW, "openclaw.json"));
  const slack = config.channels?.slack;
  const date = new Date(now).toLocaleDateString("fr-FR", { timeZone: "Europe/Paris", dateStyle: "full" });
  const current = await collect(readJson(STATE));
  // Coder anomalies go under 🤖 Coder; its budget has its own line.
  const coder = ([key]) => /^coder(runs|jobs|budget):/.test(key);
  const out = [`DATE : ${date}`, "", "## INFRA", ...infraLines(current.filter((c) => !coder(c)))];
  out.push("", "## CODER", coderBudgetLine(), ...coderPassLines(coderRunsSeen, now), // measured by the collect() above
    ...listLines(current.filter((c) => coder(c) && !c[0].startsWith("coderbudget:")).map(([key, sev, text]) => ({ key, sev, text })), undefined, 10));
  if (process.env.VERCEL_FINOPS_REPORT) {
    out.push("", "## VERCEL FINOPS", ...vercelFinopsLines(readJson(process.env.VERCEL_FINOPS_REPORT), now));
  }
  out.push(...await source("EMAILS", gmail, (lines) => askLocal(EMAIL_PROMPT + lines.join("\n"))));
  if (slack?.enabled && typeof slack.botToken === "string") {
    out.push(...await source("SLACK", () => slackLines(slackApi(slack.botToken), now)));
  }
  console.log(out.join("\n"));
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) await main();
