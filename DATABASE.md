# Database

PostgreSQL 16 with UUID primary keys, UTC timestamps, and JSONB reserved for
genuinely flexible metadata. All schema changes are managed through **Alembic**
migrations — automatic table creation is never the production strategy.

## Foundation entities

| Table | Purpose | Key constraints |
|---|---|---|
| `sources` | Configured collection sources | reliability bounds, type |
| `collection_jobs` | History of collection runs | FK → sources (CASCADE) |
| `articles` | Collected intelligence articles | unique partial index on `url_fingerprint`; indexes on content/category/published |
| `research_tasks` | Research requests + results | unique index on `research_fingerprint` |
| `report_templates` | Versioned report templates | index (type, language, is_default) |
| `reports` | Generated reports + approval state | index on `generation_fingerprint`, (type, language) |
| `generation_attempts` | Background processing attempts | FKs → reports/research_tasks |
| `outbox_events` | Transactional outbox | unique partial index on `idempotency_key` |
| `audit_logs` | Audit trail | indexes on resource + created_at |

## Reserved-name handling

The `Article` model exposes flexible metadata as `extra_metadata`, mapped to a
`metadata` column. SQLAlchemy reserves `metadata` on Declarative classes, so the
attribute is renamed while the column name is preserved.

## Timestamps

All timestamps use `timestamptz` with server defaults (`now()`), storing UTC.
`created_at`/`updated_at` are provided by `TimestampMixin`.

## Migrations

Location: `backend/alembic/versions/`. Configuration reads the async
`DATABASE_URL` and runs migrations through an async engine.

```bash
# Inside the backend container (has DB access):
alembic upgrade head          # apply migrations
alembic downgrade base        # roll back
alembic revision --autogenerate -m "describe change"
```

In Docker Compose, the backend and worker entrypoints run `alembic upgrade head`
before starting the application, so migrations are applied automatically on deploy.

## Deduplication strategy

Unique and partial indexes are the authoritative dedup mechanism:

- `articles.url_fingerprint` — unique where not null (same article from multiple
  sources is not duplicated; different publishers remain separate).
- `research_tasks.research_fingerprint` — unique (canonical research identity).
- `collection_jobs.idempotency_key` — unique where not null (one active run per
  source + trigger + slot).
- `outbox_events.idempotency_key` — unique where not null (safe repeated delivery).
- `duplicate_candidates` — unique on (article_a, article_b, method) with canonical
  pair ordering so A-B and B-A cannot be separate rows.

## Milestone 2 entities

Automated source collection added:

- `sources` extended with operational fields (`base_url`, `feed_url`, `status`,
  `reliability_tier`, `default_language`, `robots_policy`, `request_timeout_seconds`,
  `max_response_size_bytes`, `next_collection_time`, `last_error_code`,
  `last_error_time`). Indexed on (`enabled`, `next_collection_time`) for scheduling.
- `articles` extended with `canonical_url`, `normalized_url`, `author`, `publisher`,
  `excerpt`, `normalized_text`, `word_count`, `last_observed_at`.
- `collection_attempts` — per-attempt HTTP/parse record (status, requested/final URL,
  HTTP status, content type, size, duration, redirect count, error code, retryable).
- `article_observations` — provenance (article, source, run, observed URL, feed
  entry id, first/last seen, observation count).
- `duplicate_candidates` — similarity-based duplicate relationships for review.

`articles.content_fingerprint` is intentionally **not** unique: identical content
may legitimately appear at different URLs (syndication); deduplication across
content is handled in the service layer with provenance preserved via observations.

The application also uses these fingerprints to implement the research/report
deduplication behavior described in ARCHITECTURE.md.

## Milestone 3 entities (Intelligence Classification & Entity Foundation)

New tables (UUID PKs, UTC timestamps, FKs, unique/partial indexes, JSONB only
where justified):

- `intelligence_taxonomies` — versioned category taxonomy (unique `version`).
- `classification_rule_sets` / `classification_rules` — versioned rule engine.
- `article_classifications` — multi-label results (score, band, primary flag,
  rule/taxonomy version, processing revision, review state). Unique on
  (article, category, revision).
- `classification_evidence` — bounded evidence spans per classification.
- `intelligence_entities` / `entity_aliases` — canonical entities + typed aliases.
  Partial unique index on (type, normalized_name) among active entities.
- `article_entity_mentions` — evidence link article↔entity (nullable entity for
  candidates). Unique on (article, normalized_text, type, field) for idempotency.
- `indicators` / `article_indicator_observations` — normalized indicators plus
  observed (defang-preserving) occurrences.
- `relationship_observations` — subject→predicate→object with qualifier and
  evidence span (no graph DB).
- `article_processing_runs` — deterministic processing identity + revision.

Applied migration: `95accdd69563_milestone3_intelligence_classification_`.

## Milestone 4 entities (Security Advisory & Vulnerability Intelligence)

New tables (UUID PKs, UTC timestamps, FKs, unique/partial indexes, JSONB only
where justified). Migration `db9947030b18_milestone4_advisory_vulnerability_`.

Canonical records:
- `vulnerabilities` — canonical CVE record. Unique `cve_id` (uppercase, syntax
  validated). Preserves rejected/reserved/disputed states; never discards a record
  because it is rejected. Aggregated display fields (`default_cvss_v3_score`,
  `default_severity`, `default_exploitation_state`) are selected by documented
  source priority.
- `advisories` — canonical advisory keyed by (publisher, advisory_id).
- `advisory_versions` — immutable versioned content with a content fingerprint.
  A material change creates a new version; history is never overwritten.

