#!/usr/bin/env python3
"""Synchronize only the declared Gateway image; never deploy or attest it."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = "deploy/truenas/compose.yml"
CONTRACT = "deploy/truenas/target-contract.json"
IMAGE = re.compile(r"^    image: (ghcr\.io/openclaw/openclaw:[0-9]+\.[0-9]+\.[0-9]+)@(sha256:[0-9a-f]{64})$", re.M)


def sync(root=ROOT, check=False):
    matches = IMAGE.findall((root / COMPOSE).read_text(encoding="utf-8"))
    if len(matches) != 1:
        raise ValueError("Expected exactly one versioned and digest-pinned official Gateway image")
    image, digest = matches[0]
    path = root / CONTRACT
    contract = json.loads(path.read_text(encoding="utf-8"))
    target = contract["target"]
    if (target["image"], target["image_digest"]) == (image, digest):
        return True
    if check:
        return False
    target["image"] = image
    target["image_digest"] = digest
    # A previous image's attestation is not evidence for the new digest.
    target["image_provenance"] = "ghcr_official_digest_pinned_unverified"
    path.write_text(json.dumps(contract, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    raise SystemExit(0 if sync(check=args.check) else 1)
