# Milestone 2 — Automated Source Collection

Target coding agent: OpenCode
Project: Automated Cyber Threat Intelligence Research & Reporting Platform
Project root: /data/cti-platform
Current milestone: Automated Source Collection
Runtime: InstaBox Free, Debian Linux, Docker Engine, Docker Compose
Local access: Windows 10 through WSL2
Architecture: Existing Modular Monolith

> NOTE: This file was reconstructed by the agent from messages received over chat.
> Sections 1-15 are captured. Section 16 (Idempotency and Transactional Outbox)
> and any later sections were truncated and must be appended by the user.

## 1. Current Project Status
Foundation Milestone implemented and tested. Includes FastAPI backend, PostgreSQL,
SQLAlchemy models, Alembic migrations, versioned REST API, Redis, Celery worker,
Celery Beat, transactional outbox, idempotency, generation/execution state,
safe local file storage, SSRF protection foundation, Next.js frontend, Docker
Compose, health checks, automated tests, documentation.
Treat as starting point but verify the repository. Do not rebuild Foundation. Do
not create a second application or re-scaffold. Extend while preserving existing
functionality.

## 2. Locked Architecture and Decisions (must not change)
- Modular Monolith, one repository, one FastAPI backend, one Next.js frontend.
- PostgreSQL system of record; Redis as Celery broker/runtime; Celery workers;
  Celery Beat for scheduled work.
- SQLAlchemy 2.x and Alembic; UUID PKs; UTC timestamps.
- PostgreSQL full-text search initially; no vector database.
- Local persistent storage under /data project environment.
- Preserve DB constraints, transactions, idempotency, transactional outbox.
- Celery is at-least-once, not exactly-once.
- PostgreSQL and Redis private to Docker network.
- Resource consumption suitable for 4 vCPU / 8 GiB RAM.
- One AI provider/model only after selected; no multi-agent, LangGraph, or
  orchestration framework; do not use OpenCode credentials as app credentials.
- AI provider NOT selected; AI integration NOT part of this milestone.

Approved hybrid source strategy:
1. Official APIs where available.
2. RSS/Atom feeds where available.
3. Safe website collection as fallback.
4. Manually submitted URLs.
5. Manual article entry.

## 3. Source of Truth
Priority: (1) actual repo + applied migrations, (2) latest PROMPT.md,
(3) current docs, (4) earlier blueprints. Inspect/test/reuse existing
functionality; do not create competing implementations. If a change would alter a
locked decision, do not implement; record as blocker requiring user approval.

## 4. Mission
Functional, secure, observable, tested Automated Source Collection. Support:
RSS collection, Atom collection, safe HTML article collection, manual URL
submission, manual article entry, scheduled collection, manual triggers,
collection run monitoring, attempt history, bounded retries, URL normalization,
content fingerprinting, exact duplicate prevention, similarity-based duplicate
candidate detection, article provenance, source reliability metadata, frontend
management/monitoring, automated tests, updated documentation.

## 5. Scope Exclusions
No AI integration/classification/extraction/summaries/research/report/DOCX;
no vector search/embeddings/multi-agent; no headless browser or JS-rendered
crawling; no full-site crawling; no paywall/CAPTCHA/auth bypass; no malware
sample download; no collected script execution; no advanced entity correlation
or advisory sync; no notifications/distribution. Do not fake AI results.

## 6. Phase 1 — Repository and Environment Inspection
Inspect cwd, git status/commits, app structure, models/migrations, routers,
services, Celery tasks/schedules, outbox, idempotency, SSRF, frontend, tests,
Docker/Compose versions, container status, CPU/mem/disk, Docker storage. Run
baseline validation: Compose config, migrations, backend tests, frontend lint/
type check, frontend build, health endpoint, PostgreSQL connectivity, Redis
connectivity, Celery registration. Preserve uncommitted user changes. Produce a
short architecture-impact assessment classifying each change as: extension,
new module, DB migration, API extension, frontend extension, test addition, or
operational/doc update.

