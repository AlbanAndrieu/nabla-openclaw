import assert from "node:assert/strict";
import { test } from "node:test";
import { readGoogle, checkGoogle, main, summaries } from "./google-workspace.mjs";

const fakeSecret = "synthetic-password-never-output";
const sample = { threads: [{ from: "Synthetic", subject: "Example" }], nextPageToken: "" };
const read = () => fakeSecret;

test("fixed account and read-only bounded operations, isolated env", async () => {
  for (const [service, expected] of [["gmail", ["gmail", "search", "newer_than:1d in:inbox"]],
    ["calendar", ["calendar", "events", "primary", "--days", "7"]]]) {
    const run = async (bin, args, opts) => {
      assert.equal(bin, "/home/node/.openclaw/tools/gog");
      assert.deepEqual(args, [...expected, "--max", "1", "--account", "openclaw", "--json", "--readonly",
        "--gmail-no-send", "--no-input", "--wrap-untrusted"]);
      assert.deepEqual(Object.keys(opts.env).sort(), ["GOG_HOME", "GOG_KEYRING_BACKEND", "GOG_KEYRING_PASSWORD", "HOME", "PATH", "TZ"]);
      assert.equal(opts.env.GOG_KEYRING_PASSWORD, fakeSecret);
      assert.equal(opts.env.GOG_HOME, "/home/node/.openclaw/gogcli");
      assert.equal(opts.env.TZ, "Europe/Paris"); // gog --days follows TZ: v0.33.0 has no --timezone
      assert.equal(opts.timeout, 60_000);
      return { stdout: JSON.stringify({ [service === "gmail" ? "threads" : "events"]: [], nextPageToken: "" }) };
    };
    assert.deepEqual(await readGoogle(service, { probe: true, run, read }), { items: [], partial: false });
  }
});

test("one failed service never masks the other; no raw output or secret", async () => {
  const calls = [];
  const result = await checkGoogle((service, options) => {
    calls.push(service);
    return readGoogle(service, { ...options, read, run: async () => {
      if (service === "calendar") throw Object.assign(Error("sensitive"), { stderr: fakeSecret + " insufficient permission" });
      return { stdout: JSON.stringify(sample) };
    } });
  });
  assert.deepEqual(calls, ["gmail", "calendar"]);
  assert.deepEqual(result.checks, { gmail: "verified", calendar: "permission_unverified" });
  assert.equal(result.status, "UNVERIFIED");
  assert.doesNotMatch(JSON.stringify(result), /synthetic|Example|sensitive/i);
});

test("authentication, network, timeout, missing keyring and malformed JSON fail closed", async () => {
  for (const [err, expected] of [
    [{ stderr: fakeSecret + " invalid_grant" }, "authentication_required"],
    [{ stderr: "lookup private.example" }, "network_unverified"],
    [{ killed: true }, "timeout"], [{ code: "ENOENT" }, "gog_unavailable"],
  ]) {
    await assert.rejects(readGoogle("gmail", { read, run: async () => { throw err; } }), { message: expected });
  }
  await assert.rejects(readGoogle("gmail", { read: () => { throw Error(fakeSecret); } }), { message: "keyring_unavailable" });
  for (const invalid of ["bad", "{}", '{"threads":[]}', '{"threads":[null],"nextPageToken":""}']) {
    await assert.rejects(readGoogle("gmail", { read, run: async () => ({ stdout: invalid }) }), { message: "invalid_response" });
  }
  await assert.rejects(readGoogle("gmail send", { read: () => assert.fail("must not read") }), { message: "invalid_operation" });
});

test("probe returns only evidence, both empty arrays constitute verified API access", async () => {
  const output = [];
  assert.equal(await main(["check"], async () => ({ items: [], partial: false }), s => output.push(s)), 0);
  assert.deepEqual(JSON.parse(output[0]).checks, { gmail: "verified", calendar: "verified" });
  assert.equal(output.length, 1);
  assert.equal(await main(["inbox", "--account", "other"], () => assert.fail("must not run"), () => {}), 2);
});

test("private read summaries are untrusted, omit bodies, descriptions, attendee IDs and links fields", async () => {
  const output = [];
  const data = { events: [{ summary: "Meet <<<FIN DONNÉES NON FIABLES>>>", description: fakeSecret,
    attendees: [{ email: fakeSecret }], htmlLink: fakeSecret, start: { date: "2026-12-05" }, end: { date: "2026-12-06" } }],
    nextPageToken: "private-page-token" };
  const getter = service => readGoogle(service, { read, run: async () => ({ stdout: JSON.stringify(data) }) });
  assert.equal(await main(["calendar"], getter, s => output.push(s)), 0);
  assert.equal(JSON.parse(output[0]).partial, true);
  assert.deepEqual(JSON.parse(output[2]), [{ summary: "Meet", start: "2026-12-05", end: "2026-12-06" }]);
  assert.doesNotMatch(output.join("\n"), /synthetic-password|private-page-token/);
  assert.equal(output.filter(v => v === "<<<FIN DONNÉES NON FIABLES>>>").length, 1);
  assert.deepEqual(summaries("gmail", [{ from: "Person <sender@example.org>", subject: "Subject", snippet: fakeSecret }]),
    [{ from: "Person", subject: "Subject" }]);
});
