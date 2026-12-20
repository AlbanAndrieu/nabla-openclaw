// Pré-triage sans modèle des passes roadmap (20/12) : le tour d'agent n'est lancé que si
// `pass-triage precheck` répond FIRE, c'est-à-dire si master ou une PR ouverte ont changé
// depuis la dernière passe à vide, ou si celle-ci date de plus de 24 h.
// Lecture seule ; 30 s et 5 appels d'outil au plus (contrat des trigger scripts OpenClaw).
const response = await exec({ command: "/home/coder/bin/pass-triage precheck <repo>" });
const output = String(response.aggregated ?? response.message ?? "");
if (response.status !== "completed" || response.exitCode !== 0) {
  // Un pré-triage en échec ne masque jamais une passe : elle est lancée.
  return { fire: true, message: `Pré-triage en échec (code ${response.exitCode}) : passe lancée.` };
}
const line = output.split("\n").find((l) => l.startsWith("PRECHECK : ")) ?? "PRECHECK : FIRE (sortie illisible)";
return { fire: !line.startsWith("PRECHECK : IDLE"), message: line };
