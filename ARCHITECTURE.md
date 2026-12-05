# Architecture

## Overview

The platform is a **modular monolith** (PROMPT.md section 7). A single FastAPI
application is organized into cohesive internal modules rather than split into
microservices. This keeps deployment simple within InstaBox Free constraints while
preserving clear separation of concerns.

```
┌─────────────┐   HTTP    ┌──────────────────────────┐
│  Next.js    │ ────────► │  FastAPI Backend          │
│  Frontend   │           │  (api / services / ...)    │
│  :3000      │           │  :8000                    │
└─────────────┘           └────────────┬──────────────┘
                                       │
                        ┌──────────────┴───────────────┐
                        │                              │
                 ┌──────▼──────┐              ┌────────▼────────┐
                 │ PostgreSQL  │              │ Redis           │
                 │ (entities)  │              │ (broker/backend)│
                 └──────▲──────┘              └────────▲────────┘
                        │                              │
                        │        ┌─────────────────────┴──────────┐
                        └────────┤ Celery Worker + Beat           │
                                 │ (collection/research/generation)│
                                 └────────────────────────────────┘
```

## Backend modules

| Module | Responsibility |
|---|---|
| `app/api/` | HTTP routers (health, sources, articles, research, reports, jobs) |
| `app/models/` | SQLAlchemy 2.x ORM models and enums |
| `app/schemas/` | Pydantic request/response validation |
| `app/services/` | Domain logic: fingerprinting, file storage |
| `app/security/` | URL validation / SSRF protection |
| `app/ai/` | Provider-independent AI interface (fail-closed) |
| `app/services/reports/` | Declarative template schema, renderer, content builder, charts, generator |
| `app/workers/` | Celery app, task registration, outbox processing |
| `app/db/` | Engine, session management, declarative base |

Milestone 3 added `app/models/intelligence/` and `app/services/intelligence/`
(classification, extraction, entity resolution). Milestone 4 added
`app/models/advisories/` and `app/services/advisory/` (canonicalization, advisory
extraction, CISA KEV + NVD connectors, ingestion, sync orchestration).

## Data integrity and deduplication

Duplicate prevention is enforced at the **database level**, not only in Python
(PROMPT.md section 6):

- **Articles:** normalized-URL fingerprint (unique partial index) + content
  SHA-256 fingerprint. Independent reporting of the same incident remains
  separate evidence.
- **Research tasks:** canonical fingerprint over type/topic/scope/dates/language/
  depth. Pending/processing tasks return the existing record; completed tasks
  return results unless refreshed; failed tasks can retry; refresh creates a new
  revision.
- **Reports:** generation identity over research task+revision, type, language,
  template+version, and document revision.
- **Vulnerabilities:** canonical uppercase CVE with a unique constraint; rejected
  and reserved states are preserved, never discarded.
- **Advisories:** canonical identity over (publisher, advisory_id) with immutable
  versioned content; a content-hash fingerprint produces a new version on any
  material change without overwriting history.
- **Source observations:** every per-source claim (CVSS, severity, exploitation,
  description) is stored separately so conflicting sources remain traceable.

Fingerprints are produced in `app/services/fingerprint.py` and enforced by
unique/partial indexes in the schema.

## Transactional outbox

Generation requests and events are persisted atomically with state changes in the
`outbox_events` table, then drained by a periodic Celery beat task
(`process-outbox-events`, every 30s). Workers:

- Claim events (`pending` → `processing`), recording attempts.
- Avoid reprocessing completed events.
- Move events past `max_attempts` to `dead_letter`.

Celery provides **at-least-once** delivery; the outbox + idempotency keys provide
application-level safe handling, not guaranteed exactly-once execution.

## AI integration

`app/ai/` defines a **provider-independent** interface (`AIService`) covering
classification, entity extraction, analysis, research synthesis, report writing,
and content validation. The current default is `NullAIService`, which
**fails closed** — any AI operation raises `AINotConfiguredError` rather than
producing ungrounded content.

Constraints honored:
- One provider, one model, once configured.
- No multi-model execution, no multi-agent orchestration, no LangGraph.
- No CTI AI credentials are stored or used until a provider is selected.

The coding agent's own model credentials (`opencode.json`) are entirely separate
from application AI configuration and are never exposed to the app containers.

## Document generation

`app/services/reports/` implements deterministic DOCX generation with
**python-docx**. Templates are declarative data (never code) validated against a
closed allowlist schema; each template version is snapshotted immutably. Rendering
maps a validated, stored `ResearchSynthesis` into typed blocks — cover page, TOC
field, headers/footers with page-number field codes, tables, native visual
summaries, evidence-backed citations, references, and classification markings — in
English or Indonesian. **No AI is invoked during rendering and no facts are
generated.**

Generation is asynchronous: the API persists a report plus its outbox event
atomically (202), the beat dispatcher enqueues the Celery worker, and the worker
renders → validates → computes a SHA-256 checksum → atomically finalizes the file
via `FileStorage` → records an immutable `ReportDocumentRevision`. Generation
identity (task, research revision, template version, renderer version, document
revision, config snapshot, regeneration counter) drives reuse/refresh/retry
idempotency. Approval and execution states remain separate. See
[REPORTS.md](REPORTS.md) and [DOCUMENT_TEMPLATES.md](DOCUMENT_TEMPLATES.md).

## Search

PostgreSQL full-text search is the intended initial search mechanism. No vector
database is introduced in this milestone; the model layer can be extended if
semantic search is added later.
