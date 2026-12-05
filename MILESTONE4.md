# Milestone 4 — Security Advisory and Vulnerability Intelligence Foundation
(Complete spec captured from chat. Authoritative.)

## 1. Starting Point — continue from /data/cti-platform; M1-M3 complete; verify all claims.
## 2. Locked Architecture — Modular Monolith, one backend/frontend, PostgreSQL, SQLAlchemy 2.x,
Alembic, Redis+Celery+Beat, outbox, DB idempotency, UUID PKs, UTC, PG FTS, local storage,
internal-only PG/Redis, low resource. NO: microservices, 2nd backend, graph/vector DB,
Elasticsearch, Kafka, LangGraph, multi-agent, new job framework, headless browser, AI
provider, external AI SDK, OpenCode creds in app.

## 4.1 Included — canonical vulnerabilities; advisories + versions; affected products/versions;
CVSS by source; CWE/CPE; patches/mitigations; KEV status; CISA KEV sync; NVD sync; vendor
advisory intake via existing pipeline; advisory-to-article/source evidence; conflict
preservation; idempotent sync; review; APIs; frontend; tests; Docker+migration validation; docs.
## 4.2 Excluded — AI extraction/summarization, AI risk scoring, exploit execution, PoC download,
malware download, auto-patch deployment, asset inventory, exposure/vuln scanning, SBOM, EPSS
(unless present+stable), full vendor format support, browser automation, PDF/Office extraction,
notifications, DOCX reports, vector search, knowledge-graph.

## 5. Recovery/baseline — inspect; run backend tests + frontend validation before changes; no /tmp
for cross-command state; no git reset --hard, no compose down -v, no removing migrations/volumes/data.

## 7. Canonical Vulnerability Model — UUID, canonical identifier + type, CVE id, title,
description, publication/last-modified dates, vuln status (reserved/rejected/disputed/published),
primary severity, known exploitation state, CISA KEV state, date added to KEV, remediation due
date, ransomware campaign association (as CISA reports), created/updated. CVE: canonical
uppercase, valid syntax, prevent duplicate canonical CVE, preserve rejected/reserved states, don't
discard rejected. Support non-CVE vendor vulns via separate canonical identifier.

## 8. Security Advisory Model — UUID, publisher/vendor, advisory identifier, canonical URL, title,
summary, pub date, last updated, advisory type (vendor/government/CERT/vuln bulletin/patch
bulletin/KEV notice/secondary analysis), status (draft/active/updated/superseded/withdrawn/
rejected), language, source reliability tier, current version, created/updated. Separate
advisory-version model: version number/revision, content fingerprint, pub+discovery timestamps,
source snapshot metadata, structured content, deterministic change summary, created timestamp.
Material changes (affected/fixed versions, patch availability, exploitation status, severity,
CVSS, workaround, mitigation, advisory status) => new version. Never overwrite historical versions.

## 9. Advisory/Vulnerability Evidence — source type/id, article id, advisory/vuln id, field
supported, observed value, bounded evidence span, source URL, pub date, discovery date,
reliability tier, extraction method, review state, created/updated. No unrestricted page copies.

## 10. Vendor/Product — reuse existing entity structures; no duplicate vendor model. Affected-
product: advisory, vulnerability, vendor entity, product entity, version start/end, inclusive/
exclusive boundaries, exact affected version expression, fixed version expression, CPE, source,
review state. Preserve exact version expression; don't infer semantic ranges; don't claim
unspecified version affected.

## 11. CVSS/Severity — vuln, version, vector string, base score, base severity, temporal/
environmental only when supplied, source, source type, pub time, review state. Support 2.0/3.0/3.1/
4.0. Validate score ranges + vector conservatively. Don't recalc/replace authoritative scores
unless tested CVSS lib + explicitly marked calculated. On disagreement preserve all, record
conflict, select display via documented priority, show source. CVSS != exploitation probability.

## 12. CWE/CPE — CWE: id, name (only from versioned local dataset/authoritative), source, review
state. CPE: validate conservatively, preserve original string, don't invent CPEs from names, don't
claim full coverage from partial CPE.

## 13. Exploitation/KEV — states: unknown, no known exploitation reported, reported exploitation,
confirmed active, CISA KEV listed, disputed. Don't convert PoC->active, or possible->observed.
KEV: CVE, vendor/project, product, vuln name, date added, short description, required action, due
date, ransomware campaign use, notes, catalog version, source URL, retrieval time. KEV
authoritative for KEV membership only.

