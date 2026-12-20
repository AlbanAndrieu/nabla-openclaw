// Script de condition des passes roadmap : seul IDLE retient la passe, tout doute la lance.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const source = readFileSync(new URL("../policies/cron/roadmap-pass.trigger.js", import.meta.url), "utf8")
  .replaceAll("<repo>", "nabla-compose");
const AsyncFunction = (async () => {}).constructor;

async function evaluate(response) {
  const calls = [];
  const result = await new AsyncFunction("exec", source)(async (args) => (calls.push(args), response));
  return { result, calls };
}

test("IDLE retient la passe sans appeler le modèle", async () => {
  const { result, calls } = await evaluate({ status: "completed", exitCode: 0, aggregated: "PRECHECK : IDLE (rien n'a changé)\n" });
  assert.equal(result.fire, false);
  assert.deepEqual(calls, [{ command: "/home/coder/bin/pass-triage precheck nabla-compose" }]);
});

test("FIRE, sortie illisible ou échec lancent la passe", async () => {
  for (const response of [
    { status: "completed", exitCode: 0, aggregated: "PRECHECK : FIRE (master modifié)" },
    { status: "completed", exitCode: 0, aggregated: "Traceback" },
    { status: "completed", exitCode: 2, aggregated: "" },
    { status: "failed", exitCode: null, message: "timeout" },
  ]) {
    assert.equal((await evaluate(response)).result.fire, true, JSON.stringify(response));
  }
});