## 7. Source Management
Extend existing source model/API. Fields: name, source type, base URL, feed URL,
enabled, operational status, reliability tier, default language, collection
interval, request timeout, max response size, robots policy, last collection
time, next collection time, consecutive failure count, last error code, last
error time, created/updated. Types: RSS, ATOM, WEBSITE, API, MANUAL (API
representable even if connectors deferred; do not claim unimplemented work).
States: ACTIVE, PAUSED, DEGRADED, DISABLED. Temp failure must not immediately
disable. Reliability tiers: authoritative, established publisher, secondary,
unknown. Reliability is source context, not a truth score.

## 8. Collection Runs and Attempts
Use existing collection_jobs where appropriate; add separate execution entity if
runs not correctly represented. Each run records: source, optional scheduled job,
trigger type, execution status, idempotency identity, scheduled time, start/
completion times, items discovered/created/updated, exact duplicates, failed
items, structured error code, sanitized error summary, created/updated. Triggers:
SCHEDULED, MANUAL, URL_SUBMISSION, MANUAL_ENTRY, RETRY. States compatible with
Foundation model; extend only for partial completion. Each attempt records:
collection run, attempt number, attempt status, requested URL, final validated
URL, HTTP status, content type, response size, duration, redirect count, start/
completion, structured error code, sanitized message, retryable flag. Do not
store credentials/auth headers/cookies/unsanitized sensitive headers.

## 9. Article Storage and Provenance
Extend existing article model without destroying records or established identity
rules. Fields: source ref, canonical URL, normalized URL, URL fingerprint, title,
author (if available), language, publication date, discovery date, last observed
date, publisher, extracted excerpt, normalized text, content fingerprint, word
count, processing status, justified JSONB metadata, created/updated. Unknown data
stays unknown; do not invent authors/dates/threats/attribution/orgs/techniques/
CVEs/geography. Article observation: article, source, collection run, observed
URL, feed entry id, first/last observed, observation count, source metadata.
Re-finding updates observation/last-seen without duplicate articles. Different
publishers remain separate evidence.

## 10. URL and Content Deduplication
Deterministic URL normalization: lowercase scheme/host, safe IDN, remove
fragments, remove default ports, consistent empty-path/trailing-slash, safe
percent-encoding, sort query params, remove approved tracking params (utm_*,
fbclid, gclid), preserve content-affecting params, reject overly long URLs.
url_fingerprint = SHA-256(normalized_url). Content canonicalization: safe decode,
normalize Unicode, strip markup, normalize whitespace, preserve CVEs/IPs/hashes/
dates/versions, avoid meaning-changing normalization.
content_fingerprint = SHA-256(canonical_content). Use DB constraints and
transactions to prevent race duplicates; Python checks insufficient. Exact dup
behavior: same normalized URL updates observation/last-seen; identical content
via another URL should not create duplicate content; repeated delivery must not
duplicate; provenance preserved.

## 11. Similarity-Based Duplicate Candidates
Local, deterministic; no AI/embeddings/vector DB. Techniques: SimHash, MinHash,
token shingles, title+content similarity. Store candidate relationships, do not
auto-merge. Candidate record: first article, second article, method, score,
review state, creation time, optional review time. Canonical pair ordering (A-B ==
B-A). Limit comparisons: publication window, language, min content length,
candidate count, recent window. Document thresholds/trade-offs.

## 12. RSS and Atom Processing
Support RSS 2.0 and Atom. Handle: feed title/metadata, entry URL, GUID/Atom id,
entry title, author, pub/update dates, summary/content, canonical URL, missing
optional fields, malformed entries, empty feeds, malformed feeds, HTTP redirects,
ETag, Last-Modified, 304 Not Modified. Malformed entry should not fail whole feed.
Preserve publication time separately from discovery time. Do not depend on live
external feeds for deterministic tests; use local fixtures.

## 13. Safe Website Collection
Collect server-rendered HTML article pages; no JS execution. Controlled HTTP
client: app User-Agent, connection/read/total timeouts, redirect limit, response
streaming, size enforcement, Content-Type allowlist, conservative pooling, global
+ per-host concurrency limits, rate limiting, bounded retries, exponential backoff
with jitter. Deterministic metadata extraction from trusted structural locations
(canonical link, Open Graph, JSON-LD/Schema.org, HTML title, meta description,
article element, main-content fallback), treating values as untrusted. Do not
execute anything from HTML/JSON-LD/metadata/text.