## 14. CISA KEV Connector — official source, HTTPS, SSRF validation, timeout+size limits,
content-type validation, top-level structure validation, record catalog version, bounded batches,
idempotent upserts, preserve prior observations, record run+attempts, partial failures, avoid
duplicates, don't erase removed/changed vulns. Fixtures for tests (no live dependency).

## 15. NVD Connector — current official NVD API, documented behavior, no hardcoded secrets,
works without API key conservatively, optional server-side API key via env (never to frontend).
Date-window sync, pagination, resume checkpoints, rate limiting, retry+backoff+jitter, HTTP 429,
partial recovery, idempotent, last-modified, CVE status, description w/ language, CVSS by
source/version, CWE, CPE configs, reference URLs, run metrics. Bounded windows; no full-history
foreground download. Fixtures+mocked HTTP for tests.

## 16. Vendor Advisory Intake — via existing source system (RSS/Atom, safe HTML, manual URL,
manual entry, future API). Deterministically identify candidates via CVE mentions, vendor
advisory ids, bulletin structure, patch/fixed-version terms, classification categories,
authoritative source identity. Don't treat every CVE-mentioning article as vendor advisory.
Create candidates with review states when uncertain.

## 17. Deterministic Advisory Extraction — advisory identifier, CVEs, vendor, product, affected
version phrases, fixed version phrases, patch availability, workaround, mitigation, CVSS
vectors/scores, CWE ids, exploitation-status phrases, pub/update dates. Preserve exact text,
bounded context, source field, rule version, review state. Uncertain parsing -> raw phrase +
unresolved candidate + review.

## 18. Source Priority/Conflicts — priority: 1 vendor advisory, 2 CISA KEV (KEV+action), 3 NVD,
4 CERT/authority, 5 established vendor research, 6 secondary, 7 unknown. Priority != delete lower
evidence. On conflict: preserve both, record conflict, mark disputed or select display via rules,
show provenance, permit review, don't combine incompatible ranges/scores.

## 19. Sync Runs — reuse existing run patterns. Track: connector, source, sync type, date window,
cursor/checkpoint, idempotency key, state, start/completion, fetched/created/updated/unchanged/
failed, retry count, error code, sanitized summary. States consistent with existing. Checkpoints
in PostgreSQL.

## 20. Idempotency/Outbox — existing outbox. Identity: connector, source, dataset revision/date
window, cursor/page, config version, refresh revision. Pending/processing->existing; completed->
existing unless refresh; failed->retryable; duplicate Celery delivery doesn't duplicate records;
refresh->traceable revision; historical observations remain. No Celery task IDs as business id.

## 21. Background Processing — tasks: sync KEV, bounded NVD window, process one candidate, process
pending candidates, reprocess after rule change, reconcile stale runs, schedule jobs. Low
concurrency. Sequential: create/claim run, retrieve via safe HTTP, validate, parse, normalize ids,
persist observations, update canonical per priority, record conflicts, metrics+checkpoint,
complete.

## 22. Scheduling — Beat. KEV daily; NVD bounded periodic; vendor feeds existing schedules;
historical backfill manual. UTC, no dup runs per slot, limited jitter, no unlimited catch-up after
pause, at most one overdue run per connector, persisted checkpoints, respect paused/disabled.
Document schedules don't run while paused.

## 23. API — vulnerabilities: GET /vulnerabilities, /{id}, /by-cve/{cve}, /{id}/advisories,
/{id}/affected-products, /{id}/cvss, /{id}/evidence, /{id}/conflicts. Filters: CVE, vendor,
product, severity, CVSS range, CWE, KEV, exploitation, ransomware, pub date, last modified, review
state, source. Advisories: GET /advisories, POST /advisories/manual-entry, GET/PATCH /{id},
/{id}/versions, /{id}/evidence, /{id}/reprocess, /{id}/confirm, /{id}/reject. Sync: GET
/advisory-sync/runs, /{run_id}, POST /cisa-kev, /nvd, /runs/{id}/retry, /cancel. NVD requires
bounded date ranges + validated limits; async responses. Review/conflict: confirm extracted
products, reject candidates, select preferred value, mark conflict resolved, add note, preserve
audit. Review must not delete source observations.

## 24. Article/Entity Integration — article detail exposes linked vulnerabilities, advisory
candidates, confirmed advisories, CVEs, vendors, products, exploitation observations. Existing
CVE entities link to canonical vuln record (no parallel identities). Avoid N+1.

## 25. Frontend — vulnerability list (CVE, title, vendor, product, severity, selected CVSS+source,
KEV, exploitation, pub/modified). Advisory list/detail, sync runs, review workflows. Preserve
visual system.
