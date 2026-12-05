# Security Advisories & Vulnerability Intelligence (Milestone 4)

A deterministic, evidence-backed foundation for security advisory and vulnerability
intelligence. **No AI provider is integrated**; all extraction, canonicalization,
and conflict resolution are rule-based and reproducible. Unknown values remain
unknown; conflicting observations remain traceable.

## Vulnerability identity (§7)

`Vulnerability` is the canonical record, keyed by `cve_id`.

- CVE IDs are stored in canonical uppercase form and syntax-validated
  (`^CVE-(19|20)\d{2}-\d{4,7}$`). Invalid syntax is rejected at ingestion.
- A unique constraint prevents duplicate canonical CVE records.
- **Rejected and reserved states are preserved**; a record is never discarded
  merely because it is rejected.
- A syntactically valid CVE is **not** claimed to exist unless confirmed by an
  authoritative record; CVE extraction is marked `format_observed`.
- Non-CVE vendor vulnerabilities are supported through a separate canonical
  identifier (`advisories` keyed by publisher + advisory_id).

## Advisory identity and versioning (§8)

`Advisory` is keyed by (publisher, advisory_id). Advisory types: vendor, government,
CERT, vulnerability bulletin, patch bulletin, KEV notice, secondary analysis.
Statuses: draft/observed, active, updated, superseded, withdrawn, rejected.

`AdvisoryVersion` is immutable and content-fingerprinted (SHA-256 over structured
content). A **material change** — affected versions, fixed versions, patch
availability, exploitation status, severity, CVSS, workaround, mitigation, or
advisory status — creates a new version. Historical versions are never overwritten.

## Source evidence and provenance (§9)

`VulnerabilitySourceObservation` and `AdvisorySourceReference` preserve per-source
claims separately from canonical data: source type/ID, article where applicable,
field supported, observed value, bounded evidence span, source URL, publication and
discovery dates, reliability tier, extraction method, review state, timestamps.

Bounded text spans are stored — never unrestricted copies of external pages.

## Affected-product handling (§10)

`AffectedProduct` preserves the source's **exact** affected- and fixed-version
expressions verbatim. Vendor and product reuse the canonical entity system (no
duplicate vendor model). CPE is stored only when a source supplies it.

The parser never infers a semantic version range the source did not state. When
parsing is uncertain, the raw phrase is kept as an unresolved candidate requiring
review. An unspecified version is never claimed to be affected.

## CVSS semantics (§11)

`CvssRecord` preserves CVSS 2.0, 3.0, 3.1, and 4.0 records **per source and
version**. Score ranges and coarse vector structure are validated conservatively;
authoritative scores are never silently recalculated or replaced.

When sources disagree, all records are preserved, the conflict is recorded, and a
display value is selected using documented source-priority rules (the selected
source is shown). **CVSS is never described as exploitation probability.**

## CWE and CPE handling (§12)

`CweReference` stores CWE IDs where provided by an authoritative source (names only
from a versioned local dataset). `CpeReference` stores source-provided CPE strings,
validated conservatively. CPEs are never invented from vendor/product names, and
partial CPE data never implies complete affected-product coverage.

## Exploitation-state semantics (§13)

`ExploitationState` distinguishes: unknown, none reported, PoC available, reported
exploitation, confirmed active exploitation, and CISA KEV listed. Disputed states
are preserved.

Guards enforced by tests:
- "Proof of concept available" is **never** escalated to "actively exploited".
- "Exploitation is possible" is **never** treated as "exploitation observed".

## CISA KEV connector (§14)

`kev_connector.py` fetches the official CISA KEV JSON catalog through the
SSRF-hardened safe HTTP client (HTTPS, timeout, response-size limit, content-type
and top-level structure validation). It records the catalog version, processes in
bounded batches, uses idempotent upserts, preserves prior observations, and never
erases vulnerabilities removed or changed in a later catalog. Partial failures are
tolerated per entry.

Deterministic tests use local fixtures; no live CISA access is required.

## NVD connector (§15)

`nvd_connector.py` uses the official NVD 2.0 API with date-window synchronization,
pagination, persisted resume checkpoints, conservative rate limiting, retry with
backoff+jitter, HTTP 429 handling, and partial-run recovery. It preserves
last-modified updates, CVE status, English-preferred descriptions, CVSS by source
and version, CWE references, CPE configurations, and reference URLs.

The optional API key is server-side only (environment), never exposed to the
frontend, never hardcoded, and never logged. Deterministic tests use local fixtures
and mocked HTTP. Historical backfill is an explicit background operation, never a
single foreground full-history import.

## Source priority and conflict handling (§18)

Documented priority for the fact owned by each source:
1. Original vendor advisory
2. CISA KEV (for KEV membership and required action)
3. NVD (for NVD-maintained CVE data)
4. National CERT / recognized authority
5. Established security vendor research
6. Secondary reporting
7. Unknown source

Priority selects the canonical display value; it **never deletes** lower-priority
evidence. When sources conflict, both observations are preserved, the conflict is
recorded, and the canonical field is either marked disputed or set to the
priority-selected value with provenance shown. Incompatible version ranges and
scores are never silently combined.

