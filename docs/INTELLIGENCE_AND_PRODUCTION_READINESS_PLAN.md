# Memory Forever — Intelligence and Production Readiness Plan

**Status:** Engineering specification; implementation not yet complete.
**Base:** `Python-3` at `b419d48001eb91864c21634c28aad7838dc935e3`.
**Work branch:** `feature/memory-intelligence-production-readiness`.

This plan expands the public Memory Forever distribution without importing or exposing private FMCS/PICS implementation material. Existing source and the preserved 0.1.0 baseline remain untouched. Work must be additive, provenance-preserving, and independently testable.

## Non-negotiable qualification rules

- Capability is not evidence; implementation is not qualification; passing a local test is not production certification.
- `NOT_MEASURED` is never treated as PASS.
- AI-generated content is a proposal, not a fact.
- No autonomous truth adjudication or silent rewriting of a user's memories.
- Human approval is required for consequential memory merges, corrections, deletion, or trust-state changes.
- Every claim must retain provenance, source references, timestamps, model/provider/version where applicable, and an auditable decision trail.
- Fail closed when authorization, tenant scope, encryption, integrity, or verification state is uncertain.
- No external model receives stored memories unless the user explicitly enables the provider and approves the data flow.
- Do not claim production certification until independent security, isolation, reliability, and load testing have passed.

## Required capabilities and acceptance criteria

### 1. Semantic and vector search
Implement pluggable embedding providers, versioned embedding metadata, a vector index abstraction, hybrid lexical + vector retrieval, metadata filters, tenant/project scoping, configurable reranking, and deletion/re-embedding lifecycle management.

Acceptance:
- Search returns ranked results with explainable lexical/vector contribution and source memory IDs.
- Every query and vector lookup is tenant-scoped and tested against cross-tenant leakage.
- Embedding model/provider/version and content digest are recorded.
- Re-embedding is repeatable and does not overwrite original memory records.
- If vector service is unavailable, behavior is explicit; lexical fallback is labeled as fallback, not semantic search.
- Retrieval quality is measured on a versioned, held-out query set (Recall@k, MRR/nDCG, latency); no quality claim without raw results.

### 2. AI-powered extraction and summarization
Implement opt-in provider-backed extraction into typed candidate records; schema validation; source-span anchoring; confidence calibration; deduplication; chunking; summarization with citations to source memory IDs; and human review queues.

Acceptance:
- No candidate is automatically persisted as established fact.
- Every extracted claim links to exact source text/span and provider/model/prompt version.
- Unsupported claims are rejected or marked ungrounded.
- Summaries distinguish direct evidence, inference, uncertainty, and omissions.
- Tests include adversarial instructions embedded in source material and malformed provider responses.

### 3. Automated truth verification
Implement an evidence-verification workflow, not a universal truth oracle. It should retrieve independent sources, check source authority and freshness, compare claim/evidence entailment and contradiction, record source snapshots/digests, and return states such as VERIFIED_WITHIN_SCOPE, SUPPORTED, CONFLICTED, INSUFFICIENT_EVIDENCE, STALE, and NOT_MEASURED.

Acceptance:
- Verification is claim- and scope-specific, time-bounded, and reproducible.
- Independent-source requirements and source-quality policies are configurable.
- The system never converts absence of contradiction into proof.
- User-provided memories remain distinguishable from externally verified claims.
- High-impact claims require human review.
- Every result includes evidence, counterevidence, limitations, and verifier version.

### 4. Independent hallucination detection
Build a separate verifier path that does not simply trust the generator's self-assessment. Use claim decomposition, retrieval-grounded entailment checks, citation validation, contradiction checks, uncertainty/abstention rules, and optional independent model/provider review.

Acceptance:
- Generator and verifier identities/configurations are recorded separately.
- Tests include fabricated citations, unsupported specifics, stale facts, false premises, ambiguous questions, prompt injection, and correct abstention.
- Report precision, recall, false-positive/false-negative rates, calibration, and abstention quality on held-out datasets.
- A detector score is advisory unless a policy explicitly gates an action.

### 5. Contradiction detection and resolution
Upgrade heuristic flags to entity/claim-level comparison with temporal and contextual dimensions. Preserve competing claims and their provenance; propose resolutions such as context-specific, time-shifted, source conflict, correction, or unresolved.

Acceptance:
- Contradictory records are never silently deleted or merged.
- Resolution is a proposed, reviewable event with actor, rationale, evidence, timestamp, and policy version.
- Temporal changes (for example, a previous role vs current role) are not automatically treated as contradictions.
- Human-approved resolution preserves the full history and supports reversal.
- Benchmark precision/recall on labeled contradiction cases.

### 6. Production-grade multi-tenant isolation
Threat-model tenant boundaries and enforce tenant identity at the data-access layer, not only in route handlers. Add tenant-scoped repositories, database constraints, ownership checks for every related object, isolation tests, secret management, key rotation, and safe migrations.

