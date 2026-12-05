# API

Base URL: `http://<backend-host>:8000`. All domain endpoints are versioned under
`/api/v1`. Interactive docs: `/docs` (Swagger), `/redoc` (ReDoc).

## Response envelope

List endpoints return a paginated envelope:

```json
{ "items": [...], "total": 42, "limit": 20, "offset": 0 }
```

IDs are returned as strings (UUIDs). Errors return a JSON `{"detail": "..."}` body
with an appropriate HTTP status.

## Health

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness: app is running |
| GET | `/ready` | Readiness: verifies database connectivity |

## Sources — `/api/v1/sources`

| Method | Path | Description |
|---|---|---|
| GET | `/` | List sources (filter: `enabled`, `source_type`) |
| POST | `/` | Create a source (URL validated against SSRF) |
| GET | `/{id}` | Get a source |
| PATCH | `/{id}` | Update a source |
| DELETE | `/{id}` | Delete a source |
| POST | `/{id}/enable` | Enable a source (status → ACTIVE) |
| POST | `/{id}/pause` | Pause a source (status → PAUSED) |
| POST | `/{id}/collect` | Trigger immediate manual collection (async, 202) |
| POST | `/discover-feed?url=...` | Bounded feed discovery on a single page |

Source types: `rss`, `atom`, `website`, `api`, `manual`.

Example create:

```bash
curl -X POST http://localhost:8000/api/v1/sources \
  -H 'Content-Type: application/json' \
  -d '{"name":"CISA","source_type":"rss","feed_url":"https://www.cisa.gov/feed","reliability_tier":"authoritative"}'
```

## Collection runs — `/api/v1/collection-runs`

| Method | Path | Description |
|---|---|---|
| GET | `/` | List runs (filter: `source_id`, `status`, `trigger`) |
| GET | `/{run_id}` | Get a run |
| GET | `/{run_id}/attempts` | List processing attempts (HTTP metadata, errors) |
| POST | `/{run_id}/retry` | Retry a failed/cancelled run (202) |
| POST | `/{run_id}/cancel` | Cancel a pending/running run |

## Intelligence intake — `/api/v1/intelligence`

| Method | Path | Description |
|---|---|---|
| POST | `/submit-url` | Submit a URL for async collection (202, returns immediately) |
| POST | `/manual-entry` | Create an article via manual entry (201) |

Manual entry passes through normalization, fingerprinting, deduplication, and
provenance handling. URL submission enqueues async work and returns without
waiting.

## Intelligence (articles) — `/api/v1/articles`

| Method | Path | Description |
|---|---|---|
| GET | `/` | List articles (filter: `category`, `status`) |
| GET | `/{id}` | Get an article |
| GET | `/{id}/observations` | List provenance observations |
| GET | `/{id}/duplicate-candidates` | List similarity duplicate candidates |

## Research — `/api/v1/research`

| Method | Path | Description |
|---|---|---|
| POST | `/` | Create a research task (deduplicated) |
| GET | `/` | List research tasks (filter: `status`) |
| GET | `/{id}` | Get a research task |

Research types: `topic`, `threat`, `incident`, `malware`, `apt`, `campaign`,
`vulnerability`, `advisory`, `actor`. Depth: `quick`, `standard`, `deep`.

Dedup behavior: identical pending/processing requests return the existing task;
completed tasks return stored results unless `refresh: true`; failed tasks can
retry.

## Report templates — `/api/v1/report-templates`

| Method | Path | Description |
|---|---|---|
| GET | `/` | List templates (filter: `report_type`, `language`) |
| POST | `/` | Create a template |
| GET | `/{id}` | Get a template |

Approval workflows: `automatic`, `review_required`, `approval_required`.
Only one `is_default` template per (report_type, language).

## Reports — `/api/v1/reports`

| Method | Path | Description |
|---|---|---|
| GET | `/` | List reports (filter: `status`, `approval_status`) |
| POST | `/` | Create a report generation request |
| GET | `/{id}` | Get a report |
| POST | `/{id}/approval` | Approve or reject a report |

Approval action body:

```json
{ "action": "approve", "reviewer": "analyst@example.com", "notes": "Looks good" }
```

## Jobs and activity — `/api/v1/jobs`

| Method | Path | Description |
|---|---|---|
| GET | `/collection` | Collection job history |
| GET | `/generation` | Generation processing attempts |
| GET | `/activity` | Audit activity log |

## Error handling

| Status | Meaning |
|---|---|
| 400 | Invalid identifier or malformed request |
| 404 | Resource not found |
| 409 | Conflict (e.g. duplicate, or report not awaiting review) |
| 422 | Validation error (Pydantic), including blocked SSRF URLs |
| 500 | Internal server error (details not leaked in production) |

## Security notes

- User-submitted URLs are validated against private ranges, loopback, cloud
  metadata, and restricted ports (SSRF protection).
- Generated documents and uploads are stored under a configured root with
  path-traversal protection.
