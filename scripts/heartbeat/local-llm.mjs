// Synthèses courtes par bonsai, le modèle local gratuit (LiteLLM TrueNAS, alias `bonsai`,
// think: false : ~1 s par réponse). Une seule question sans outil : c'est là que bonsai est
// fiable (sonde du 23/12) ; il ne mène pas de passe d'agent. Toute erreur rend null et
// l'appelant garde son texte déterministe : rien n'est inventé à la place.
import { readFileSync } from "node:fs";
import { CODER_KEY } from "./homelab-health.mjs";

export const LOCAL_LLM_URL = process.env.LOCAL_LLM_URL ?? "http://litellm:4000";
export const LOCAL_LLM_MODEL = process.env.LOCAL_LLM_MODEL ?? "bonsai";
const KEY_FILE = process.env.LOCAL_LLM_KEY_FILE ?? CODER_KEY;

const readKey = () => {
  try {
    return readFileSync(KEY_FILE, "utf8").trim();
  } catch {
    return "";
  }
};

export async function askLocal(prompt, { fetchImpl = fetch, key = readKey(), timeoutMs = 30_000, maxTokens = 160 } = {}) {
  if (!key) return null;
  try {
    const res = await fetchImpl(`${LOCAL_LLM_URL}/v1/chat/completions`, {
      method: "POST",
      headers: { authorization: `Bearer ${key}`, "content-type": "application/json" },
      body: JSON.stringify({ model: LOCAL_LLM_MODEL, temperature: 0, max_tokens: maxTokens,
        messages: [{ role: "user", content: prompt }] }),
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!res.ok) return null;
    const text = (await res.json())?.choices?.[0]?.message?.content?.replace(/\s+/g, " ").trim();
    return text || null;
  } catch {
    return null;
  }
}
