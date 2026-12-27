# Threat Model — Memory Forever Distribution

## Assets

- User memory content and attached context.
- Account credentials and bearer sessions.
- Encryption and signing secrets.
- Tenant identifiers and workspace metadata.
- Exports, backups, handoff packets, and audit history.
- Plaintext JSON exports containing memory bodies and version snapshots for cross-key portability.
- Integrity and availability of the local database.

## Trust boundaries

1. Browser UI to API.
2. API process to SQLite database and local filesystem.
3. User-controlled import files to the import validator.
4. Backup files and manifests to restore operations.
5. Optional model/provider adapters to external services.
6. Deployment proxy and host operating system to the application.

## Threat actors

- Unauthenticated internet or local-network attacker.
- Authenticated user attempting cross-tenant access.
- Malicious or malformed import/archive producer.
- Compromised browser session or third-party script.
- Host or backup-storage operator with filesystem access.
- Compromised optional AI provider or integration credential.

## Primary abuse cases

- Credential stuffing, password guessing, registration abuse.
- Bearer-token theft, replay, or continued use after account compromise.
- Cross-tenant IDOR or unsafe import relationships.
- SQL/database corruption or maliciously crafted archive.
- Backup replacement, tampering, disclosure, or wrong-key restoration.
- XSS leading to browser token theft.
- Secret leakage through logs, exports, crash reports, or repository history.
- Data loss from unsafe migration, restore, disk exhaustion, or concurrent writes.
- Prompt injection or provider misuse if external AI integrations are enabled.

## Existing safeguards observed in this development line

- PBKDF2-HMAC-SHA256 password hashing.
- HMAC-signed bearer sessions with expiry.
- Fernet encryption of memory body fields.
- Tenant filters on several API queries.
- Human approval required for heuristic extraction candidates.
- Digest checks on export, checkpoints, handoffs, and backups.
- The restore helper is being hardened to refuse an existing destination.

Portable JSON export now decrypts memory bodies and version snapshots so another installation can encrypt them under its own key. Export files are plaintext and sensitive; protect them during storage and transfer.

These safeguards are not a complete security boundary and have not been independently qualified.

## Required controls before internet-facing production

- Rate limits and abuse detection at the application and edge.
- Session revocation, rotation, account disable, and recovery.
- MFA or passkey support and verified account lifecycle.
- Strong global identity uniqueness and migration checks.
- Formal migration system with rollback/backup gates.
- Key versioning, rotation, backup, and recovery procedure.
- Data classification for titles, tags, provenance, and other plaintext metadata.
- CSP and safe browser session storage strategy; XSS review.
- Strict TLS, proxy, CORS, host, and security-header configuration.
- Backup encryption, authenticated manifests, off-host immutable copies, and restore drills.
- Audit logging with sensitive-value redaction.
- Resource limits, concurrency controls, monitoring, alerting, and incident response.
- Independent penetration test and remediation verification.

## Out of scope

This threat model covers only the public Memory Forever distribution repository. It does not describe or authorize access to private FMCS/PICS/MNO systems.
