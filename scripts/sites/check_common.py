#!/usr/bin/env python3
"""Compare des clones de site à la source commune policies/sites/common.json.

  check_common.py CLONE [CLONE...]        écarts ; sortie 1 s'il y en a
  check_common.py --export CLONE CLONE    réécrit la référence : ce que les clones partagent

Lecture seule sur les clones. Libellé (`name`) et `exclude` restent propres à chaque site.
PyYAML est requis : `/usr/bin/python3`, ou `uv run --with pyyaml python`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tomllib
from pathlib import Path

REFERENCE = Path(__file__).resolve().parents[2] / "policies/sites/common.json"
FREE_KEYS = {"id", "name", "exclude"}


def hooks_of(config: dict) -> dict[str, dict]:
    hooks = {}
    for repo in config["repos"]:
        source = repo["repo"].removeprefix("https://github.com/").removesuffix(".git")
        for hook in repo["hooks"]:
            fields = {key: value for key, value in hook.items() if key not in FREE_KEYS}
            hooks[f"{source}#{hook['id']}"] = {"rev": repo["rev"], **fields} if "rev" in repo else fields
    return hooks


def hook_drift(common: dict[str, dict], actual: dict[str, dict]) -> list[str]:
    drift = []
    for key, expected in common.items():
        if key not in actual:
            drift.append(f"hook absent : {key}")
        elif actual[key] != expected:
            fields = sorted(k for k in expected.keys() | actual[key].keys() if expected.get(k) != actual[key].get(k))
            drift.append(f"hook différent : {key} ({', '.join(fields)})")
    return drift


def allowlist_drift(common: dict[str, list[str]], policy: str) -> list[str]:
    first = (tomllib.loads(policy).get("allowlists") or [{}])[0]
    return [f"Betterleaks : liste commune `{key}` différente" for key in common if first.get(key) != common[key]]


def load_hooks(root: Path) -> dict[str, dict]:
    import yaml  # ici seulement : les tests hermétiques n'en ont pas besoin

    return hooks_of(yaml.safe_load((root / ".pre-commit-config.yaml").read_text(encoding="utf-8")))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "absent"


def drift_of(common: dict, root: Path) -> list[str]:
    return [
        *hook_drift(common["hooks"], load_hooks(root)),
        *allowlist_drift(common["betterleaks"], (root / ".betterleaks.toml").read_text(encoding="utf-8")),
        *(f"fichier différent : {path}" for path, sha in common["files"].items() if digest(root / path) != sha),
    ]


def export(common: dict, roots: list[Path]) -> dict:
    first, *others = [load_hooks(root) for root in roots]
    policy = tomllib.loads((roots[0] / ".betterleaks.toml").read_text(encoding="utf-8"))["allowlists"][0]
    return {
        "hooks": {key: first[key] for key in sorted(first) if all(other.get(key) == first[key] for other in others)},
        "betterleaks": {key: policy[key] for key in ("paths", "regexes")},
        "files": {path: digest(roots[0] / path) for path in common["files"]},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export", action="store_true")
    parser.add_argument("clones", nargs="+", type=Path)
    args = parser.parse_args()
    common = json.loads(REFERENCE.read_text(encoding="utf-8"))
    if args.export:
        if len(args.clones) < 2:
            parser.error("--export demande au moins deux clones")
        common = export(common, args.clones)
        REFERENCE.write_text(json.dumps(common, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    failed = False
    for root in args.clones:
        drift = drift_of(common, root)
        failed |= bool(drift)
        print(f"{'❌' if drift else '✅'} {root.name} : {len(drift)} écart(s), {len(common['hooks'])} hooks communs")
        for line in drift:
            print(f"   {line}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
