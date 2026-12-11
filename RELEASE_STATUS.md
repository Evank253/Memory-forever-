# Memory Forever — release status

## v0.2.1 — development fix branch
Changes made:
- Added the installable `fmcs/` package layout expected by setuptools and the CLI.
- Added a tenant-scoped JSON import endpoint with digest validation and non-overwriting ID handling.
- Fixed authenticated memory-list responses to decrypt content for the owning tenant.
- Added tenant ownership validation when changing a memory's project.
- Replaced the legacy token-only dashboard flow with account registration and login.
- Aligned dashboard search rendering with the API's `snippet` response.
- Added focused regression tests for tenant isolation, encryption round-trip, project reassignment, handoffs, checkpoints, export/import, and human-review extraction.

## Verification status
The repository source has been updated, but this branch has not yet been executed in an isolated environment. Do not treat the previous v0.2.0 `TEST-RESULTS.json` as evidence for this branch. Run `pip install -e ".[dev]"` and `pytest -q` before accepting this release.

## Not production-ready
No claim of production readiness, security certification, penetration testing, or disaster-recovery validation is made. TLS, rate limiting, account recovery, MFA, production database operations, independent security review, and load testing remain outstanding.

## Integrity records
The existing `SHA256-MANIFEST.json` and `TEST-RESULTS.json` are inherited baseline records and do not describe the v0.2.1 fix branch. They have intentionally not been represented as current verification. Regenerate a complete manifest and publish test results only after the branch has been built and tested.
The GitHub Actions workflow has been added; a completed run has not yet been observed.
