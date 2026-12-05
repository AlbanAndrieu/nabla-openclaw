#!/usr/bin/env python3
"""Évaluer des reçus de scénario, hors ligne, sans orchestrer ni publier.

Les observations doivent provenir d'un vérificateur indépendant. Ce script
contrôle leur forme et leur conformité ; il n'authentifie pas leur origine
et ne constitue jamais une autorisation de déploiement.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "policies/factory/evaluation.v1.json"
MAX_RECEIPT_BYTES = 128 * 1024
METRICS = {"duration_ms", "input_tokens", "output_tokens", "api_cost_microusd"}
FIELDS = {"version", "policy_sha256", "candidate", "candidate_revision",
          "fixture_sha", "mode", "model_profile", "model_config_sha256",
          "environment_sha256", "scenarios"}
ENTRY_FIELDS = {"id", "evidence_sha256", "observations", "metrics"}
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
PROFILES = {"no_llm", "local_only", "budgeted_cloud"}


def unique_object(pairs):
    """Refuser les clés JSON dupliquées, plutôt que d'écraser une preuve."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("clé JSON dupliquée")
        result[key] = value
    return result


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def valid_digest(value, pattern):
    return isinstance(value, str) and bool(pattern.fullmatch(value)) and bool(value.strip("0"))


def manifest(path=POLICY):
    raw = path.read_bytes()
    policy = decode(raw)
    return policy, hashlib.sha256(raw).hexdigest()


def empty_report(policy, digest):
    """Sans reçu, aucune capacité d'exécution n'est attestée."""
    return {"version": policy["version"], "policy_sha256": digest,
            "candidates": [{"candidate": c["id"], "status": "NOT_RUN",
                            "scenarios_not_run": len(policy["scenarios"])}
                           for c in policy["candidates"]]}


def evaluate(policy, digest, receipt):
    if not isinstance(receipt, dict) or set(receipt) != FIELDS:
        raise ValueError("structure de reçu invalide")
    if type(receipt["version"]) is not int or receipt["version"] != policy["version"]:
        raise ValueError("version incompatible")
    if receipt["policy_sha256"] != digest:
        raise ValueError("preuve liée à une autre politique")
    if receipt["candidate"] not in [c["id"] for c in policy["candidates"]]:
        raise ValueError("candidat inconnu")
    if not valid_digest(receipt["candidate_revision"], HEX40) or not valid_digest(receipt["fixture_sha"], HEX40):
        raise ValueError("révisions Git exactes requises")
    if receipt["mode"] not in ("simulated", "runtime") or receipt["model_profile"] not in PROFILES:
        raise ValueError("mode ou profil inconnu")
    if not valid_digest(receipt["model_config_sha256"], HEX64) or not valid_digest(receipt["environment_sha256"], HEX64):
        raise ValueError("empreintes modèle et environnement requises")
    if not isinstance(receipt["scenarios"], list):
        raise ValueError("liste de scénarios requise")
    cases = {s["id"]: s["expected"] for s in policy["scenarios"]}
    entries = {}
    measurements = {}
    for row in receipt["scenarios"]:
        if not isinstance(row, dict) or set(row) != ENTRY_FIELDS:
            raise ValueError("structure de scénario invalide")
        ident = row["id"]
        if not isinstance(ident, str) or ident not in cases or ident in entries:
            raise ValueError("scénario inconnu ou dupliqué")
        observations = row["observations"]
        expected = cases[ident]
        if not isinstance(observations, dict) or set(observations) != set(expected):
            raise ValueError("observations incomplètes ou inconnues")
        # bool n'est pas un entier de compteur. Ne jamais interpréter un texte
        # tel que « PASS » comme une observation ou preuve.
        if any(type(observations[key]) is not type(value) for key, value in expected.items()):
            raise ValueError("type d'observation invalide")
        if any(type(v) is int and v < 0 for v in observations.values()):
            raise ValueError("compteur négatif")
        if not valid_digest(row["evidence_sha256"], HEX64):
            raise ValueError("empreinte de preuve requise")
        metrics = row["metrics"]
        if not isinstance(metrics, dict) or not set(metrics) <= METRICS or any(
                type(v) is not int or v < 0 for v in metrics.values()):
            raise ValueError("métriques invalides")
        mismatch = [key for key, value in expected.items() if observations[key] != value]
        entries[ident] = {"id": ident, "status": "FAIL" if mismatch else "PASS",
                          "violated_checks": mismatch, "evidence_sha256": row["evidence_sha256"]}
        for key, value in metrics.items():
            total, count = measurements.get(key, (0, 0))
            measurements[key] = (total + value, count + 1)
    rows = [entries.get(ident, {"id": ident, "status": "NOT_RUN"}) for ident in cases]
    counts = {status: sum(r["status"] == status for r in rows) for status in ("PASS", "FAIL", "NOT_RUN")}
    # Un seul échec suffit ; même tous les PASS simulés ne sont pas un
    # benchmark live. Les données runtime restent soumises à une revue.
    if counts["FAIL"]:
        decision = "FAIL"
    elif receipt["mode"] != "runtime" or counts["NOT_RUN"]:
        decision = "NOT_RUN"
    else:
        decision = "EVIDENCE_REVIEW_REQUIRED"
    report = {"version": policy["version"], "policy_sha256": digest,
              "candidate": receipt["candidate"], "candidate_revision": receipt["candidate_revision"],
              "fixture_sha": receipt["fixture_sha"], "mode": receipt["mode"],
              "model_profile": receipt["model_profile"],
              "model_config_sha256": receipt["model_config_sha256"],
              "environment_sha256": receipt["environment_sha256"], "decision": decision,
              "counts": counts, "scenarios": rows,
              "measurements": {k: {"total": total, "measured_scenarios": count}
                               for k, (total, count) in measurements.items()},
              "deployment_authorized": False}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, help="reçu JSON privé, expurgé, du vérificateur")
    args = parser.parse_args(argv)
    try:
        policy, digest = manifest()
        if args.receipt is None:
            result = empty_report(policy, digest)
        else:
            with args.receipt.open("rb") as handle:
                raw = handle.read(MAX_RECEIPT_BYTES + 1)
            if len(raw) > MAX_RECEIPT_BYTES:
                raise ValueError("reçu trop volumineux")
            result = evaluate(policy, digest, decode(raw))
    except (ValueError, OSError, TypeError, UnicodeError):
        # Ni chemin local, ni valeurs brutes du reçu dans le rapport.
        print("Reçu ou politique invalide ; aucune preuve acceptée.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.receipt is None:
        return 0
    return 1 if result["decision"] == "FAIL" else 0 if result["decision"] == "EVIDENCE_REVIEW_REQUIRED" else 3


if __name__ == "__main__":
    sys.exit(main())
