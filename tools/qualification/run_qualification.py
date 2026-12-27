#!/usr/bin/env python3
"""Reproducible, fail-reporting qualification runner for Memory Forever.

The runner records evidence and never upgrades its own result to VERIFIED or
QUALIFIED. Run from a clean checkout with the package's dev dependencies installed.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
import uuid
import tempfile
from datetime import datetime, timezone
from pathlib import Path

EXCLUDED = {".git", ".venv", "venv", "__pycache__", ".pytest_cache",
            "build", "dist", "qualification-results", "data", "backups"}

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def source_manifest(root: Path) -> list[dict]:
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or any(part in EXCLUDED for part in path.relative_to(root).parts):
            continue
        if path.name in {".env", ".env.local", ".env.production"} or path.suffix in {".sqlite", ".sqlite3", ".db"}:
            continue
        if path.is_symlink():
            continue
        rel = path.relative_to(root).as_posix()
        files.append({"path": rel, "bytes": path.stat().st_size, "sha256": sha256_file(path)})
    return files

def run_command(command: list[str], root: Path, timeout: int) -> dict:
    started = time.monotonic()
    # Pass only process essentials; never inherit production FMCS credentials.
    env = {key: value for key, value in os.environ.items()
           if key in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE"}}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["FMCS_ALLOW_LOCAL_DEV_TOKEN"] = "false"
    env["FMCS_SESSION_SECRET"] = "qualification-only-secret-never-use-in-production"
    env["FMCS_MASTER_KEY"] = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="
    env["FMCS_DB_PATH"] = str(Path(tempfile.mkdtemp(prefix="mf-qualification-")) / "qualification.sqlite3")
    try:
        completed = subprocess.run(
            command, cwd=root, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, check=False
        )
        return {
            "command": command, "exit_code": completed.returncode,
            "duration_seconds": round(time.monotonic() - started, 3),
            "stdout": completed.stdout, "stderr": completed.stderr,
            "status": "PASS" if completed.returncode == 0 else "FAIL"
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "command": command, "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "stdout": exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""),
            "stderr": exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""),
            "status": "TIMEOUT"
        }
    except Exception as exc:
        return {
            "command": command, "exit_code": None,
            "duration_seconds": round(time.monotonic() - started, 3),
            "stdout": "", "stderr": repr(exc), "status": "ERROR"
        }

def git_value(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(["git", *args], cwd=root, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=10, check=True)
        return result.stdout.strip()
    except Exception:
        return None

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", default=".")
    parser.add_argument("--output-dir", default="qualification-results")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    root = Path(args.source_root).resolve()
    if not (root / "pyproject.toml").is_file():
        print("ERROR: source root does not contain pyproject.toml", file=sys.stderr)
        return 2
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    output_root = (root / args.output_dir).resolve()
    output = output_root / run_id
    output.mkdir(parents=True, exist_ok=False)
    report = {
        "report_schema": "memory-forever-independent-qualification-v1",
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "repository": "Evank253/Memory-forever-",
        "branch": git_value(root, "branch", "--show-current"),
        "commit": git_value(root, "rev-parse", "HEAD"),
        "working_tree": git_value(root, "status", "--porcelain"),
        "python": sys.version,
        "platform": platform.platform(),
        "source_manifest": [],
        "commands": [],
        "disposition": "NOT_QUALIFIED",
        "limitations": [
            "This runner records execution evidence; it does not certify the product.",
            "Independent review and security testing remain required."
        ]
    }
    try:
        report["source_manifest"] = source_manifest(root)
        report["source_manifest_sha256"] = hashlib.sha256(
            json.dumps(report["source_manifest"], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        report["commands"].append(run_command(
            [sys.executable, "-m", "pytest", "-q"], root, args.timeout
        ))
    except Exception as exc:
        report["runner_error"] = repr(exc)
    statuses = [item["status"] for item in report["commands"]]
    report["execution_result"] = (
        "PASS" if statuses and all(x == "PASS" for x in statuses)
        else "FAIL_OR_INCOMPLETE"
    )
    report["completed_at"] = datetime.now(timezone.utc).isoformat()
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [
        "# Memory Forever Qualification Execution Report", "",
        f"- Run: `{run_id}`",
        f"- Commit: `{report['commit'] or 'NOT_AVAILABLE'}`",
        f"- Branch: `{report['branch'] or 'NOT_AVAILABLE'}`",
        f"- Python: `{sys.version.split()[0]}`",
        f"- Execution result: **{report['execution_result']}**",
        f"- Qualification disposition: **{report['disposition']}**", "",
        "## Commands", ""
    ]
    for item in report["commands"]:
        lines.append(f"- `{' '.join(item['command'])}`: **{item['status']}** (exit={item['exit_code']})")
        (output / ("stdout-" + str(len(lines)) + ".txt")).write_text(item["stdout"], encoding="utf-8")
        (output / ("stderr-" + str(len(lines)) + ".txt")).write_text(item["stderr"], encoding="utf-8")
    lines += ["", "Passing execution does not establish security, completeness, or qualification."]
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output), "execution_result": report["execution_result"],
                      "disposition": report["disposition"]}, indent=2))
    return 0 if report["execution_result"] == "PASS" else 1

if __name__ == "__main__":
    raise SystemExit(main())
