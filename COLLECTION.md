# Collection Architecture (Milestone 2 — Automated Source Collection)

This document describes the automated source collection subsystem added to the
CTI platform. It extends the existing Modular Monolith without changing any
locked architectural decision.

## Pipeline overview

```
Source (RSS/Atom/Website)
        │  create_run()  ──► CollectionJob (PENDING) + OutboxEvent  (atomic)
        ▼
Celery Beat  ──► schedule_collections()  ──► select due sources, create runs
Celery worker ──► run_collection(run_id)
        │
        ├─ claim_run()            (refuses completed / actively-running runs)
        ├─ SafeHTTPClient.fetch() (SSRF-hardened, bounded)
        ├─ feed_parser / html_extractor
        ├─ ingest_item()          (normalize → fingerprint → dedup → provenance)
        └─ complete_run() + update_source_after_run()
```

## Supported source types

| Type | Target URL | Notes |
|---|---|---|
| `rss` | `feed_url` | RSS 2.0 via feedparser |
| `atom` | `feed_url` | Atom via feedparser |
| `website` | `base_url` | Single server-rendered HTML page (no JS) |
| `api` | `base_url` | Represented; provider-specific connectors deferred |
| `manual` | none | Populated via manual entry / URL submission |

`API` connectors and JavaScript-rendered crawling are **deferred** and must not
be presented as working.

## Source management

Sources carry operational metadata: `status` (ACTIVE/PAUSED/DEGRADED/DISABLED),
`reliability_tier` (authoritative/established/secondary/unknown), default
language, collection interval, request timeout, max response size, robots policy,
last/next collection time, consecutive failures, and last error code/time.

A temporary failure sets `DEGRADED` (never immediately `DISABLED`).

## Scheduling (§17)

`schedule_collections` (Celery Beat, every 60s):
- Selects enabled `rss`/`atom`/`website` sources that are due (UTC).
- Skips paused/disabled sources and manual/no-target-URL sources.
- Creates at most ONE overdue run per source after a long pause (no catch-up burst).
- Advances `next_collection_time` to the next future slot with limited jitter.
- Idempotent per source + schedule slot.

Scheduled collection cannot run while the InstaBox machine is paused; sources
simply become due when it resumes.

## Retry rules (§15)

Bounded: max 3 attempts for retryable transport failures (connection errors,
timeouts, HTTP 429/502/503/504). Exponential backoff + jitter. **Not retried:**
invalid URLs, SSRF rejection, unsupported scheme/content-type, size violations,
deterministic parse failures, most 4xx, disabled sources. Every attempt is
recorded in `collection_attempts`.

## Idempotency & transactional outbox (§16)

`create_run()` derives a canonical identity from business fields
(source + trigger + slot), never the Celery task ID. Identical pending/processing
requests return the existing run; completed runs return their result unless
`refresh=True` creates a new revision. The run and its `OutboxEvent` are committed
atomically; the outbox dispatcher enqueues the Celery task.

`claim_run()` refuses to reprocess completed runs and reclaims stale `RUNNING`
runs only after a lease timeout (stale-run recovery). Partial failures preserve
successfully stored items.

## Article provenance & dedup (§9/§10)

Each sighting records an `ArticleObservation` (source, run, observed URL, feed
entry id, first/last seen, observation count). Re-finding the same normalized URL
updates the observation/last-seen state rather than creating a duplicate article.
Independent publishers remain separate evidence.

- `url_fingerprint = SHA-256(normalized_url)` (unique partial index).
- `content_fingerprint = SHA-256(canonical_content)` (indexed, not unique —
  identical content at different URLs preserves provenance).
- URL normalization: lowercase scheme/host, IDNA, drop fragments + default ports,
  consistent percent-encoding/trailing slash, sorted query, remove `utm_*`/`fbclid`/
  `gclid`, preserve content-affecting params, reject over-long URLs.
- Content canonicalization: HTML unescape, Unicode NFC, control-char removal,
  whitespace collapse — preserving CVEs, IPs, hashes, dates, versions.

## Similarity candidates (§11)

Local, deterministic; no AI/embeddings/vector DB. SimHash over token shingles
(+ title Jaccard) stored in `duplicate_candidates` with canonical pair ordering
(`article_a_id < article_b_id`). Candidates are stored for review, never
auto-merged. Thresholds: content SimHash ≥ 0.90, title Jaccard ≥ 0.80, min 50 words.

## SSRF & download security (§14)

All URLs (user-submitted, source, feed, feed-entry, every redirect target, and
discovery candidates) are validated. Only HTTP/HTTPS. Rejects embedded credentials,
localhost, loopback, private, link-local, multicast, unspecified, reserved targets,
and cloud metadata. **All resolved addresses are validated (DNS-rebinding defense)
and every redirect is revalidated.** Content-Type allowlist (HTML/XHTML/XML/feeds/
JSON); 5 MiB default / hard max response size. Errors are sanitized before
returning via the API. Protections were never weakened to make live tests pass.

## Live-test limitation

A submit-url to a deliberately-fake `example.com/submitted-page` fails with
`HTTP 404` — this is correct external behavior, not a code defect. Real CISA
pages retrieved successfully (HTTP 200).

## Vendor advisory intake (Milestone 4 §16)

Vendor and security advisories are collected through the **existing** source
pipeline — no separate crawler or infrastructure was introduced. Supported intake
paths reuse the Milestone 2 mechanisms:

- Existing RSS / Atom sources (vendor and CERT feeds).
- Existing safe HTML article collection.
- Manual URL submission and manual advisory entry (`POST /advisories/manual-entry`).
- A future official vendor API connector can be added without redesign.

After collection, `extract_advisory_candidate()` (`app/services/advisory/
extraction.py`) deterministically identifies advisory candidates from an article
using: CVE mentions, vendor advisory identifiers (CVE / vendor SA / CERT IDs),
security-bulletin structure, patch and fixed-version terms, and existing
classification categories.

Conservative rules:
- A CVE mention alone does **not** make an article a vendor advisory.
- Candidates are created with a review state; uncertain parses preserve the raw
  phrase as an unresolved candidate requiring review.
- Version expressions are preserved verbatim; semantic ranges are never inferred
  unless the parser can do so safely.

`process_advisory_candidate()` (`candidate_processor.py`) then persists the
canonical advisory, its content-fingerprinted version, a source reference to the
originating article, and links CVEs to canonical vulnerability records.
