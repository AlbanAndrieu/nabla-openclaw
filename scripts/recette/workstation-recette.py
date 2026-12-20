#!/usr/bin/env python3
"""Recettes Workstation : lister, vérifier et consigner les fiches `docs/recettes/*.md` des dépôts.

Les passes de la devbox écrivent une fiche par recette qu'elles ne peuvent pas exécuter (LAN, secrets,
YubiKey). L'agent de recette de la Workstation (skill nabla-recette) les exécute depuis les checkouts
locaux et consigne le reçu dans la fiche ; la publication passe par une PR du dépôt, jamais par ce script.

  workstation-recette.py list [--root ~/w]          fiches en attente, dépôt par dépôt (NOT_RUN, FAIL)
  workstation-recette.py check FICHE...             format attendu par pass-triage
  workstation-recette.py receipt FICHE --status ACCEPTED|FAIL|NOT_RUN --sha SHA --evidence TEXTE
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from datetime import date
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / "coder/devbox-pass-triage.py"
_spec = importlib.util.spec_from_file_location("pass_triage", ENGINE)
triage = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(triage)  # format partagé avec le moteur : une seule définition

REPOS = ("nabla-openclaw", "nabla-compose", "fastapi-sample", "nabla-site-alban", "nabla-site-bababou", "nabla-yubikey")
STATUSES = ("ACCEPTED", "FAIL", "NOT_RUN")
# Reçu expurgé : jamais de jeton, clé, mot de passe ou numéro de série dans une fiche publiée.
SECRET_HINT = re.compile(r"(?i)(?:token|password|passwd|secret|api[_-]?key|bearer|serial)\s*[:=]|sk-[A-Za-z0-9]{8,}|gh[pousr]_[A-Za-z0-9]{8,}")


def status_of(text: str) -> str:
    receipt = text.split("\n## Reçu\n", 1)[1] if "\n## Reçu\n" in text else ""
    found = re.search(r"\b(ACCEPTED|FAIL|NOT_RUN)\b", receipt)
    return found.group(1) if found else "NOT_RUN"


def pending(root: Path) -> list[tuple[str, str, str]]:
    rows = []
    for repo in REPOS:
        for fiche in sorted((root / repo / triage.RECETTE_DIR).glob("*.md")):
            state = status_of(fiche.read_text(encoding="utf-8", errors="replace"))
            if state != "ACCEPTED":
                rows.append((repo, str(fiche.relative_to(root / repo)), state))
    return rows


def receipt(path: Path, status: str, sha: str, evidence: str) -> str:
    if status not in STATUSES:
        raise ValueError(f"statut {status} hors de {STATUSES}")
    if not re.fullmatch(r"[0-9a-f]{7,40}", sha):
        raise ValueError("SHA attendu : 7 à 40 caractères hexadécimaux")
    if SECRET_HINT.search(evidence):
        raise ValueError("preuve refusée : elle ressemble à un secret ; ne garder que des statuts et des comptes")
    text = path.read_text(encoding="utf-8")
    errors = triage.recette_errors(str(path), text)
    if errors:
        raise ValueError("; ".join(errors))
    head = text.split("\n## Reçu\n", 1)[0]
    body = f"{status} — {date.today().isoformat()} — SHA `{sha}` — {evidence.strip()}\n"
    path.write_text(f"{head}\n## Reçu\n{body}", encoding="utf-8")
    return body


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="action", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--root", type=Path, default=Path.home() / "w")
    ck = sub.add_parser("check")
    ck.add_argument("fiches", nargs="+", type=Path)
    rc = sub.add_parser("receipt")
    rc.add_argument("fiche", type=Path)
    rc.add_argument("--status", required=True)
    rc.add_argument("--sha", required=True)
    rc.add_argument("--evidence", required=True)
    args = ap.parse_args(argv)
    if args.action == "list":
        rows = pending(args.root)
        for repo, fiche, state in rows:
            print(f"{repo}\t{state}\t{fiche}")
        print(f"RECETTES_EN_ATTENTE={len(rows)}")
        return 0
    if args.action == "check":
        errors = [e for f in args.fiches for e in triage.recette_errors(str(f), f.read_text(encoding="utf-8"))]
        print("\n".join(errors) or "RECETTES_CONFORMES")
        return 1 if errors else 0
    try:
        print(receipt(args.fiche, args.status, args.sha, args.evidence), end="")
    except ValueError as e:
        print(f"REÇU_REFUSÉ : {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
