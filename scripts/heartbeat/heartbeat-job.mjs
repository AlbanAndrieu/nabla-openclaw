// OpenClaw 2026.12 retires agents.defaults.heartbeat: Doctor turns it into an ordinary
// automation job. Prints that job's id once its settings match the reviewed policy.
// Usage: openclaw cron list --all --json | node scripts/heartbeat/heartbeat-job.mjs
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const UNIT_MS = { m: 60_000, h: 3_600_000 };

export function heartbeatJobId(jobs, policy) {
  const want = policy.native_heartbeat;
  const job = jobs.find((j) => j.name === want.job);
  if (!job) throw new Error(`heartbeat_job=missing ${want.job}`);
  const s = want.required_settings;
  const [, count, unit] = s.every.match(/^(\d+)([mh])$/);
  const hours = job.activeHours ?? {};
  const got = {
    agentId: job.agentId,
    every: job.schedule?.kind === "every" && job.schedule.everyMs === count * UNIT_MS[unit] ? s.every : job.schedule,
    model: job.payload?.model,
    lightContext: job.payload?.lightContext,
    isolatedSession: job.sessionTarget === "isolated",
    target: job.delivery?.target,
    activeHours: { start: hours.start, end: hours.end, timezone: hours.timezone },
  };
  // apply-truenas.sh réécrit le modèle à chaque passage : il n'est pas une dérive bloquante.
  const drift = Object.keys(s).filter((k) => k !== "model" && JSON.stringify(got[k]) !== JSON.stringify(s[k]));
  if (drift.length) throw new Error(`heartbeat_job=drift ${drift.join(",")}`);
  return job.id;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const policy = JSON.parse(readFileSync(new URL("../../policies/heartbeat-restoration.policy.json", import.meta.url)));
  try {
    console.log(heartbeatJobId(JSON.parse(readFileSync(0)).jobs, policy));
  } catch (error) {
    console.error(error.message);
    process.exit(2);
  }
}
