# FMCS-CORE-001 — Distribution Edition

Version **0.2.0 development hardening release**. This is a separate public distribution project and does not contain the user's private FMCS implementation.

## Preserve / lineage
The prior `0.1.0` ZIP is included byte-for-byte under `preserved-baseline/`. The v0.1 source tree is copied forward as the base; the new release adds hardening modules and a new API. The private FMCS source was not used.

## Quick start
Python 3.11+:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m fmcs.cli init
python -m fmcs.cli serve
```
Then open `http://127.0.0.1:8000`, register a workspace through `POST /api/register`, and use the returned bearer token. API docs are at `/docs`.

`fmcs init` creates a local `.env` if absent. Load it into your shell before starting the server (for example, `set -a; . ./.env; set +a`). Keep `.env` private and out of version control.

## Added in 0.2.0
Tenant accounts, signed sessions, password hashing, encrypted memory bodies, review-only extraction candidates, duplicate/contradiction review, ranked lexical retrieval, project handoffs, opt-in model adapters, SQLite backup/restore helpers, and a separate-process backup scheduler.

## Important
This is **not yet production-ready**. See `docs/RELEASE_STATUS.md` and `docs/SECURITY.md`. In particular, TLS, rate limiting, account recovery, MFA, PostgreSQL/HA, vector search, migration tooling, live-provider contract tests, independent security audit, and load/disaster-recovery testing remain outstanding.