## Synchronization runs and checkpoints (§19, §22)

`advisory_sync_runs` tracks connector, source, sync type, date window, cursor/
checkpoint, state, start/completion, and record counters (seen/created/updated/
failed), retry count, structured error code, and sanitized summary. States follow
the existing execution-state conventions.

Checkpoints (`advisory_sync_checkpoints`) are persisted in **PostgreSQL**, enabling
NVD pagination to resume without re-fetching. Scheduling is UTC via Celery Beat
(KEV daily; NVD bounded periodic window) with limited jitter, at most one overdue
run per connector after resume, and respect for paused/disabled sources.
**Schedules do not execute while the InstaBox machine is paused.**

## Idempotency and outbox integration (§20)

Sync triggers persist the run and its `OutboxEvent` atomically in one transaction;
the outbox dispatcher enqueues the Celery task. The API never calls `apply_async`
directly.

- Identical pending/processing request → existing run returned.
- Completed request → existing result unless explicit refresh.
- Failed run → safely retried (new attempt, outbox re-enqueued).
- Duplicate Celery delivery creates no duplicate vulnerabilities, advisories,
  versions, observations, affected products, CVSS/CWE/CPE records, or conflicts.
- Explicit refresh creates a traceable revision.
- Celery task IDs are never business identities.

## Review workflow (§23.4)

Review actions (confirm, reject, set preferred source-backed value, resolve
conflict, add note) mutate review state and are recorded in the audit log. Review
actions **never delete** original source observations.

## API endpoints (§23)

See [API.md](API.md). Highlights: `/vulnerabilities` (filter by CVE, vendor,
product, severity, CVSS range, CWE, KEV, exploitation, ransomware, dates, review
state, source), `/vulnerabilities/by-cve/{cve_id}`, sub-resources for advisories /
affected-products / cvss / evidence / conflicts / kev, `/advisories` CRUD +
versions + evidence + reprocess/confirm/reject, and `/advisory-sync/runs` +
trigger/retry/cancel for KEV and bounded NVD windows.

## Frontend workflows (§25)

- **Vulnerability Intelligence** (`/vulnerabilities`): list with CVE, severity,
  CVSS, exploitation state, dates; search, severity/sort filters, pagination;
  detail with all CVSS records by source/version, affected products, evidence, and
  KEV data.
- **Security Advisories** (`/advisories`): list, manual entry, confirm/reject,
  sync activity with connector/state/counts/error, KEV and NVD trigger, retry.
- All controls call real API endpoints; loading, empty, validation, success, error,
  and responsive states are provided.

## Test commands

```bash
cd /data/cti-platform/backend && source .venv/bin/activate
pytest tests/test_advisory_identifiers.py     # CVE/CVSS/CWE/CPE/version-expr
pytest tests/test_advisory_extraction.py      # deterministic advisory extraction
pytest tests/test_advisory_connectors.py      # KEV + NVD with fixtures
pytest tests/test_advisory_pipeline.py        # CVSS/exploitation/conflict/idempotency
pytest tests/test_advisory_api.py             # API validation
pytest tests/test_advisory_outbox.py          # outbox + duplicate-delivery
pytest -q                                     # full backend suite
```

## Live-test limitations

Deterministic fixture tests run first. After they pass, bounded live smoke tests
are performed:

- CISA KEV: live catalog fetched, small sample processed, idempotent repeat verified.
- NVD: small bounded date window, checkpoint/pagination behavior verified.

If CISA or NVD is unavailable or rate-limits the request, the limitation is recorded
honestly and deterministic fixtures remain the functional validation. Security
protections (SSRF, TLS, redirect, content-type, response-size, timeout, rate-limit,
retry) are never weakened to make a live test pass.

## Recovery after InstaBox pause

Sync run state and checkpoints are in PostgreSQL and survive pause/resume. At most
one overdue run per connector is created after resume (no unlimited catch-up). A
sync run left `running` across a hard interruption can be reconciled via the
stale-run recovery mechanism (`reconcile_stale_sync_runs`).

## Resource use

Measured (InstaBox Free, 4 vCPU / 8 GiB): worker 129 MiB, backend 77 MiB, beat
76 MiB, frontend 41 MiB, postgres 54 MiB, redis 10 MiB (≈390 MiB total). KEV sync
(~1814 entries) ≈ 8s runtime. Bounded NVD window (50 records) ≈ 7s runtime. DB
growth from smoke data ≈ 16 MB. `/data` at 31%.

## Known limitations and deferred functionality

- CVSS is not recalculated; authoritative scores are preserved as given.
- No EPSS integration, SBOM ingestion, exploit/PoC/malware download, vulnerability
  or exposure scanning, automatic patching, browser automation, PDF/Office
  extraction, notifications, DOCX generation, vector search, or knowledge graph.
- Full support for every vendor advisory format is deferred.
- Attribution is never auto-confirmed; affected versions are never invented.