## 14. SSRF and Download Security
Use/extend existing SSRF protection; no second validator. Validate: initial user
URLs, source URLs, feed URLs, feed entry URLs before retrieval, every redirect
target, feed-discovery candidates. Only HTTP/HTTPS. Reject: embedded creds, empty
host, invalid hostname, localhost, loopback, private, link-local, multicast,
unspecified, reserved targets, cloud metadata, unsupported schemes, hosts that
resolve to restricted addresses. Validate all resolved addresses; revalidate every
redirect. Default max response size ~5 MiB for HTML/feeds with hard app-level max.
Reject unsupported content types; no executables/archives/office/PDF/binary.
Sanitize errors before returning via API.

## 15. Retry Policy
Bounded retries; default max 3 for retryable transport failures. Retry: temp
connection failure/reset, temp DNS failure, timeout, HTTP 429 (respect Retry-After
where safe), 502, 503, 504. Do NOT retry: invalid URLs, SSRF rejection,
unsupported schemes/content types, size violations, deterministic parse failures,
most 4xx, explicitly disabled sources. Record every attempt. No runs stuck in
PROCESSING; stale-run recovery with bounded lease/timeout.

## 16. Idempotency and Transactional Outbox
[TRUNCATED - to be appended by user]

## 16. Idempotency and Transactional Outbox (continued)
Creating a collection run:
1. Begin DB transaction. 2. Determine canonical request identity. 3. Return existing
pending/processing run for identical request. 4. Return existing completed result
unless explicit refresh. 5. Create new revision/run for explicit refresh. 6. Persist
run + outbox event atomically. 7. Commit. 8. Outbox dispatcher enqueues Celery task.
Worker must: claim run safely; check current DB state; avoid reprocessing completed
runs; handle repeated Celery delivery safely; preserve stored items on partial
failure; update attempt/run states transactionally; never use Celery task ID as
business identity.

## 17. Scheduling
Use existing Celery Beat. Scheduled collection: select enabled due sources; UTC;
avoid duplicate runs per source+slot; deterministic next collection time; limited
jitter to prevent bursts; respect paused/disabled sources; idempotent scheduler.
After InstaBox pause: do NOT create a run per missed interval; at most one overdue
run per eligible source; calculate next future schedule; avoid catch-up burst.
Document that scheduled collection cannot run while machine is paused.

## 18. API Requirements
Sources: GET/POST /api/v1/sources; GET/PATCH /api/v1/sources/{id};
POST /{id}/enable, /{id}/pause, /{id}/collect, /sources/discover-feed (bounded,
no whole-domain crawl).
Collection runs: GET /api/v1/collection-runs; GET /{run_id};
GET /{run_id}/attempts; POST /{run_id}/retry; POST /{run_id}/cancel.
Intelligence intake: POST /api/v1/intelligence/submit-url (async, returns without
waiting); POST /api/v1/intelligence/manual-entry (passes normalization, fingerprint,
dedup, provenance).
Articles: GET /api/v1/articles; GET /{id}; GET /{id}/observations;
GET /{id}/duplicate-candidates. Listing supports: validated pagination, max page
size, source filter, language filter, publication date range, discovery date range,
status filter, validated sorting, PG full-text search. No stack traces/secrets.

## 19. Frontend Requirements
Sources page: name, type, status, reliability tier, interval, last collection, next
collection, consecutive failures; actions: create, edit, enable, pause, trigger
collection, discover feed.
Intelligence Feed: title, publisher/source, pub time, discovery time, language,
provenance, duplicate-candidate indication; search, filters, pagination, article
detail, observation history, URL submission, manual entry; no AI summaries.
Jobs/Activity: collection runs, trigger, source, state, start/completion, item
counts, error summary, attempt history; retry/cancel where state allows.
All pages: loading/empty/success/validation/backend-error states; responsive. No
decorative controls without functioning backend action.

## 20. Database Migration
New Alembic migration; do not rewrite/squash Foundation migrations. Validate:
upgrade from Foundation schema; upgrade from empty DB through all migrations;
FKs; unique constraints; check/enum behavior; idempotency identities; article
fingerprint constraints; observation constraints; canonical duplicate-pair
constraints; required indexes (source scheduling, run status/time, article pub/
discovery dates, URL/content fingerprints, observations, duplicate candidates,
full-text search).

