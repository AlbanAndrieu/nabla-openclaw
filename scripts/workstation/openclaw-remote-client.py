#!/usr/bin/env python3
"""Owner-only remote CLI: private profile, dedicated SSH tunnel; never start a Gateway."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

from openclaw_runtime import ROOT, UNIT, ContractError, detect_host, load_contract, run_text
from private_files import UnsafePath, create_private_file, read_owned

PROFILE = ".openclaw-truenas"
TEMPLATE = "deploy/workstation/remote-client.json"
TOKEN = "OPENCLAW_GATEWAY_TOKEN"
FORWARD = "127.0.0.1:18789:127.0.0.1:18789"


class Blocked(ValueError):
    """Stable reason only, never raw subprocess output."""


def profile(home: Path, *, setup: bool, repo: Path = ROOT) -> Path:
    expected = (repo / TEMPLATE).read_bytes()
    # A reviewed config may not silently change the target or introduce other capabilities.
    if json.loads(expected) != {"gateway": {"mode": "remote", "remote": {
        "url": "ws://127.0.0.1:18789", "token": {
            "source": "env", "provider": "default", "id": TOKEN}}}}:
        raise Blocked("unexpected_remote_template")
    directory = home / PROFILE
    try:
        info = directory.lstat()
    except FileNotFoundError:
        if not setup:
            raise Blocked("remote_profile_missing") from None
        directory.mkdir(mode=0o700)
        info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise Blocked("unsafe_remote_profile_directory")
    target = directory / "openclaw.json"
    try:
        info = target.lstat()
    except FileNotFoundError:
        if not setup:
            raise Blocked("remote_profile_missing") from None
        create_private_file(target, expected)
        info = target.lstat()
    if info.st_mode & 0o077 or read_owned(target, 8192) != expected:
        raise Blocked("remote_profile_diverged")
    return target


def verified_cli(home: Path, repo: Path = ROOT) -> list[str]:
    contract = load_contract(repo)
    install = contract.install(home)
    if any(v != "ok" for v in install.safety().values()):
        raise Blocked("pinned_cli_unverified")
    manifest = json.loads(read_owned(install.manifest, 1024 * 1024))
    if (not isinstance(manifest, dict) or manifest.get("name") != "openclaw"
            or manifest.get("version") != contract.openclaw_version):
        raise Blocked("pinned_cli_version_mismatch")
    return [str(install.node), str(install.entry)]


def local_guard(home: Path, runner=run_text) -> None:
    if detect_host(home, runner) != "workstation":
        raise Blocked("workstation_unverified")
    state = runner(["systemctl", "--user", "show", UNIT, "-p", "ActiveState", "--value"])
    if state not in ("inactive", "failed"):
        raise Blocked("legacy_gateway_not_confirmed_stopped")


def client_environment(target: Path, inherited: dict[str, str]) -> dict[str, str]:
    # Ignore ambient OpenClaw paths, targets, credentials and modes from the old installation.
    # The one operator-supplied Gateway credential passes only to the client subprocess.
    allowed = {"HOME", "USER", "LOGNAME", "PATH", "SHELL", "TERM", "COLORTERM",
               "LANG", "LANGUAGE", "SSH_AUTH_SOCK", "XDG_RUNTIME_DIR"}
    env = {k: v for k, v in inherited.items() if k in allowed or k.startswith("LC_")}
    if not inherited.get(TOKEN):
        raise Blocked("gateway_token_not_provided")
    env[TOKEN] = inherited[TOKEN]
    env.update(OPENCLAW_PROFILE="truenas", OPENCLAW_STATE_DIR=str(target.parent),
               OPENCLAW_CONFIG_PATH=str(target))
    return env


def run_client(action: str, target: Path, cli: list[str], inherited: dict[str, str],
               runner=subprocess.run) -> int:
    if action not in ("health", "tui"):
        raise Blocked("invalid_client_action")
    env = client_environment(target, inherited)
    ssh_env = {k: v for k, v in env.items() if not k.startswith("OPENCLAW_")}
    with tempfile.TemporaryDirectory(prefix="nabla-oc-", dir="/tmp") as directory:
        socket = str(Path(directory) / "control")
        control = ["ssh", "-S", socket, "-o", "BatchMode=yes"]
        start = ["ssh", "-f", "-N", "-T", "-M", "-S", socket,
                 "-o", "ControlPersist=no", "-o", "ExitOnForwardFailure=yes",
                 "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=8",
                 "-o", "Ciphers=-3des-cbc,*-cbc,arcfour*,none",
                 "-o", "KexAlgorithms=-diffie-hellman-group1-sha1,diffie-hellman-group14-sha1,diffie-hellman-group-exchange-sha1",
                 "-o", "MACs=-hmac-md5*,hmac-sha1-96*,umac-64*,none",
                 "-o", "HostKeyAlgorithms=-ssh-dss*,ssh-rsa,ssh-rsa-cert-v01@openssh.com",
                 "-o", "PubkeyAcceptedAlgorithms=-ssh-dss*,ssh-rsa,ssh-rsa-cert-v01@openssh.com",
                 "-o", "BatchMode=yes", "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
                 "-L", FORWARD, "truenas"]
        def quiet(argv: list[str], timeout: int) -> int:
            try:
                return runner(argv, env=ssh_env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=timeout, check=False).returncode
            except (OSError, subprocess.TimeoutExpired):
                return 255
        try:
            if quiet(start, 20) != 0:
                raise Blocked("ssh_tunnel_unverified_or_port_busy")
            if quiet([*control, "-O", "check", "truenas"], 8) != 0:
                raise Blocked("ssh_tunnel_not_owned")
            # No --url override, --local, --deliver, agent fallback or token in argv.
            args = [*cli, "--profile", "truenas", action]
            if action == "tui":
                args += ["--session", "agent:main:workstation-google"]
                return runner(args, env=env, check=False).returncode
            result = runner(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=30, check=False)
            if result.returncode != 0:
                raise Blocked("remote_gateway_health_unverified")
        finally:
            # Close only this uniquely named tunnel (never stop a service or kill a port owner).
            if Path(socket).exists() and quiet([*control, "-O", "exit", "truenas"], 8) != 0:
                raise Blocked("tunnel_cleanup_failed")
        print("REMOTE_GATEWAY_REACHABLE")
        return 0


def main(argv=None, home: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["setup", "health", "tui"])
    args = parser.parse_args(argv)
    home = home or Path.home()
    try:
        if os.geteuid() == 0:
            raise Blocked("sudo_not_allowed")
        local_guard(home)
        target = profile(home, setup=args.action == "setup")
        if args.action == "setup":
            print("REMOTE_PROFILE_READY")
            return 0
        return run_client(args.action, target, verified_cli(home), dict(os.environ))
    except Blocked as exc:
        print("UNVERIFIED: " + str(exc))
    except (OSError, ValueError, ContractError, UnsafePath, subprocess.SubprocessError):
        print("UNVERIFIED: remote_client_preflight_or_execution_failed")
    except KeyboardInterrupt:
        return 130
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
