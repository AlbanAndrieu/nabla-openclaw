"""Extension pass-triage v1 de nabla-site-bababou : faits de roadmap, rien d'autre.

Copie de référence revue dans nabla-openclaw. Le moteur n'exécute que les octets
commités de `scripts/agent_plugins/bababou_roadmap.py` dans nabla-site-bababou,
dont l'empreinte SHA-256 est épinglée dans PLUGINS (devbox-pass-triage.py) :
toute modification ici change l'empreinte et exige une nouvelle revue.

Contrat : JSON sur stdin, JSON sur stdout, aucun fichier, réseau ni sous-processus.
L'extension ne décide ni de la priorité des portes, ni de l'icône, ni du silence :
ces règles restent dans le moteur (PT-01, roadmap BB-10).
"""
import json
import re
import sys

SOURCE = "docs/roadmap.md"
ROW = re.compile(r"^\| \*\*(BB-\d\d)\*\* \|")
ORDER = re.compile(r"\bA \(BB-\d\d\)\s*→")
ID = re.compile(r"BB-(\d\d)((?:/\d\d)*)")


def order(lines):
    """Ordre approuvé A → B → E → D → C et chantiers « puis » (NO-GO), lus dans la roadmap."""
    for line in lines:
        if ORDER.search(line):
            head, _, tail = line.partition("puis")
            return [ids(head), ids(tail)]
    return [[], []]


def ids(text):
    found = []
    for number, more in ID.findall(text):
        found += ["BB-" + number] + ["BB-" + n for n in more.split("/")[1:]]
    return found


def candidate(text):
    """Premier chantier dont l'état n'est pas exactement ACCEPTED, avec la ligne de son tableau."""
    lines = text.splitlines()
    queue, late = order(lines)
    rows = {}
    for number, line in enumerate(lines, 1):
        found = ROW.match(line)
        if found:
            cells = line.split("|")
            state = cells[3].replace("**", "").replace("`", "").strip() if len(cells) > 3 else ""
            rows[found[1]] = (number, state)
    # Ordre absent, doublon ou écart avec le tableau : jamais de choix implicite.
    if not queue or len(set(queue + late)) != len(queue + late) or set(queue + late) != set(rows):
        return None
    return next(((i, rows[i][0]) for i in queue if rows[i][1] != "ACCEPTED"), None)


def main():
    request = json.load(sys.stdin)
    fact = {key: request[key] for key in ("schema", "plugin", "repo", "phase", "head", "base")}
    fact.update(status="NOT_RUN", candidates=[], checks=[])
    chosen = candidate(request["sources"].get(SOURCE, ""))
    if chosen:
        ident, line = chosen
        fact["status"] = "PASS"
        if request["phase"] == "collect":
            fact["candidates"] = [{"id": ident, "source": SOURCE, "line": line, "command_id": "inspect-roadmap"}]
        else:
            check = "priority-order" if request["phase"] == "validate" else "roadmap-source"
            fact["checks"] = [{"id": check, "status": "PASS", "source": SOURCE, "line": line}]
    print(json.dumps(fact))


main()
