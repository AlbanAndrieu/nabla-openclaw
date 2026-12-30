#!/usr/bin/env python3
"""Private, source-only daily audit state. No network, upload or target execution.

OpenGrep (pinned, offline) only scans the target as read-only leads for the review.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import unquote
import shutil
import stat
import subprocess
import tempfile
from zoneinfo import ZoneInfo

PIN = "c1c8a8c1471069fb0e188eeaff69b8e8db6564a8"
REPOS = {
    "nabla-compose": ["apps", "scripts", "terraform", "infrastructure"],
    "fastapi-sample": ["nabla", "scripts", "tests"],
    "nabla-site-alban": ["app", "lib", "scripts", "next.config.ts", "vercel.json"],
    "nabla-site-bababou": ["app", "lib", "scripts", "next.config.ts", "vercel.json"],
}
# Reviewed vendored Cloudflare revision. Never execute unpinned validators.
HASHES = {
    "SKILL.md": "5e3e96a1e438d8f35fef0a1e38f02d4f00e2bdf910401b7dfe00e6779c6dac85",
    "RECONNAISSANCE.md": "02ca887aca84de8ae137f1891bd2f0a54f28d3fa6da92a27f54734382b3381a2",
    "HUNTING.md": "71c121decea1322c47c718f6e110f1a892980bb4266bd7ac55ef043a213ade09",
    "ATTACK-CLASSES.md": "3ee4f00c6e8c9dcf6dd02dd5ac2a4ceb322e2085f3e9fbe79cf0c6330bc7ef83",
    "VALIDATION-AND-REPORTING.md": "b892470cb89bb31f33403e050d4bdfbe2cdaef940ade1496fa65e32b2e129449",
    "validate-findings.cjs": "e85f232e36bfac0f866f244da50376692d6b45c690beadcb00608b0e6c8b5283",
    "validate-coverage-ledger.cjs": "2eb280bd2e33c002916f86db9b29f9edfedb6454e5db973c766290465b868ac8",
    "report-schema.json": "6575c9de4a62255699ea052ebf9a49ebfb373a32891bcd89af6f55cc84b35519",
}
FILES = ("architecture.md", "coverage-ledger.json", "findings.json", "REPORT.md",
         "FINDINGS-DETAIL.md", "NEEDS-VALIDATION.md")
MAX = 2 * 1024 * 1024
MAX_UNVERIFIED = 12


# OpenGrep : binaire et règles épinglés par nabla-compose (jamais redéfinis ici).
# Ses résultats sont des indices pour la revue, jamais des findings ; l'import
# DefectDojo des résultats bruts appartient au cron TrueNAS de nabla-compose.
OPENGREP_PINS = "config/security/opengrep-pins.json"
OPENGREP_HOME = Path("/home/coder/.local/opengrep")
OPENGREP_TIMEOUT = 300
OPENGREP_MAX = 64 * 1024 * 1024  # règles et SARIF, bornés en mémoire
MAX_LEADS = 50
LEVELS = {"error": 0, "warning": 1, "note": 2, "none": 3}


class PinMismatch(ValueError):
    """Empreinte du binaire ou des règles OpenGrep différente des pins."""


class MissingFiles(ValueError):
    """Audit files absent at finish; their names (from FILES) are safe to relay."""


class InvalidContent(ValueError):
    """Audit files refused at finish; the reason is a constant of this file, safe to relay."""
REASON = "independent verification and OS-enforced target execution unavailable in coder"


def today():
    return dt.datetime.now(ZoneInfo("Europe/Paris")).date()


def selected(day):
    return tuple(REPOS)[day.toordinal() % len(REPOS)]


def private_dir(path, create=False):
    if create:
        try:
            path.mkdir(mode=0o700)
        except FileExistsError:
            pass
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise ValueError("unsafe private directory")
    return path


def read_file(path, private=True):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(f.fileno())
        if (not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > MAX
                or (private and (s.st_uid != os.getuid() or s.st_mode & 0o077))):
            raise ValueError("unsafe or oversized file")
        data = f.read(MAX + 1)
        if len(data) != s.st_size or os.fstat(f.fileno()).st_mtime_ns != s.st_mtime_ns:
            raise ValueError("file changed")
        return data


def write_json(path, value):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as f:
        json.dump(value, f, indent=2)
        f.write("\n")


def checked_skill(path):
    data = {name: read_file(path / name, private=False) for name in HASHES}
    if any(hashlib.sha256(data[k]).hexdigest() != v for k, v in HASHES.items()):
        raise ValueError("Cloudflare skill pin mismatch")
    return data


def git(target, *args):
    return subprocess.run(["git", "-C", str(target), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, timeout=30).stdout.strip()


def read_bounded(path, limit=OPENGREP_MAX):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("not a regular file")
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError("oversized file")
    return data


def sha256_file(path):
    h = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("not a regular file")
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def netns_available():
    # Docker refuse souvent unshare(CLONE_NEWUSER) ; sinon, repli documenté sans proxy.
    try:
        return subprocess.run(["unshare", "-rn", "true"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def minimise(sarif, target):
    """Projection sans extrait de code : règle, niveau, chemin relatif, ligne ; 50 au plus."""
    base = target.resolve()
    leads = []
    for run in sarif.get("runs") or []:
        for result in run.get("results") or []:
            loc = ((result.get("locations") or [{}])[0] or {}).get("physicalLocation") or {}
            path = Path(unquote(str((loc.get("artifactLocation") or {}).get("uri", ""))
                                .removeprefix("file://")))
            if path.is_absolute():
                try:
                    path = path.relative_to(base)
                except ValueError:
                    continue
            if not path.parts or ".." in path.parts:
                continue
            line = (loc.get("region") or {}).get("startLine")
            level = result.get("level")
            leads.append({"ruleId": str(result.get("ruleId", ""))[:200],
                          "level": level if level in LEVELS else "warning",
                          "path": path.as_posix()[:300],
                          "line": line if isinstance(line, int) and line > 0 else 0})
    leads.sort(key=lambda x: (LEVELS[x["level"]], x["path"], x["line"], x["ruleId"]))
    return len(leads), leads[:MAX_LEADS]


def opengrep(run, compose, target, scopes, home=None):
    """Indices OpenGrep dans le run privé. Jamais bloquant : la revue continue sans eux."""
    result = {"schema": "nabla-opengrep-leads/v1", "status": "OPENGREP_NOT_PROVISIONED",
              "total": 0, "truncated": False, "leads": []}
    try:
        if (git(compose, "remote", "get-url", "origin") != "https://github.com/AlbanAndrieu/nabla-compose.git"
                or git(compose, "status", "--porcelain")):
            raise ValueError("unverified nabla-compose checkout")
        if (compose / OPENGREP_PINS).is_file():
            pins = json.loads(read_file(compose / OPENGREP_PINS, private=False))
            scanner, rules = pins["scanner"], pins["rules"]
            rules_path = Path(rules["path"])
            if (pins.get("schemaVersion") != 1
                    or not re.fullmatch(r"v?[0-9]+(\.[0-9]+){1,3}", scanner["version"])
                    or not all(re.fullmatch(r"[0-9a-f]{64}", h) for h in (scanner["sha256"], rules["sha256"]))
                    or rules_path.is_absolute() or ".." in rules_path.parts):
                raise ValueError("invalid OpenGrep pins")
            binary = (home or OPENGREP_HOME) / scanner["version"] / "opengrep"
            if binary.is_file():
                result.update(scanner_version=scanner["version"], rules_sha256=rules["sha256"])
                if sha256_file(binary) != scanner["sha256"]:
                    raise PinMismatch("binary")
                rules_data = read_bounded(compose / rules_path)
                if hashlib.sha256(rules_data).hexdigest() != rules["sha256"]:
                    raise PinMismatch("rules")
                result.update(scan(run, binary, rules_data, target, scopes))
    except PinMismatch:
        result.update(status="OPENGREP_FAILED", reason="pin_mismatch")
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError, AttributeError):
        # Raison fixe : ni sortie du scanner ni chemin privé.
        result.update(status="OPENGREP_FAILED", reason="scan_failed")
    write_json(run / "opengrep-leads.json", result)
    return {k: result[k] for k in ("status", "reason", "total", "truncated") if k in result}


def scan(run, binary, rules_data, target, scopes):
    network = "netns" if netns_available() else "no-proxy-internal-network"
    with tempfile.TemporaryDirectory(prefix="opengrep-", dir=run) as tmp:
        tmp = Path(tmp)
        # Copie des règles vérifiées : le scanner ne relit pas le fichier du clone.
        (tmp / "rules.yml").write_bytes(rules_data)
        sarif_tmp = tmp / "opengrep.sarif"
        cmd = [str(binary), "scan", "--config", str(tmp / "rules.yml"), "--sarif",
               "--output", str(sarif_tmp), "--no-rewrite-rule-ids", *scopes]
        if network == "netns":
            cmd = ["unshare", "-rn", *cmd]
        # OpenGrep 2.1.0 a retiré `--metrics` : l'option arrêtait chaque scan avant l'analyse (22/12 au 28/12).
        # HOME temporaire, aucune variable de proxy : sans proxy, le réseau Docker
        # internal de la devbox n'a pas de route vers l'extérieur.
        proc = subprocess.run(cmd, cwd=target, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(tmp),
                                   "XDG_CACHE_HOME": str(tmp), "XDG_CONFIG_HOME": str(tmp)},
                              timeout=OPENGREP_TIMEOUT)
        if proc.returncode not in (0, 1):
            raise ValueError("OpenGrep failed")
        sarif = json.loads(read_bounded(sarif_tmp))
        os.chmod(sarif_tmp, 0o600)
        os.replace(sarif_tmp, run / "opengrep.sarif")
    total, leads = minimise(sarif, target)
    return {"status": "OPENGREP_OK", "network": network, "total": total,
            "truncated": total > len(leads), "leads": leads}


def prepare(root, day, target, skill):
    repo = selected(day)
    checked_skill(skill)
    if git(target, "remote", "get-url", "origin") != f"https://github.com/AlbanAndrieu/{repo}.git":
        raise ValueError("wrong target origin")
    sha = git(target, "rev-parse", "HEAD")
    if not re.fullmatch(r"[0-9a-f]{40}", sha) or git(target, "status", "--porcelain"):
        raise ValueError("target must be a clean git checkout")
    repo_root = private_dir(private_dir(root, True) / repo, True)
    prior = []
    prior_invalid_count = 0
    for old in sorted(repo_root.glob("run-*")):
        private_dir(old)
        if (old / "summary.json").exists():
            try:
                meta, _ = sealed_receipt(old)
                if meta.get("skill_ref") == PIN and meta.get("repo") == f"AlbanAndrieu/{repo}":
                    prior.append(str(old))
            except (OSError, ValueError, TypeError, AttributeError):
                prior_invalid_count += 1
    scopes = [p for p in REPOS[repo] if (target / p).exists()]
    if not scopes:
        raise ValueError("no approved scope present")
    historical = []
    if repo == "nabla-compose":
        for name in ("2026-10-01-cloudflare-security-audit", "2026-10-04-cloudflare-security-audit"):
            old = target.resolve() / "docs/security-audits" / name
            if all((old / f).is_file() for f in ("coverage-ledger.json", "findings.json", "run-metadata.json")):
                historical.append(str(old))
    run = repo_root / f"run-{day.isoformat()}"
    # One claim per repository/date, even if the job times out. No overwrite.
    run.mkdir(mode=0o700)
    write_json(run / "run-metadata.json", {
        "run_id": run.name, "repo": f"AlbanAndrieu/{repo}", "target": str(target.resolve()),
        "source_ref": sha, "source_state": "clean", "skill_ref": PIN,
        "profile": "quick", "scope_paths": scopes, "budget": None,
        "execution_policy": "sandboxed-source-and-local-only",
        "selected_companion_files": [],
        "prior_run_paths": prior, "prior_invalid_count": prior_invalid_count,
        "historical_source_paths": historical, "shared_file_owners": {"parent": "openclaw-coder"},
        "run_status": "incomplete", "incomplete_reason": REASON,
        "mode": "partial_source_review", "target_execution": "NOT_RUN",
        "independent_verification": "NOT_RUN",
    })
    # Le skill vendored vit dans le clone nabla-compose : <compose>/.agents/skills/security-audit.
    leads = opengrep(run, skill.resolve().parents[2], target, scopes)
    return {"run": str(run), "repo": repo, "source_ref": sha, "scope_paths": scopes,
            "prior_run_paths": prior, "prior_invalid_count": prior_invalid_count,
            "historical_source_paths": historical, "run_status": "incomplete",
            "opengrep": leads}


def take_files(run, source):
    """Copy the audit files the agent wrote in its session into the unsealed private run.

    05/12: OpenClaw's write tool is workspace-only, so gpt-4.1 could not write the run
    directory and gave up twice ("sandbox inaccessible"). It now writes in its workspace,
    and each finish replaces the run's copy, so a refused file can be fixed and resent.
    """
    for name in FILES:
        src = source / name
        if not os.path.lexists(src):
            continue
        data = read_file(src, private=False)
        tmp = run / f".{name}.take"
        if os.path.lexists(tmp):  # left by an interrupted finish
            tmp.unlink()
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                               0o600), "wb") as f:
            f.write(data)
        os.replace(tmp, run / name)


def drop_files(source):
    # Hypotheses must not outlive the sealed run in the session workspace (pruned after 24 h).
    for name in FILES:
        if os.path.lexists(source / name):
            (source / name).unlink()


def pinned_validate(run, trusted, checks):
    """Valide (validateur, nom, contenu) avec les seuls validateurs Cloudflare épinglés.

    Leur stdout/stderr peut citer des données privées : jamais relayés.
    """
    node = shutil.which("node")
    if node is None:
        raise ValueError("trusted Node unavailable")
    with tempfile.TemporaryDirectory(prefix="validation-", dir=run) as tmp:
        tmp = Path(tmp)
        for name in ("validate-findings.cjs", "validate-coverage-ledger.cjs", "report-schema.json"):
            (tmp / name).write_bytes(trusted[name])
        for validator, name, data in checks:
            (tmp / name).write_bytes(data)
            try:
                subprocess.run([node, str(tmp / validator), str(tmp / name)], check=True,
                               env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(tmp)},
                               cwd=tmp, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=30)
            except subprocess.CalledProcessError:
                raise InvalidContent(f"{name} rejected by the pinned Cloudflare validator") from None


def sealed_receipt(run):
    """Lit un run scellé et vérifie que ses fichiers correspondent toujours au manifeste."""
    meta = json.loads(read_file(run / "run-metadata.json"))
    summary = json.loads(read_file(run / "summary.json"))
    expected = json.loads(read_file(run / "manifest.json"))
    actual = {f: hashlib.sha256(read_file(run / f)).hexdigest() for f in (*FILES, "run-metadata.json")}
    if (expected != actual or summary.get("validators") != "PASS"
            or summary.get("source_ref") != meta.get("source_ref")):
        raise ValueError("prior receipt mismatch")
    return meta, summary


def finish(root, day, skill, source=None):
    repo = selected(day)
    run = private_dir(private_dir(private_dir(root) / repo) / f"run-{day.isoformat()}")
    if (run / "summary.json").exists():
        raise ValueError("run already sealed")
    meta = json.loads(read_file(run / "run-metadata.json"))
    if (meta.get("repo") != f"AlbanAndrieu/{repo}" or meta.get("skill_ref") != PIN
            or meta.get("run_status") != "incomplete"
            or not re.fullmatch(r"[0-9a-f]{40}", meta.get("source_ref", ""))):
        raise ValueError("invalid run metadata")
    checkout = Path(meta["target"])
    if (git(checkout, "remote", "get-url", "origin") != f"https://github.com/AlbanAndrieu/{repo}.git"
            or git(checkout, "rev-parse", "HEAD") != meta["source_ref"]
            or git(checkout, "status", "--porcelain")):
        raise ValueError("source changed during review")
    if source is not None:
        take_files(run, source)
    # 02/12: the agent called finish 26 s after prepare; tell it which files to write.
    missing = [name for name in FILES if not (run / name).is_file()]
    if missing:
        raise MissingFiles(missing)
    files = {name: read_file(run / name) for name in FILES}
    try:
        findings = json.loads(files["findings.json"])
        ledger = json.loads(files["coverage-ledger.json"])
    except ValueError:
        raise InvalidContent("findings.json and coverage-ledger.json must be valid JSON") from None
    if not isinstance(ledger, list) or not 1 <= len(ledger) <= 6:
        raise InvalidContent("coverage-ledger.json must be a list of 1 to 6 units")
    # Décision du 15/12 : les hypothèses sourcées partent vers DefectDojo comme
    # non vérifiées. Sans vérification indépendante, jamais de confirmed ni de rejected.
    if (not isinstance(findings, list) or len(findings) > MAX_UNVERIFIED
            or any(not isinstance(f, dict) or f.get("verdict") != "needs_validation" for f in findings)):
        raise InvalidContent(f"findings.json must hold at most {MAX_UNVERIFIED} needs_validation records")
    for unit in ledger:
        # 06/12 00:00: gpt-4.1 left one unit "planned"; it now reads why finish refused.
        if not isinstance(unit, dict) or unit.get("status") == "planned":
            raise InvalidContent("a unit is still planned: mark it deferred (or candidate with unresolved)")
        if unit.get("status") == "candidate" and not unit.get("unresolved"):
            raise InvalidContent("a candidate unit needs its unresolved verification blocker")
        for check in unit.get("local_checks", []):
            if check.get("method") != "source" or check.get("artifact") is not None:
                raise InvalidContent("local_checks must be method=source with artifact=null")
    pinned_validate(run, checked_skill(skill), (("validate-findings.cjs", "findings.json", files["findings.json"]),
                                                ("validate-coverage-ledger.cjs", "coverage-ledger.json",
                                                 files["coverage-ledger.json"])))
    summary = {"schema": "nabla-security-audit-summary/v1", "date": day.isoformat(),
               "repo": repo, "source_ref": meta["source_ref"], "skill_ref": PIN,
               "run_status": "incomplete", "independent_verification": "NOT_RUN",
               "validators": "PASS", "coverage_units": len(ledger),
               "candidate_units": sum(u["status"] == "candidate" for u in ledger),
               "deferred_units": sum(u["status"] in ("deferred", "blocked") for u in ledger),
               "reused_units": sum(u.get("prior_status") == "prior_covered_same_source" for u in ledger),
               "needs_validation_findings": len(findings), "confirmed_findings": 0}
    # Receipt permits corruption detection before future reuse; not a signature.
    write_json(run / "manifest.json", {
        f: hashlib.sha256(data).hexdigest()
        for f, data in {**files, "run-metadata.json": read_file(run / "run-metadata.json")}.items()
    })
    write_json(run / "summary.json", summary)
    if source is not None:
        drop_files(source)
    return summary


VERDICTS = ("confirmed", "rejected", "needs_validation")
# L'auteur des hypothèses ne peut pas les vérifier : identité <moteur>:<agent> distincte.
VERIFIER = re.compile(r"[a-z0-9][a-z0-9-]{0,31}:[a-z0-9][a-z0-9-]{0,31}")


def verify(root, day, skill, verified, verifier):
    """Rattache au run scellé les verdicts d'un vérificateur indépendant (OpenHands).

    Les fichiers scellés et leur manifeste restent intacts : la vérification ajoute
    verification.json et verification-summary.json, une seule fois par run.
    """
    if not VERIFIER.fullmatch(verifier or "") or verifier.startswith("openclaw"):
        raise InvalidContent("verifier must be an independent engine:agent identity")
    repo = selected(day)
    run = private_dir(private_dir(private_dir(root) / repo) / f"run-{day.isoformat()}")
    if not (run / "summary.json").exists():
        raise InvalidContent("run is not sealed")
    if os.path.lexists(run / "verification.json") or os.path.lexists(run / "verification-summary.json"):
        raise InvalidContent("run already verified")
    sealed_receipt(run)
    original = json.loads(read_file(run / "findings.json"))
    data = read_file(verified, private=False)
    try:
        records = json.loads(data)
    except ValueError:
        raise InvalidContent("verified findings must be valid JSON") from None
    if (not isinstance(records, list) or len(records) > MAX_UNVERIFIED
            or any(not isinstance(r, dict) or r.get("verdict") not in VERDICTS for r in records)):
        raise InvalidContent("verified findings must be confirmed, rejected or needs_validation records")
    claimed = [f.get("fingerprint") for f in original]
    answered = [r.get("fingerprint") for r in records]
    # Ni constat ajouté, ni constat omis : chaque hypothèse reçoit exactement un verdict.
    if len(set(answered)) != len(answered) or sorted(map(str, answered)) != sorted(map(str, claimed)):
        raise InvalidContent("verified findings must answer each sealed fingerprint exactly once")
    pinned_validate(run, checked_skill(skill), (("validate-findings.cjs", "findings.json", data),))
    tmp = run / ".verification.json.take"
    if os.path.lexists(tmp):
        tmp.unlink()
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as f:
        f.write(data)
    os.replace(tmp, run / "verification.json")
    counts = {v: sum(r["verdict"] == v for r in records) for v in VERDICTS}
    summary = {"schema": "nabla-security-audit-verification/v1", "date": day.isoformat(), "repo": repo,
               "verifier": verifier, "independent_verification": "PASS",
               "manifest_sha256": hashlib.sha256(read_file(run / "manifest.json")).hexdigest(),
               "verification_sha256": hashlib.sha256(data).hexdigest(),
               "confirmed_findings": counts["confirmed"], "rejected_findings": counts["rejected"],
               "needs_validation_findings": counts["needs_validation"]}
    write_json(run / "verification-summary.json", summary)
    return summary


OPENGREP_TEXT = {"OPENGREP_NOT_PROVISIONED": "⚪ Scanner OpenGrep non installé",
                 "pin_mismatch": "🟠 Scanner OpenGrep refusé : version ou règles différentes de celles attendues",
                 "scan_failed": "🟠 Scanner OpenGrep en panne : revue faite sans ses indices"}


def count(n, one, many):
    return f"{n} {many if n > 1 else one}"


def telegram(root, summary):
    """Compte rendu pour un humain : ni SHA, ni code d'état, ni contenu de constat."""
    repo, units = summary["repo"], summary["coverage_units"]
    deferred, doubts = summary["deferred_units"], summary["needs_validation_findings"]
    try:
        leads = json.loads(read_file(root / repo / f"run-{summary['date']}" / "opengrep-leads.json"))
        if leads["status"] == "OPENGREP_OK":
            scan = f"✅ Scanner OpenGrep : {count(leads['total'], 'indice remonté', 'indices remontés')}"
        else:
            scan = OPENGREP_TEXT[leads.get("reason") or leads["status"]]
    except (ValueError, OSError, KeyError, TypeError):
        scan = "⚪ Scanner OpenGrep : résultat illisible"
    day = dt.date.fromisoformat(summary["date"]).strftime("%d/%m")
    return "\n".join([
        f"{'🟠' if doubts else '🟢'} **Audit de sécurité · [{repo}](https://github.com/AlbanAndrieu/{repo})** · {day}",
        f"🔎 {count(doubts, 'point suspect', 'points suspects')} à confirmer" if doubts else "🔎 Aucun point suspect relevé (revue partielle, pas une garantie)",
        f"📂 {count(units - deferred, 'zone de code relue', 'zones de code relues')} sur {units}"
        + (f", {count(deferred, 'reportée', 'reportées')} à une prochaine nuit" if deferred else ""),
        scan,
        *(["👉 À toi : les relire dans DefectDojo, au statut « non vérifié »"] if doubts else []),
    ])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("plan", "prepare", "finish", "verify"))
    parser.add_argument("--day", type=dt.date.fromisoformat, default=today())
    parser.add_argument("--target", type=Path)
    parser.add_argument("--skill", type=Path)
    parser.add_argument("--from", dest="source", type=Path)
    parser.add_argument("--verified", type=Path, help="verify : verdicts du vérificateur indépendant")
    parser.add_argument("--verifier", help="verify : identité moteur:agent du vérificateur")
    args = parser.parse_args()
    os.umask(0o077)
    # Not Path.home(): sandbox exec sets HOME to its workspace, pruned after 24 h (02/12).
    root = Path("/home/coder/security-audit-skill")
    try:
        if args.action == "plan":
            result = {"repo": selected(args.day), "date": args.day.isoformat()}
        elif args.action == "prepare" and args.target and args.skill:
            result = prepare(root, args.day, args.target, args.skill)
        elif args.action == "finish" and args.skill:
            result = finish(root, args.day, args.skill, args.source)
            print(telegram(root, result))
            return 0
        elif args.action == "verify" and args.skill and args.verified:
            result = verify(root, args.day, args.skill, args.verified, args.verifier)
        else:
            parser.error("target and/or skill missing")
        print(json.dumps(result))
    except MissingFiles as missing:
        print(json.dumps({"run_status": "incomplete", "error": "AUDIT_FILES_MISSING", "missing": missing.args[0]}))
        return 2
    except InvalidContent as invalid:
        print(json.dumps({"run_status": "incomplete", "error": "AUDIT_CONTENT_INVALID", "reason": invalid.args[0]}))
        return 2
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError):
        # Do not relay arbitrary private paths, subprocess output or raw exception data.
        print('{"run_status":"incomplete","error":"AUDIT_STATE_OR_VALIDATION_FAILED"}')
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