Acceptance:
- Automated negative tests prove tenant A cannot read, update, delete, search, export, restore, or infer tenant B data.
- Background jobs, backups, vector indexes, caches, logs, and handoff packets preserve tenant boundaries.
- No default production signing or encryption secrets.
- Independent review of authorization and isolation controls.
- SQLite single-node support and any future PostgreSQL mode have separately documented guarantees.

### 7. MFA and account recovery
Add TOTP MFA with recovery codes, enrollment confirmation, secure recovery, session revocation, credential rotation, and notification/audit events. Avoid insecure email-only recovery as the sole factor.

Acceptance:
- MFA secrets and recovery codes are protected at rest; recovery codes are single-use and hashed.
- Rate limits and lockout protections cover login, MFA, and recovery endpoints.
- Recovery and factor-reset flows are tested for account takeover and enumeration risks.
- Session revocation takes effect across all protected routes.

### 8. TLS and rate limiting
Provide a production deployment profile with TLS termination guidance or supported automated TLS, secure cookie/header settings where applicable, trusted proxy configuration, per-IP and per-account rate limits, request-size limits, and security headers.

Acceptance:
- Plaintext production deployment is rejected or clearly prevented by deployment configuration.
- Limits cover authentication, search, extraction, provider calls, exports, and expensive operations.
- Proxy trust is explicit; client-supplied forwarding headers are not trusted by default.
- Deployment tests verify TLS and security-header behavior.

### 9. Independent penetration testing
Create a scoped security test plan covering authentication, authorization, tenant isolation, injection, SSRF, secret exposure, cryptography, backup/restore, dependency vulnerabilities, prompt injection, provider data leakage, and denial-of-service.

Acceptance:
- A qualified independent tester executes the agreed scope against a release candidate.
- Findings, severity, reproduction steps, remediation commits, and retest results are retained.
- Critical/high findings block release until fixed and retested.
- Do not label the product penetration-tested until a report exists.

### 10. Production-scale performance and resilience
Establish reproducible load, soak, concurrency, backup/restore, recovery, and failure-injection tests. Record hardware, deployment topology, dataset shape, software versions, configuration, and raw measurements.

Acceptance:
- Publish p50/p95/p99 latency, throughput, error rates, resource use, and retrieval quality under load.
- Test cold/warm search, ingestion, extraction, export, backup, restore, and provider timeout paths.
- Define and test explicit SLOs, capacity limits, and recovery objectives.
- No scale claim without reproducible measurements and retained raw logs.

### 11. External AI provider contract tests
Harden OpenAI, Anthropic, and Gemini adapters behind a common interface. Pin supported model identifiers/configuration, validate schemas, handle timeouts/retries/rate limits, redact secrets, and expose explicit data-sharing controls.

Acceptance:
- Mock contract tests run in CI without real credentials.
- Opt-in live contract tests run only when credentials and user approval are present.
- Record provider, model, API version, request metadata, latency, token usage where available, and error class without logging sensitive prompt content by default.
- Test malformed output, refusal, timeout, rate limit, provider outage, and model retirement.
- No claim of compatibility for an untested provider/model version.

## Delivery sequence

### Phase 0 — Baseline and threat-model repair
Audit the current API and data model before feature expansion. In particular, verify tenant ownership on all writes and related records, fix cross-tenant risks in core helpers, correct audit tenant attribution, inspect export/import and backup behavior, and establish migrations. Preserve current behavior with regression tests where safe.

### Phase 1 — Security and tenant foundation
Tenant-scoped data-access layer, authorization invariants, key/secret handling, MFA/recovery, session revocation, TLS deployment profile, rate limits, and negative isolation tests.

### Phase 2 — Evidence-aware memory intelligence
Source-anchored extraction, structured summaries, claim records, contradiction workflow, provenance lifecycle, and human review.

### Phase 3 — Retrieval
Embedding abstraction, vector storage, hybrid search, reranking, embedding lifecycle, and retrieval evaluation.

### Phase 4 — Trust and hallucination controls
Independent verifier, evidence graph, source quality/freshness, entailment and citation checks, abstention, and benchmark suite.

### Phase 5 — Provider and operational hardening
Provider contract tests, load/soak tests, observability, backup/restore drills, failure injection, and deployment automation.

### Phase 6 — Independent qualification
External penetration test, remediation/retest, reproducible benchmark publication, release review, and explicit qualification decision.

## Required evidence artifacts

Each phase must produce:
- immutable source revision and dependency lockfile;
- threat model and policy version;
- test definitions and raw test outputs;
- dataset provenance and version for benchmarks;
- machine-readable results with PASS / FAIL / NOT_MEASURED;
- failure and exception records;
- independent review evidence where required;
- signed release manifest and artifact digests.

## Current status

This document defines the required target state. It does not assert that any of the listed capabilities have been implemented, tested, or certified. The current repository's existing development status remains unchanged until each capability is implemented and its acceptance criteria are independently demonstrated.
