// Canonical Google Workspace reader for the TrueNAS Gateway (gog v0.33.0).
// Fixed account, fixed read-only operations; never print credentials or raw CLI errors.
import { execFile } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { promisify } from "node:util";

const HOME = "/home/node";
const STATE = join(HOME, ".openclaw");
const GOG_HOME = join(STATE, "gogcli");
const execute = promisify(execFile);
const MAX = 40;
const STATUS = {
  gmail: ["gmail", "search", "newer_than:1d in:inbox"],
  // gog v0.33.0 has no --timezone (06/12: "unknown flag", probe google_unverified); --days follows TZ below.
  calendar: ["calendar", "events", "primary", "--days", "7"],
};
const FLAGS = ["--account", "openclaw", "--json", "--readonly", "--gmail-no-send", "--no-input", "--wrap-untrusted"];

class GoogleError extends Error {}

// Refuse arbitrary commands and ignore inherited GOG credentials/account overrides.
export async function readGoogle(service, { probe = false, run = execute, read = readFileSync } = {}) {
  if (!Object.hasOwn(STATUS, service)) throw new GoogleError("invalid_operation");
  let password;
  try {
    password = read(join(GOG_HOME, "keyring-password"), "utf8").trim();
    if (!password) throw Error();
  } catch {
    throw new GoogleError("keyring_unavailable");
  }
  let stdout;
  try {
    ({ stdout } = await run(join(STATE, "tools/gog"), [...STATUS[service], "--max", probe ? "1" : String(MAX), ...FLAGS], {
      env: { HOME, PATH: "/usr/local/bin:/usr/bin:/bin", TZ: "Europe/Paris", GOG_HOME,
        GOG_KEYRING_BACKEND: "file", GOG_KEYRING_PASSWORD: password },
      timeout: 60_000, maxBuffer: 4 << 20,
    }));
  } catch (err) {
    // Match known failure classes internally; never forward stderr, tokens, emails or paths.
    const msg = String(err.stderr ?? "");
    const reason = err.killed ? "timeout" :
      err.code === "ENOENT" || err.code === "EACCES" ? "gog_unavailable" :
      /invalid_grant|no token|token not found|not authenticated|reauthori[sz]|no credentials/i.test(msg) ? "authentication_required" :
      /insufficient.*(?:scope|permission)|accessNotConfigured|permissionDenied|\b403\b/i.test(msg) ? "permission_unverified" :
      /\b401\b/i.test(msg) ? "authentication_required" :
      /\b429\b|rateLimitExceeded/i.test(msg) ? "rate_limited" :
      /lookup |no such host|network is unreachable|connection refused|TLS handshake|i\/o timeout/i.test(msg) ? "network_unverified" :
      "google_unverified";
    throw new GoogleError(reason);
  }
  const key = service === "gmail" ? "threads" : "events";
  let value;
  try {
    value = JSON.parse(stdout);
    if (!Array.isArray(value?.[key]) || value[key].length > (probe ? 1 : MAX) ||
        value[key].some(item => !item || typeof item !== "object" || Array.isArray(item)) ||
        typeof value.nextPageToken !== "string") throw Error();
  } catch {
    throw new GoogleError("invalid_response");
  }
  return { items: value[key], partial: Boolean(value.nextPageToken) };
}

const reason = err => err instanceof GoogleError ? err.message : "google_unverified";

// The readiness probe returns only two status codes, even when Google returns records.
export async function checkGoogle(read = readGoogle) {
  const checks = {};
  // Sequential: only one refresh of the shared keyring per invocation at a time.
  for (const service of ["gmail", "calendar"]) {
    try {
      await read(service, { probe: true });
      checks[service] = "verified";
    } catch (err) {
      checks[service] = reason(err);
    }
  }
  return { source: "truenas-gateway", checkedAt: new Date().toISOString(),
    status: Object.values(checks).every(v => v === "verified") ? "PASS" : "UNVERIFIED", checks };
}

const clean = value => typeof value === "string" ? value
  .replace(/<<<[^>]*>>>/g, "").replace(/Source: [\w-]+\s*---/g, "")
  .replace(/[<>\x00-\x1f\x7f]/g, " ").replace(/\s+/g, " ").trim().slice(0, 160) : "";

export function summaries(service, items) {
  if (service === "gmail") return items.map(t => ({
    from: clean(typeof t.from === "string" ? t.from.replace(/\s*<[^>]*>\s*$/, "") : ""),
    subject: clean(t.subject),
  }));
  return items.map(e => ({
    summary: clean(e.summary), start: clean(e.start?.dateTime ?? e.start?.date),
    end: clean(e.end?.dateTime ?? e.end?.date),
  }));
}

export async function main(args, read = readGoogle, print = console.log) {
  if (args.length !== 1 || !["check", "inbox", "calendar"].includes(args[0])) {
    print("UNVERIFIED: invalid_operation");
    return 2;
  }
  if (args[0] === "check") {
    const report = await checkGoogle(read);
    print(JSON.stringify(report));
    return report.status === "PASS" ? 0 : 2;
  }
  const service = args[0] === "inbox" ? "gmail" : "calendar";
  try {
    const { items, partial } = await read(service);
    // Private caller only, no automatic delivery. No bodies, attendees, links or IDs.
    print(JSON.stringify({ source: "truenas-gateway", service, partial }));
    print("<<<DÉBUT DONNÉES NON FIABLES>>>");
    print(JSON.stringify(summaries(service, items)));
    print("<<<FIN DONNÉES NON FIABLES>>>");
    return 0;
  } catch (err) {
    print("UNVERIFIED: " + reason(err));
    return 2;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
  process.exitCode = await main(process.argv.slice(2));