- Database and Redis are not published publicly; only the frontend (3000) and
  backend (8000) are exposed.

## Intelligence Classification & Entities — Milestone 3 (§22)

All under `/api/v1`. Pagination: `limit` (max 100), `offset`. Review actions are
POST; background processing returns 202.

### Classification
| Method | Path |
|---|---|
| GET | `/classifications` (filters: category, review_state, article_id) |
| GET | `/articles/{id}/classifications?include_evidence=true` |
| POST | `/articles/{id}/process` (202) |
| POST | `/articles/{id}/reprocess` (202, new revision) |
| POST | `/classifications/{id}/confirm` |
| POST | `/classifications/{id}/reject` |
| POST | `/classifications/{id}/set-primary` |

### Processing runs
| Method | Path |
|---|---|
| GET | `/processing-runs` (filters: article_id, state) |
| GET | `/processing-runs/{run_id}` |
| POST | `/processing-runs/{run_id}/retry` |

### Entities & aliases
| Method | Path |
|---|---|
| GET/POST | `/entities` (filters: entity_type, search) |
| GET/PATCH | `/entities/{id}` |
| GET/POST | `/entities/{id}/aliases` |
| GET | `/entities/{id}/mentions` |
| GET | `/entities/{id}/relationships` |

### Mentions, indicators, relationships
| Method | Path |
|---|---|
| GET | `/articles/{id}/entity-mentions` |
| GET | `/articles/{id}/indicators` |
| GET | `/articles/{id}/relationships` |
| POST | `/entity-mentions/{id}/link` · `/reject` · `/create-entity` |
| GET | `/indicators` (filter: indicator_type, review_state) · `/indicators/{id}` |
| POST | `/indicators/{id}/confirm` · `/reject` |
| GET | `/relationships` (filters: predicate, review_state, article_id) |
| POST | `/relationships/{id}/confirm` · `/reject` |

Confidence bands and review states are documented in
[INTELLIGENCE_PROCESSING.md](INTELLIGENCE_PROCESSING.md). Errors are sanitized
(no stack traces, no unrestricted evidence text).

## Vulnerabilities & Advisories — Milestone 4 (§23)

All under `/api/v1`. Paginated with `limit` (max 100) and `offset`. List endpoints
support `sort` and `order` (validated against an allowlist; arbitrary sort fields
return 422). Synchronization triggers are asynchronous (202 Accepted).

### Vulnerabilities (§23.1)
| Method | Path |
|---|---|
| GET | `/vulnerabilities` — filters: `cve`, `severity`, `exploitation`, `source`, `kev`; `sort` (published_at, last_modified_at, default_cvss_v3_score, cve_id), `order` (asc/desc) |
| GET | `/vulnerabilities/by-cve/{cve_id}` — canonical lookup |
| GET | `/vulnerabilities/{id}` |
| GET | `/vulnerabilities/{id}/advisories` |
| GET | `/vulnerabilities/{id}/affected-products` — verbatim version expressions |
| GET | `/vulnerabilities/{id}/cvss` — all records by version and source |
| GET | `/vulnerabilities/{id}/evidence` — per-source observations |
| GET | `/vulnerabilities/{id}/conflicts` — conflicting source claims surfaced |
| GET | `/vulnerabilities/{id}/kev` — CISA KEV membership + required action |

### Advisories (§23.2)
| Method | Path |
|---|---|
| GET | `/advisories` (filters: publisher, status, review_state) |
| POST | `/advisories/manual-entry` — manual advisory + linked CVEs |
| GET/PATCH | `/advisories/{id}` |
| GET | `/advisories/{id}/versions` — immutable version history |
| GET | `/advisories/{id}/evidence` |
| POST | `/advisories/{id}/reprocess` (202) |
| POST | `/advisories/{id}/confirm` · `/reject` |

### Synchronization (§23.3)
| Method | Path |
|---|---|
| GET | `/advisory-sync/runs` (filters: kind, status) |
| GET | `/advisory-sync/runs/{run_id}` |
| POST | `/advisory-sync/cisa-kev` (202) |
| POST | `/advisory-sync/nvd` (202) — requires explicit `start`/`end`, window ≤ 7 days |
| POST | `/advisory-sync/runs/{run_id}/retry` (202) |
| POST | `/advisory-sync/runs/{run_id}/cancel` |

Sync triggers persist a run and its transactional outbox event atomically and
return 202 without enqueuing directly from the request; the outbox dispatcher
enqueues the Celery task. Retry/cancel follow the execution-state model.

### Review & conflict resolution (§23.4)
Review actions (`confirm`, `reject`, set-primary, select preferred value, resolve
conflict, add review note) mutate review state only. They never delete original
source observations; conflicting authoritative values are surfaced, not hidden.
See [SECURITY_ADVISORIES.md](SECURITY_ADVISORIES.md) for source-priority rules,
CVSS semantics, exploitation-state semantics, and conflict handling.

## Research & AI Gateway — Milestone 5 (§23)

