# Reports — Professional DOCX Generation (Milestone 6)

Deterministic, evidence-backed, versioned, approval-aware, and idempotent DOCX
report generation using **python-docx**. Reports are rendered from a validated,
stored research synthesis — never from live AI calls. Rendering generates **no
facts**; it lays out validated evidence.

## Report identity and revisions (§9)

- `Report` (extends the Foundation model) carries: UUID, human-readable
  `human_document_id` (`CTIR-XXXXXXXX-NNN`), report_type, language, title,
  research task, template + `template_version_id`, current `document_revision`,
  execution state (`status`), approval state (`approval_status`), publication
  state, classification marking, handling instructions, reporting period,
  publication date, and generated-file metadata.
- `ReportDocumentRevision` is an **immutable** record per generated document:
  revision number, `generation_identity`, research revision, template version,
  `renderer_version`, input snapshot fingerprint, output SHA-256 checksum,
  relative storage path, file name, MIME type, file size, page-count estimate,
  generation time, validation result, and provider metadata (no credentials).
  **A prior generated revision is never overwritten** — explicit regeneration
  creates a new revision.

## Generation identity and idempotency (§10)

`report_generation_identity()` hashes: research task ID, research revision ID,
report type, language, template ID, template version, renderer version, document
revision, approved configuration snapshot, and explicit regeneration counter.

Behaviour:

| Request | Result |
|---|---|
| Identical pending | returns the existing generation |
| Identical processing | returns the existing generation |
| Identical completed | returns the existing document |
| Failed | retryable via `POST /reports/{id}/retry` |
| Explicit `refresh: true` | new document revision (new identity) |
| Changed template version | new identity |
| Changed research revision | new identity |

Duplicate outbox or Celery delivery never creates duplicate files or records
(idempotent render + unique generation identity). **Celery task IDs are not
business identities.**

## Template schema (§12) and versions (§11)

Templates are **declarative data, never code**. `validate_template_config()`
rejects Jinja/Python/shell expressions, network calls, absolute paths, macros,
embedded objects, and SVG. Section types, sources, formatting keys, fonts, colors,
and conditional operators are all closed allowlists. A template cannot be
activated if validation fails (fail-closed).

`ReportTemplateVersion` is an immutable snapshot per template version. Editing an
active template via `create-version` preserves the prior snapshot and creates a
new version. At most one default template exists per (report_type, language),
enforced by a **database partial unique index**.

## Default templates (§13)

Idempotent Alembic seeds create active defaults for **all 12 report types in both
English (en) and Indonesian (id)**. Superseded first-generation slugs from the
Foundation seed are soft-retired (never deleted).

## Supported report types (§5)

`daily_cti_brief`, `internal_research_note`, `weekly_cti_report`,
`master_cti_report`, `malware_analysis`, `apt_intelligence`,
`threat_actor_profile`, `cyber_campaign_analysis`,
`cybersecurity_incident_report`, `security_advisory_report`,
`vulnerability_intelligence_report`, `ai_driven_threat_research`. All share
reusable section renderers — no per-type rendering code.

Default approval policy (configurable, not hardcoded): Daily Brief and Internal
Research Note are **automatic**; all others are **review required**.

## Indonesian and English rendering (§16)

Language affects section titles, labels, date formats, table headings, captions,
confidence terminology, and the classification notice. Rendering performs **no
machine translation** — content comes from the matching-language synthesis.
Unknown sections render an explicit "insufficient information" notice (§14).

## DOCX component architecture (§17–§22)

Reusable components: page setup/margins, heading hierarchy, body typography,
headers/footers with **PAGE/NUMPAGES field codes**, cover page, **TOC field**,
tables (header-row shading, accessible contrast), **native visual summaries**,
citations (`[CIT-001]`), references, classification markings, and document
metadata. Professional, neutral palette; safe font allowlist with fallbacks.

