#!/usr/bin/env python3
"""Explicit user-only install of the canonical pass-triage at a reviewed Git SHA.

Default is a read-only check. No download, sudo, host service or shell profile
mutation; the caller owns the reviewed clean OpenClaw checkout.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = "scripts/coder/devbox-pass-triage.py"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, stderr=subprocess.DEVNULL, timeout=15)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic(path, data, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        tmp = Path(fp.name)
        try:
            os.fchmod(fp.fileno(), mode)
            fp.write(data)
            fp.flush()
            os.fsync(fp.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def install(sha, apply):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("SHA_EXACT_REQUIS")
    origin = git("remote", "get-url", "origin").decode().strip()
    if not re.fullmatch(r"(?:https://github[.]com/|git@github[.]com:|ssh://git@github[.]com/)AlbanAndrieu/nabla-openclaw(?:[.]git)?", origin):
        raise ValueError("ORIGIN_NON_AUTORISE")
    if git("rev-parse", "HEAD").decode().strip() != sha or git("status", "--porcelain=v1", "--untracked-files=all").strip():
        raise ValueError("SOURCE_HEAD_OU_ARBRE_NON_VERIFIE")
    data = git("show", f"{sha}:{SOURCE}")
    target_hash = digest(data)
    home = Path.home().resolve()
    directory = home / ".local/bin"
    if not directory.resolve().is_relative_to(home):
        raise ValueError("DESTINATION_HORS_HOME")
    target = directory / "pass-triage"
    receipt = directory / ".pass-triage-receipt.json"

    def current():
        if target.is_symlink() or receipt.is_symlink():
            raise ValueError("LIEN_SYMBOLIQUE_REFUSE")
        if not target.exists():
            return None
        if not target.is_file() or target.stat().st_uid != os.getuid():
            raise ValueError("DESTINATION_NON_AUTORISEE")
        return digest(target.read_bytes())

    def read_receipt():
        try:
            saved = json.loads(receipt.read_text())
        except (OSError, ValueError):
            return {}
        return saved if isinstance(saved, dict) else {}

    previous = current()
    expected = {"source_sha": sha, "sha256": target_hash}
    if previous == target_hash and os.access(target, os.X_OK) and read_receipt() == expected:
        print(f"PASS pass-triage sha={sha} sha256={target_hash}")
        return 0
    if not apply:
        print(f"NOT_RUN pass-triage non installé à ce SHA: {sha}")
        return 1
    if os.geteuid() == 0:
        raise ValueError("INSTALLATION_SUDO_INTERDITE")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = directory / ".pass-triage-install.lock"
    if lock.is_symlink():
        raise ValueError("LIEN_SYMBOLIQUE_REFUSE")
    with lock.open("a") as fp:
        fcntl.flock(fp, fcntl.LOCK_EX)
        previous = current()
        if previous is not None and previous != target_hash:
            if read_receipt().get("sha256") != previous:
                raise ValueError("EXECUTABLE_EXISTANT_NON_GERE")
        atomic(target, data, 0o755)
        atomic(receipt, json.dumps(expected).encode(), 0o600)
    print(f"PASS pass-triage sha={sha} sha256={target_hash}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-sha", required=True)
    parser.add_argument("--apply", action="store_true", help="explicitly install in ~/.local/bin")
    args = parser.parse_args()
    try:
        return install(args.expected_sha, args.apply)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        # Do not echo raw Git output or origin URLs.
        print("NOT_RUN " + (str(exc) if isinstance(exc, ValueError) else "SOURCE_OU_DESTINATION_INACCESSIBLE"))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
