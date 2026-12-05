# Automated Cyber Threat Intelligence Research & Reporting Platform

A modular-monolith platform that collects cybersecurity information, classifies
threats, conducts structured intelligence research, and generates professional
reports. This repository delivers the **Foundation milestone** and the
**Automated Source Collection milestone (Milestone 2)** and the
**Intelligence Classification & Entity Foundation milestone (Milestone 3)** and
the **Security Advisory & Vulnerability Intelligence Foundation milestone
(Milestone 4)** and the **Intelligence Research, Evidence Synthesis & AI Gateway
milestone (Milestone 5)**.

> **Status:** Milestones 1–5 implemented and validated. See
> [Milestone status](#milestone-status) for what is working versus deferred.

## What is implemented

- **FastAPI backend** with versioned REST API, health checks, structured logging,
  error handling, and OpenAPI documentation.
- **PostgreSQL** persistence with 9 foundation entities managed through
  **Alembic** migrations.
- **Celery** worker + beat on **Redis** with a transactional outbox and
  idempotency foundations.
- **Next.js + TypeScript + Tailwind** dashboard with navigation, API integration,
  and loading/empty/error states.
- **Docker Compose** stack, resource-aware for InstaBox Free (4 vCPU / 8 GiB).
- **Security foundations:** SSRF-protected URL validation, path-traversal-safe
  file storage, and audit logging.
- **Deduplication:** normalized URL + content fingerprinting (articles), canonical
  fingerprints (research, reports, advisories) enforced by database constraints.
- **Vulnerability & advisory intelligence:** canonical CVE records, versioned
  advisories, source-attributed CVSS/CWE/CPE, CISA KEV + bounded NVD sync with
  persisted checkpoints, and conflict-preserving source evidence.

## Architecture

Modular monolith: a single deployable backend organized into internal modules
(`api`, `models`, `services`, `workers`, `ai`, `security`), a PostgreSQL database,
Redis for background processing, and a Next.js frontend. Long-running work runs in
Celery so API requests never block on processing.

See [ARCHITECTURE.md](ARCHITECTURE.md) for details.

## Quick start

Prerequisites: Docker Engine + Docker Compose on the InstaBox machine.

```bash
cd /data/cti-platform
cp backend/.env.example backend/.env   # if not already present
docker compose up -d --build
```

- Frontend (browser): http://localhost:3000
- API: reached same-origin through the frontend proxy at `/api/backend/*`.
  (For interactive Swagger/ReDoc, reach the backend on the Docker/internal
  network or an SSH tunnel — the proxy is intended for the app's JSON API, not
  the docs UI assets, which the backend serves from its own origin root.)

The browser only ever talks to the frontend origin. The proxy forwards API calls
to the backend over the internal Docker network (`http://backend:8000`), so the
backend, PostgreSQL, and Redis stay private. Migrations run automatically when
the backend/worker containers start.

Full environment-specific instructions (Windows 10 + WSL2 + InstaBox Free) are in
[DEVELOPMENT.md](DEVELOPMENT.md).

## Documentation

| Document | Contents |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | System design, modules, AI interface, processing |
| [COLLECTION.md](COLLECTION.md) | Source collection pipeline, dedup, SSRF, scheduling |
| [INTELLIGENCE_PROCESSING.md](INTELLIGENCE_PROCESSING.md) | Classification, extraction, entities, review |
| [SECURITY_ADVISORIES.md](SECURITY_ADVISORIES.md) | Advisory + vulnerability identity, KEV/NVD, source priority, conflicts |
| [RESEARCH.md](RESEARCH.md) | Research revisions, evidence packets, claim ledger, synthesis |
| [REPORTS.md](REPORTS.md) | DOCX generation, revisions, generation identity, approval, storage |
| [DOCUMENT_TEMPLATES.md](DOCUMENT_TEMPLATES.md) | Declarative template schema, versioning, defaults, lifecycle |
| [AI_PROVIDERS.md](AI_PROVIDERS.md) | Runtime-configurable AI gateway, credentials, admin protection |
| [DATABASE.md](DATABASE.md) | Entities, constraints, dedup strategy, migrations |
| [API.md](API.md) | Endpoints, request/response shapes, error handling |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Setup, lifecycle, recovery on InstaBox Free |

## Milestone status

**Implemented and tested (Foundation):** backend API (sources, articles, research,
templates, reports, jobs), database schema + migrations, outbox + idempotency,
file storage safety, URL/SSRF protection, frontend dashboard + pages, Docker
Compose stack.

**Implemented and tested (Milestone 2 — Automated Source Collection):** RSS/Atom
feed collection, safe HTML article collection, manual URL submission, manual
article entry, scheduled collection (idempotent + pause-recovery), collection run
& attempt monitoring, bounded retries, URL/content normalization + fingerprinting,
exact duplicate prevention, provenance observations, similarity duplicate
candidates, SSRF hardening (DNS resolution + redirect revalidation), source
management (enable/pause/collect/discover-feed), 143 backend tests.

**Implemented and tested (Milestone 3 — Intelligence Classification & Entity
Foundation):** versioned taxonomy, deterministic classification rule engine with
multi-label + primary category selection, classification evidence, confidence
bands (rule score, not probability), conservative structured extraction (CVEs,
ATT&CK IDs, indicators with defang handling), canonical entities + aliases,
article-entity mentions, conservative relationship observations with preserved
qualifiers, review workflow, processing revisions + idempotency, Celery jobs +
outbox integration, review APIs, and classification/entity/indicator review
frontend pages. 186 backend tests.

**Implemented and tested (Milestone 4 — Security Advisory & Vulnerability
Intelligence Foundation):** canonical vulnerability model (uppercase validated
CVEs, deduplicated, rejected/reserved states preserved), canonical advisories with
immutable version history and content fingerprints, source-attributed
vulnerability observations, affected products with verbatim version expressions,
CVSS 2.0/3.0/3.1/4.0 preserved per source and version, CWE and CPE observations,
patches and mitigations, exploitation-state semantics (PoC never escalated to
active), CISA KEV connector (live-validated: 1814 entries), bounded NVD
date-window connector with persisted checkpoints (live-validated), vendor advisory
intake through the existing collection pipeline, deterministic advisory
extraction, documented source-priority and conflict handling, idempotent
outbox/Celery sync jobs, 23 API endpoints, and advisory/vulnerability frontend
pages. 245 backend tests total.

**Implemented and tested (Milestone 5 — Intelligence Research, Evidence Synthesis
& AI Gateway):** immutable research execution revisions with frozen provider/model
snapshots, deterministic evidence retrieval + ranking + publisher diversity,
immutable evidence packets with bounded excerpts and citation keys, claim ledger
with evidence links, contradiction and information-gap tracking, source coverage
metrics, deterministic `ResearchSynthesis` generation, runtime-configurable
provider profiles with environment-backed credential references, DISABLED and
OpenAI-compatible adapters, admin-token-protected provider administration with
constant-time comparison and secret redaction, versioned prompt templates with
injection defenses, strict structured-output validation with AI-claim
reconciliation, review/approval workflow, research and AI-settings frontend pages,
and a new Alembic migration. 250 backend tests total.

**Implemented and tested (Milestone 6 — Professional Report Templates & DOCX
Generation):** deterministic python-docx rendering from validated research
syntheses (cover page, TOC field, headers/footers with PAGE/NUMPAGES fields,
tables, native visual summaries, evidence-backed citations, references,
classification/handling markings, document metadata) in **English and Indonesian**;
versioned immutable template snapshots with a declarative, safety-validated schema;
database-enforced default-template uniqueness; en+id default seeds for all 12
report types; immutable report document revisions with SHA-256 checksums, MIME
type, page-count estimate, and renderer version; generation-identity idempotency
(reuse/refresh/retry semantics); transactional-outbox + Celery asynchronous
generation with atomic file finalization and pre-completion validation; approval-
and execution-state separation; template lifecycle APIs (validate, create-version,
activate, retire, set-default, export); report generate/download/preview/retry/
revisions APIs; reports and templates frontend workflows; and three Alembic
migrations. 304 backend tests total.

**Live end-to-end validated:** RSS collection from a real CISA feed created 30
articles with provenance; re-collection created no duplicates; CISA URL submission
retrieved and stored an article (HTTP 200).

**Live end-to-end validated (Milestone 3):** article processing produced
multi-label classification with evidence, alias-linked entity mentions, unlinked
CVE/ATT&CK candidates pending review, and defang-preserving indicator
observations; reprocess created a new revision while preserving prior results.

**Live end-to-end validated (Milestone 4):** CISA KEV sync created 1814
vulnerabilities from catalog v2026.12.04; an idempotent repeat created 0 and
updated 1814. A bounded 2-day NVD window synced 50 records (created 2, updated
48) with terminal state persisted.

**Live end-to-end validated (Milestone 6):** an Indonesian daily brief and an
English internal research note were generated asynchronously through the
transactional outbox and Celery worker, produced valid DOCX files (~38 KB) with
matching SHA-256 checksums, downloaded via the API, and reopened with python-docx
showing localized cover/classification/section content and evidence findings.
An identical repeat request returned the same report (idempotency); an explicit
`refresh` produced a new immutable document revision.

**Implemented but not fully tested:** similarity candidate detection is
implemented and unit-tested but not exercised against a large real corpus. NVD
historical backfill at scale is implemented but not exercised beyond small bounded
windows.

**No AI provider is integrated.** Classification and extraction are deterministic.
The fail-closed `AIService` interface is preserved; a future AI provider can
supplement (not replace) the domain, evidence, review, and API models.

**Deferred milestones (deliberately not implemented):** AI provider integration,
AI classification/extraction, AI-driven research,
advanced threat entity correlation, advanced advisory
synchronization, provider-specific API connectors, JavaScript-rendered crawling,
full-site crawling, analytics/visualizations, notifications.

The AI service is intentionally a **fail-closed interface** — no provider is
integrated until one is selected and authorized (see PROMPT.md section 8). CVSS
scores are never described as exploitation probability. Advisory and vulnerability
sync is fully deterministic.