- **Cover page** (§18): title, type, document ID, revision, reporting period,
  publication date, classification marking, handling instructions. No logo is
  invented; text-only cover when none is configured.
- **TOC** (§20): a Word TOC field is inserted where configured. Word may need to
  update fields on open; validation does not depend on the TOC being populated.
  LibreOffice is **not** used.
- **Charts** (§22): rendered **natively** as shaded-bar tables from stored data —
  dependency-free (no matplotlib), bounded to 12 bars, always with a title,
  labels, and a data-source note. No values are invented.
- **Indicators** are rendered conservatively; no active hyperlinks for harmful
  URLs. ATT&CK IDs render exactly as observed; names only when locally validated.

## Citations and references (§25)

Every factual section resolves to stored evidence via `CIT-NNN` keys. Reference
entries resolve to immutable evidence items; URLs come from stored evidence;
duplicates are normalized; ordering is deterministic; unknown dates remain
unknown. Numbered reference style.

## Storage and atomic generation (§28–§30)

Files live under the existing safe local storage at
`reports/{report_type}/{report_id}/revision-{n}.docx`. Paths are stored relative
in PostgreSQL and resolved only through `FileStorage` (path-traversal safe). The
workflow: build DOCX in memory → validate → compute checksum/size → **atomically
write** via temp + `os.replace` → persist revision metadata → mark complete →
emit an audit event. A failed generation preserves prior revisions, records a
sanitized error, and permits idempotent retry.

## DOCX validation (§30)

Before completion the file must be non-empty, open as a ZIP, reopen via
python-docx, and contain non-empty paragraphs. Size and SHA-256 are recorded.

## Approval workflow (§31)

Execution state (`pending`/`processing`/`completed`/`failed`/`cancelled`) stays
separate from approval state (`not_required`/`pending_review`/`approved`/
`rejected`). Automatic types become available after technical validation;
review-required types enter `pending_review`. Approval/rejection does not alter
the file; changes after rejection require a new revision.

## Generation attempts (§32)

`GenerationAttempt` records attempt number, worker task ID (operational only),
start/completion, state, `renderer_version`, and structured/sanitized error info.
Never stored: credentials, full prompts, private evidence, arbitrary absolute
paths, or unsanitized traces.

## APIs (§37)

Reports: `GET/POST /api/v1/reports`, `GET /api/v1/reports/{id}`,
`POST /api/v1/reports/generate` (202), `POST /api/v1/reports/{id}/retry`,
`GET /api/v1/reports/{id}/preview`, `GET /api/v1/reports/{id}/revisions`,
`GET /api/v1/reports/{id}/download`.

Templates: `GET/POST /api/v1/report-templates`, `GET /api/v1/report-templates/{id}`,
`GET /api/v1/report-templates/{id}/versions`,
`POST /api/v1/report-templates/{id}/validate|create-version|activate|retire|set-default|export`.

Generation is **asynchronous** — the API persists the report + outbox event
atomically and returns 202; the outbox dispatcher (beat) enqueues the Celery
worker. The API never calls `apply_async` directly.

## Safe downloads (§38)

Downloads resolve by report ID through safe storage, only when the report is
completed, return the correct DOCX content type with a sanitized
`Content-Disposition`, and never expose absolute paths or directory listings.

## Frontend (§39)

`/reports` — list with search, status/approval/type filters, sorting, pagination,
generate (with eligible-research selector), retry, and download. `/templates` —
list with type/language filters, per-template validate/activate/retire/set-default/export,
and immutable version history.

## Known limitations / deferred

- **PDF conversion and distribution are not implemented** (§6) — the architecture
  keeps document identity/approval independent so they can be added later.
- No LibreOffice/browser container; page count is an **estimate** (§9), not a
  true rendered count.
- Template **assets** (logo upload), **import**, and **schedules** (§33, §34, §36)
  are not implemented in this milestone.
- Visual inspection was **not performed** (no office viewer in the environment;
  §43). Structural validation was performed; page-perfect rendering is not claimed.
