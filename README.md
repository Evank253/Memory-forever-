# FMCS-CORE-001
Independent Forever Memory & Conversation Continuity distribution edition.

## Status
Runnable local-first baseline, version 0.1.0. Includes five-layer memory, projects, provenance/confidence, version history, entities/relationships, search, checkpoints, integrity digests, JSON export/import, bearer-token API authentication, audit events, browser dashboard, and tests.

Not yet included: production multi-tenant security, TLS, vector search, automatic AI extraction/summarization, external model adapters, scheduled background jobs, external object storage, penetration testing, or security certification. Do not expose this baseline directly to the public internet.

## Run
Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements-dev.txt
python -m fmcs.cli init
python -m fmcs.cli serve
```
Open http://127.0.0.1:8000. Save the generated API token. Tests: `pytest -q`.

Set `FMCS_DB_PATH`, `FMCS_API_TOKEN`, `FMCS_TOKEN_FILE`, `FMCS_HOST`, `FMCS_PORT` as needed. Without an environment token, initialization stores a generated token in `data/api_token` with restrictive file permissions. Default host is localhost.
