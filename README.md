# Memory Forever — FMCS-CORE
Version **0.2.1 development fix release**.

This is the independent distribution edition. The private FMCS implementation is not included. The v0.2.0 baseline remains preserved in Git history and the v0.1.0 source archive remains in the repository.

## Install
Python 3.11+:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
fmcs init
```
Load the generated local `.env` into your shell, then run `fmcs serve`. Open `http://127.0.0.1:8000`, create an account, and sign in. Protect the local `.env` file and never commit it.

## v0.2.1 fixes
- Restores the installable `fmcs/` Python package expected by setuptools and the CLI.
- Adds the missing tenant-scoped, digest-checked, non-overwriting JSON import endpoint.
- Returns decrypted memory content only through authenticated tenant-scoped reads.
- Blocks reassignment of a memory to another tenant's project.
- Repairs dashboard registration/login and aligns dashboard search, import, and export calls with the API.
- Adds regression tests under the configured `tests/` directory.

## Status
Development build only. Not production-ready or security-certified. TLS, rate limiting, account recovery, MFA, production database operations, independent security review, and load/disaster-recovery testing remain outstanding.