All under `/api/v1`. Research execution is asynchronous (202). Provider-profile
mutations require the `X-Admin-Token` header (constant-time compared, server-side
only) and fail closed (503) when no admin token is configured.

### Research execution & results
| Method | Path |
|---|---|
| POST | `/research/{task_id}/execute` (202) — run deterministic pipeline |
| GET | `/research/{task_id}/executions` — immutable revision history |
| GET | `/research/{task_id}/synthesis` — canonical `ResearchSynthesis` |
| GET | `/research/{task_id}/evidence` — frozen evidence packet |
| POST | `/research/{task_id}/approve` · `/reject` — review workflow |

Existing research task CRUD (`GET/POST /research`, `/research/{id}`) is unchanged.

### AI provider administration (protected)
| Method | Path | Auth |
|---|---|---|
| GET | `/ai/providers` | none (read) |
| GET | `/ai/providers/active` | none (read) |
| POST | `/ai/providers` | `X-Admin-Token` |
| PATCH | `/ai/providers/{id}` | `X-Admin-Token` |
| POST | `/ai/providers/{id}/activate` | `X-Admin-Token` |
| POST | `/ai/providers/{id}/disable` | `X-Admin-Token` |
| POST | `/ai/providers/{id}/test` | `X-Admin-Token` |

Provider responses expose only `credential_reference` and `secret_configured`
(true/false) — never a resolved secret. Mutations fail closed (503) when no
`ADMIN_API_TOKEN` is configured; invalid tokens return 401. Provider base URLs are
SSRF-validated (https, no private/loopback hosts); violations return 422. Invalid
`credential_reference` format returns 422.

See [RESEARCH.md](RESEARCH.md) and [AI_PROVIDERS.md](AI_PROVIDERS.md) for the
research identity model, synthesis schema, source-priority rules, credential
handling, and prompt-injection defenses.

## Reports & DOCX Generation — Milestone 6 (§37)

All under `/api/v1`. Generation is **asynchronous**: the request persists the
report and its transactional outbox event atomically and returns 202; the outbox
dispatcher enqueues the Celery worker, which renders, validates, and finalizes the
DOCX atomically. Errors are sanitized (no stack traces, absolute paths, or
secrets).

### Reports
| Method | Path | Description |
|---|---|---|
| GET | `/reports` | List reports (pagination; filters: `status`, `approval_status`) |
| POST | `/reports` | Create a report record (legacy Foundation path) |
| POST | `/reports/generate` | Queue async DOCX generation (202) |
| GET | `/reports/{id}` | Get a report |
| GET | `/reports/{id}/preview` | Preview metadata (no file bytes) |
| GET | `/reports/{id}/revisions` | Immutable document revision history |
| POST | `/reports/{id}/retry` | Retry a failed generation |
| GET | `/reports/{id}/download` | Stream the completed DOCX |

`POST /reports/generate` body:

```json
{
  "template_id": "uuid",
  "report_type": "daily_cti_brief",
  "title": "optional; defaults to template name",
  "language": "en | id",
  "research_task_id": "uuid or null",
  "refresh": false,
  "classification_marking": "INTERNAL USE ONLY",
  "handling_instructions": "optional"
}
```

Idempotency: an identical pending/processing/completed request returns the
existing report; a failed request can be retried; `refresh: true` creates a new
immutable document revision. A changed template version or research revision
produces a new generation identity.

Report responses include `human_document_id`, `generation_identity`,
`template_version`, `classification_marking`, `handling_instructions`,
`publication_state`, and file metadata. Downloads return
`application/vnd.openxmlformats-officedocument.wordprocessingml.document` with a
sanitized `Content-Disposition`; only completed reports are downloadable (409
otherwise).

### Report templates
| Method | Path | Description |
|---|---|---|
| GET | `/report-templates` | List templates (filters: `report_type`, `language`) |
| POST | `/report-templates` | Create a template |
| GET | `/report-templates/{id}` | Get a template |
| GET | `/report-templates/{id}/versions` | Immutable version history |
| POST | `/report-templates/{id}/validate` | Validate against the safe declarative schema |
| POST | `/report-templates/{id}/create-version` | New immutable version (422 if unsafe) |
| POST | `/report-templates/{id}/activate` | Activate after validation (422 if unsafe) |
| POST | `/report-templates/{id}/retire` | Retire (clears default) |
| POST | `/report-templates/{id}/set-default` | Exclusive default for type+language |
| GET | `/report-templates/{id}/export` | Export declarative JSON configuration |

Template validation (§12) rejects executable/unsafe configuration — Jinja,
Python, shell, network calls, absolute paths, macros, embedded objects, SVG —
returning 422 with sanitized reasons. At most one default template exists per
(report_type, language), enforced by a database constraint.

See [REPORTS.md](REPORTS.md) for generation identity, revisions, atomic
finalization, validation, approval workflow, and safe downloads, and
[DOCUMENT_TEMPLATES.md](DOCUMENT_TEMPLATES.md) for the template schema and
versioning.
