import assert from "node:assert/strict";
import { test } from "node:test";
import { askLocal } from "./local-llm.mjs";

const reply = (body, ok = true) => async (url, init) => {
  reply.last = { url, body: JSON.parse(init.body), auth: init.headers.authorization };
  return { ok, json: async () => body };
};

test("askLocal : une question à bonsai, réponse ramenée sur une ligne", async () => {
  const text = await askLocal("Résume", { key: "k", fetchImpl: reply({ choices: [{ message: { content: " Deux\n emails. " } }] }) });
  assert.equal(text, "Deux emails.");
  assert.match(reply.last.url, /\/v1\/chat\/completions$/);
  assert.equal(reply.last.body.model, "bonsai");
  assert.equal(reply.last.auth, "Bearer k");
});

test("askLocal : sans clé, HTTP en erreur, réponse vide ou réseau coupé, null", async () => {
  assert.equal(await askLocal("x", { key: "", fetchImpl: reply({}) }), null);
  assert.equal(await askLocal("x", { key: "k", fetchImpl: reply({}, false) }), null);
  assert.equal(await askLocal("x", { key: "k", fetchImpl: reply({ choices: [] }) }), null);
  assert.equal(await askLocal("x", { key: "k", fetchImpl: async () => { throw new Error("ECONNREFUSED"); } }), null);
});