Evidence & provenance:
- `vulnerability_source_observations` — per-source claims (severity, exploitation,
  description) preserved separately so conflicting sources remain traceable.
  Unique on (vulnerability, source_type, external_id).
- `advisory_source_references` — advisory→source/article evidence links.

Structured fields:
- `affected_products` — verbatim affected/fixed version expressions (never
  inferred ranges), vendor, product, CPE if supplied.
- `cvss_records` — CVSS 2.0/3.0/3.1/4.0 preserved per (vulnerability, version,
  source); conflicting scores are never overwritten. Unique on
  (vulnerability, version, source).
- `cwe_references` / `cpe_references` — source-supplied identifiers, validated
  conservatively; CPEs are never invented from vendor/product names.
- `patch_info` / `mitigation_info` — patch availability and workaround/mitigation
  records per source.

Exploitation & sync:
- `known_exploited_entries` — CISA KEV membership (authoritative for KEV only),
  including required action, due date, and ransomware campaign use as CISA reports.
- `advisory_sync_runs` — connector, scope, state, attempt, record counters
  (seen/created/updated/failed), sanitized error.
- `advisory_sync_checkpoints` — persisted resumable cursor (PostgreSQL, not
  Redis/process memory) for bounded NVD pagination.

Idempotency identities:
- `vulnerabilities.cve_id` (unique) — one canonical row per CVE.
- `vulnerability_source_observations` (vuln, source, external_id) — duplicate sync
  delivery creates no duplicate observations.
- `advisories` (publisher, advisory_id) and `advisory_versions` (advisory, version).
- `advisory_sync_runs` (kind, scope, attempt) — retry creates a new attempt;
  identical pending/processing requests reuse the existing run.

## Milestone 5 entities (Research, Evidence Synthesis, AI Gateway)

New tables (UUID PKs, UTC timestamps, FKs, unique/partial indexes, JSONB only
where justified). Migration `e9572f27386b_milestone5_research_evidence_synthesis_`.

- `ai_provider_profiles` — runtime-editable AI provider configuration (adapter,
  base_url, model, credential_reference, enabled, active_for_new_runs, limits,
  safe_parameters allowlist, capability/data-policy flags, last health status).
  No credentials stored.
- `research_executions` — immutable research revision per task; freezes a
  provider/model snapshot and prompt-template version; review state and usage.
  Unique (task, revision).
- `research_synthesis` — canonical `ResearchSynthesis` output (JSONB) per
  execution, with source (deterministic/AI) and validation warnings.
- `research_evidence_packets` — frozen bounded excerpts with provenance, rank
  score, citation_key, and diversity group. Unique (execution, item_index) and
  (execution, citation_key).
- `research_claims` — claim ledger (state, text, attribution +
  attribution_confirmed, confidence). Unique (execution, claim_id).
- `research_claim_evidence_links` — typed claim↔evidence links. Unique
  (claim, evidence, link_kind).
- `research_contradictions` / `research_information_gaps` — contradiction and gap
  tracking per execution.
- `research_source_coverage` — coverage metrics per execution.

Idempotency identities:
- `research_executions` (task, revision) — refresh creates a new revision.
- `research_evidence_packets` / `research_claims` (execution, key) — duplicate
  Celery delivery creates no duplicate packets or claims.
- `research_claim_evidence_links` (claim, evidence, kind) — no duplicate links.

Applied migration: `e9572f27386b_milestone5_research_evidence_synthesis_`.

## Milestone 6 entities (Report Templates & DOCX Generation)

New tables (UUID PKs, UTC timestamps, FKs, unique/partial indexes, JSONB only
where justified). Migrations `f7a3c91d2b44`, `c8d4e2f6a910`, `d9e5f3a7b021`.

- `report_template_versions` — immutable version snapshot per template version.
  Unique (template_id, version). Stores name, sections, formatting,
  approval_workflow, description, change_summary, `template_state`.
- `report_document_revisions` — immutable generated-document revision. Unique
  (report_id, revision) and unique `generation_identity`. Preserves research
  revision, template version, `renderer_version`, input snapshot fingerprint,
  output SHA-256, relative storage path, file name, MIME type, file size,
  page-count estimate, validation result, and provider metadata (no credentials).

Additive columns:

- `reports`: `template_version_id`, `template_version`,
  `classification_marking`, `handling_instructions`, `publication_state`,
  `generation_identity` (unique partial index), `human_document_id`.
- `generation_attempts`: `renderer_version`, `error_code`,
  `document_revision_id`.
- `report_templates`: `template_state` (`draft`/`active`/`retired`/`invalid`).

Default-template uniqueness (§11): partial unique index
`uq_template_default_per_type_lang` on `(report_type, language) WHERE
is_default = true` — at most one default per type+language, database-enforced.

Migration `d9e5f3a7b021` soft-retires superseded first-generation default slugs
(`is_default=false`, `template_state='retired'`) so the canonical Milestone 6
registry is authoritative. No rows are deleted.

Idempotency identities:
- `report_document_revisions.generation_identity` (unique) — one immutable
  revision per generation identity; refresh creates a new revision.
- `reports.generation_identity` (unique partial) — reuse/refresh semantics.
- `outbox_events.idempotency_key` (unique partial) — attempt-aware, so a failed
  generation can be retried without colliding with the original event.

Migration validation: empty-database upgrade to head, upgrade from the live M5
database, and downgrade of the M6 revisions all verified against PostgreSQL 16.
