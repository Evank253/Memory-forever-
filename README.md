# Memory Forever — Independent Distribution Edition

**Package version:** 0.2.1 development snapshot  
**Qualification branch:** `production-hardening/v0.3.0`  
**Python:** 3.11+  
**Database:** SQLite, single-node deployment  
**Status:** Development / independent qualification candidate — not production-qualified.

Memory Forever is a standalone memory and conversation-continuity application. It provides a local web interface and API for organizing projects, storing versioned memories, searching, reviewing extraction candidates, creating continuity handoffs and checkpoints, and exporting/importing user data.

This repository is the public distribution edition. It does not include or depend on any private FMCS/PICS/MNO implementation.

## Quick start — Linux / macOS

```bash
git clone https://github.com/Evank253/Memory-forever-.git
cd Memory-forever-
git checkout production-hardening/v0.3.0
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
fmcs init
```

Load the generated `.env` values into your current shell, then start the local server:

```bash
set -a
. ./.env
set +a
fmcs serve
```

Open **http://127.0.0.1:8000**, create an account, and use the web interface.

## Quick start — Windows PowerShell

```powershell
git clone https://github.com/Evank253/Memory-forever-.git
cd Memory-forever-
git checkout production-hardening/v0.3.0
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
fmcs init
```

Load the generated secrets into the current PowerShell process, then run:

```powershell
Get-Content .env | ForEach-Object {
  if ($_ -match '^([^#][^=]*)=(.*)$') {
    [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
  }
}
fmcs serve
```

Open **http://127.0.0.1:8000**.

## Included capabilities

- Tenant-scoped workspaces and signed bearer sessions.
- Password hashing and encrypted memory bodies.
- Projects, versioned memories, and audit records.
- Lexical memory retrieval.
- Review-only heuristic extraction candidates.
- Duplicate and possible-contradiction review suggestions.
- Continuity handoffs and integrity-checked checkpoints.
- Tenant-scoped JSON export/import.
- SQLite backup verification and restore helpers.
- Local browser UI.
- Independent qualification tests and evidence runner.

Feature presence does not itself establish qualification. See the audit and status documents.

## Independent qualification

Install development dependencies, then run:

```bash
python tools/qualification/run_qualification.py
```

Or run the test suite directly:

```bash
python -m pytest -q
```

The runner produces a unique `qualification-results/<run-id>/` directory with source hashes, environment information, command results, and a JSON/Markdown report. Its disposition remains `NOT_QUALIFIED`; a passing local run is evidence, not certification.

See:
- `docs/INDEPENDENT-QUALIFICATION.md`
- `docs/PRODUCTION-READINESS-AUDIT.md`
- `docs/THREAT-MODEL.md`

## Security and deployment warning

This branch is an independent qualification candidate, **not an internet-facing production release**. The implementation still requires independent work and evidence for rate limiting, account recovery, MFA, session revocation, global identity uniqueness, versioned migrations, key rotation, metadata privacy, browser token security, deployment hardening, concurrency, load, and disaster recovery.

The development server binds to loopback by default. Do not expose it directly to the public internet. Use a properly configured TLS reverse proxy, strict network controls, secure secret storage, backups, and independent security review before any shared or internet-facing deployment.

Never commit `.env`, database files, exports, or backups.

## Data and privacy boundaries

- Memory extraction suggestions are review-only; the application must not silently convert suggestions into established facts.
- Duplicate and contradiction detection are heuristic review aids, not truth adjudication.
- SHA-256 digests detect changes; they do not prove authorship, authenticity, or truth.
- JSON exports intentionally contain plaintext memory bodies and version snapshots so data can be re-encrypted under a different installation key. Treat every export as sensitive: store it encrypted, transfer it securely, and remove temporary copies after use.
- Encryption of memory bodies does not imply every metadata field is encrypted.
- External AI/provider use must be explicitly enabled and reviewed.

## License

No license file is currently included. Public repository visibility does not grant permission to redistribute, modify, or commercially use the software. A license must be selected and added before describing this project as freely reusable by anyone.