## 21. Testing Requirements
Deterministic tests (no public internet; mock DNS/HTTP). URL/content: normalization,
tracking removal, query ordering, Unicode/IDNA, fragment removal, fingerprint
stability, content canonicalization, technical token preservation. Security:
localhost/IPv4 loopback/IPv6 loopback/private v4/private v6/link-local/cloud
metadata/unsupported scheme/embedded creds/hostname resolving private/redirect
public->private/excessive redirects/oversized response/unsupported content type.
Feeds (local fixtures): valid RSS, valid Atom, empty, missing title, missing pub
date, duplicate GUID, duplicate URL, identical content different URLs, malformed
entry, malformed feed, ETag, Last-Modified, 304. Idempotency/concurrency: identical
requests same active run; completed returns result; refresh creates revision;
duplicate Celery delivery no dup articles; concurrent inserts protected; run+outbox
atomic; completed not reprocessed; failed retry no corruption; stale runs reconciled.
API: source CRUD, state actions, manual trigger, feed discovery validation, URL
submission, manual entry, run listing/details, attempt listing, retry/cancel rules,
article listing, filtering, pagination limits, invalid sort, sanitized errors.
Frontend: lint, type check, tests, build; validate Sources/Feed/Jobs pages.

## 22. Resource Constraints
Suitable for InstaBox Free. One Celery worker; concurrency 1 unless justified; low
global collection concurrency; per-host concurrency 1 default; conservative pools;
bounded response sizes; no browser container/local LLM/vector DB/extra infra. Do not
store complete raw responses by default (store normalized content, metadata,
fingerprints, provenance).

## 23. Documentation
Update README/ARCHITECTURE/DATABASE/API/DEVELOPMENT; add COLLECTION.md if helpful.
Document: collection architecture, source types, source creation, manual collection,
URL submission, manual entry, scheduling, retry rules, idempotency, outbox flow,
provenance, exact dedup, similarity candidates, SSRF, redirect validation, response
size, content-type limits, test/container commands, monitoring, pause recovery,
known limitations, deferred functionality. Match actual env (Win10+WSL2 access,
InstaBox Debian, Docker in InstaBox, root /data/cti-platform, no Docker Desktop).

## 24. Required Execution Order
1 inspect env; 2 baseline validation; 3 architecture-impact assessment; 4 design
model extensions; 5 implement/validate migration; 6 SSRF+safe HTTP; 7 URL/content
normalization; 8 RSS/Atom; 9 HTML extraction; 10 exact dedup+provenance; 11
similarity candidates; 12 runs+attempts; 13 outbox+Celery; 14 scheduling+stale
recovery; 15 API; 16 frontend; 17 backend tests; 18 frontend validation+build;
19 Docker Compose+health; 20 bounded e2e smoke; 21 measure resources; 22 docs;
23 final report. Record failures honestly; preserve recoverable state; continue
automatically unless user input genuinely required.

## 25. Definition of Done
Existing Foundation still works; migration upgrades schema; RSS/Atom sources
creatable; manual collection triggerable; scheduled collection idempotent; feeds
processed async by Celery; safe HTML collection works; URL submission async; manual
entry works; provenance retained; exact dup no duplicate articles; independent
publishers not merged; similarity candidates stored; runs/attempts visible via API;
frontend pages work; bounded retry; duplicate delivery safe; SSRF tests pass;
redirects to restricted rejected; oversized stopped; unsupported content-type
rejected; backend tests pass; frontend lint/types/build pass; Compose validates;
containers run; PG/Redis internal; docs current; resource use recorded; no AI
integrated; no credentials committed.

## 26. Final Engineering Report
Baseline; architecture-impact; files changed; DB changes/migration; collection
pipeline; source types; dedup/provenance; security controls; Celery tasks/schedules;
API endpoints; frontend pages/actions; commands executed; backend test results;
frontend test/build; migration validation; Compose/container validation; resource
use; persistence/pause-recovery; known limitations; deferred functionality; blockers.
Mark features: implemented+tested / implemented not fully tested / not implemented /
blocked. Do not claim a test passed unless executed and verified.
