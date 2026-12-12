import assert from "node:assert/strict";
import test from "node:test";
import { evaluate, run, TEAM } from "./check-vercel-team.mjs";

const now = new Date("2026-11-10T12:00:00Z");
const data = (cpu, period = {start:"2026-10-11T00:00:00Z",end:"2026-11-10T00:00:00Z"}) =>
  JSON.stringify({period,services:[{name:"Fluid Active CPU",quantity:cpu,unit:"hours"}]});

test("current 30-day CPU value is classified from real usage, not amount", () => {
  const r = evaluate(data(3), now);
  assert.equal(r.status, "INVESTIGATE");
  assert.equal(r.percentOfQuota, 75);
  assert.equal(r.cpuMeasured, true);
  assert.equal(r.team, TEAM);
});

test("stale, one-day and currency-only exports never report healthy", () => {
  assert.equal(evaluate(data(0.1, {start:"2026-10-01",end:"2026-10-31"}), now).status, "STALE_USAGE");
  assert.equal(evaluate(data(0.1, {start:"2026-11-09",end:"2026-11-10"}), now).status, "WINDOW_UNVERIFIED");
  assert.equal(evaluate(JSON.stringify({period:{start:"2026-10-11",end:"2026-11-10"},services:[{name:"Fluid Active CPU",amount:100,unit:"hours"}]}),now).status,"NOT_MEASURED");
});

test("malformed exports are redacted", () => {
  const r = evaluate('{"token":"secret', now);
  assert.equal(r.status,"NOT_MEASURED");
  assert.doesNotMatch(JSON.stringify(r), /secret/);
});

test("no implicit Vercel command; explicit flags are required", () => {
  assert.equal(run([], {spawn:()=>{throw new Error("should not run");}}),2);
  assert.equal(run(["--live","--input","/tmp/x"]),2);
});

test("CLI errors become NOT_MEASURED, not fake zero CPU", () => {
  let argv;
  const result=run(["--live"], {now,spawn:(_command,args,settings)=>{
    argv=args;
    assert.equal(settings.timeout,20000);
    return {status:1,stdout:'{"token":"secret-raw"}',stderr:"secret-error"};
  }});
  assert.equal(result,2);
  assert.deepEqual(argv,["usage","--scope","albanandrieus-projects","--format","json"]);
});

test("a plan without billing data is reported as such", () => {
  let line;
  const log = console.log; console.log = (text) => { line = text; };
  try {
    run(["--live"], {now, spawn:()=>({status:1,stdout:"",stderr:"Error: Billing cost data is unavailable for 2026-11-01 through 2026-11-11."})});
  } finally { console.log = log; }
  assert.equal(JSON.parse(line).reason, "billing-data-unavailable-on-plan");
});

test("--output writes only the compact report, 0600 in a 0700 directory", () => {
  let dir, file;
  const log = console.log; console.log = () => {};
  try {
    const result = run(["--input", "ignored", "--output", "/private/vercel/latest.json"], {
      read: () => data(1).replace("}]}", ',"secret":"DONT_ECHO"}]}'), now,
      mkdir: (path, settings) => { dir = { path, settings }; },
      write: (path, text, settings) => { file = { path, text, settings }; },
    });
    assert.equal(result, 0);
  } finally { console.log = log; }
  assert.deepEqual(dir, { path: "/private/vercel", settings: { recursive: true, mode: 0o700 } });
  assert.equal(file.settings.mode, 0o600);
  const report = JSON.parse(file.text);
  assert.equal(report.observedAt, now.toISOString());
  assert.equal(report.cpuMeasured, true);
  assert.doesNotMatch(file.text, /DONT_ECHO/);
  assert.equal(run(["--input", "x", "--output"]), 2);
});

test("strict mode fails when Vercel team reaches WATCH", () => {
  const result=run(["--input","ignored","--strict"], {read:()=>data(2.2),now});
  assert.equal(result,1);
});

test("CLI 69 allowances export is measured, not NOT_MEASURED", () => {
  // Forme réelle relevée le 11/12 (valeurs synthétiques).
  const r = evaluate(JSON.stringify({plan:"hobby",period:{from:"2026-11-12T00:00:00Z",to:"2026-12-12T00:00:00Z"},
    context:"team",limitIncrease:null,allowances:[
      {name:"Active CPU",product:"Fluid",metric:"active_cpu",used:1.5,included:4,limit:4,unit:"hours",percentUsed:37.5,period:"30d",overage:"blocked"},
      {name:"Provisioned Memory",product:"Fluid",metric:"memory",used:10,included:360,limit:360,unit:"GB Hrs",percentUsed:2.8,period:"30d",overage:"blocked"}]}));
  assert.equal(r.cpuMeasured, true);
  assert.equal(r.cpuHours, 1.5);
});
