import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { heartbeatJobId } from "./heartbeat-job.mjs";

const policy = JSON.parse(readFileSync(new URL("../../policies/heartbeat-restoration.policy.json", import.meta.url)));

// Shape written by the 2026.12.3 Doctor on a clone of the TrueNAS state (06/12).
const migrated = () => ({
  id: "job-1", name: "heartbeat-main", agentId: "main", sessionTarget: "isolated", idleOnly: true,
  schedule: { kind: "every", everyMs: 3_600_000, anchorMs: 1 },
  activeHours: { start: "07:00", end: "23:00", timezone: "Europe/Paris" },
  payload: { kind: "agentTurn", model: "litellm-main/gpt-4.1", lightContext: true, skipIfScratchEmpty: true },
  delivery: { mode: "announce", target: "owner" },
});

test("the migrated job matches the reviewed settings", () => {
  assert.equal(heartbeatJobId([{ name: "morning-briefing" }, migrated()], policy), "job-1");
});

test("a missing or edited job is refused, naming the drifted settings", () => {
  assert.throws(() => heartbeatJobId([], policy), /heartbeat_job=missing heartbeat-main/);
  const job = migrated();
  job.schedule.everyMs = 1_800_000;
  job.delivery = { mode: "announce", channel: "telegram" };
  job.activeHours.end = "23:30";
  assert.throws(() => heartbeatJobId([job], policy), /heartbeat_job=drift every,target,activeHours$/);
});

test("the model is re-applied by apply-truenas.sh, never a blocking drift", () => {
  const job = migrated();
  job.payload.model = "litellm-main/gpt-4.1-mini";
  assert.equal(heartbeatJobId([job], policy), "job-1");
});
