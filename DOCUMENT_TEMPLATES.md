# Document Templates (Milestone 6)

Versioned, declarative report-template configuration. Templates are **data, never
code**: they describe *what* to render, and the deterministic renderer decides
*how*. Templates cannot execute Python, shell, Jinja, network calls, file-system
paths, imports, macros, or dynamic code (§12).

## Template model (§11)

`ReportTemplate` (mutable working copy) + `ReportTemplateVersion` (immutable
snapshot). Fields: UUID, name, description, report_type, language, version,
`template_state` (`draft`/`active`/`retired`/`invalid`), `is_default`,
`approval_workflow`, `sections` (JSONB), `formatting` (JSONB), timestamps.

- A version is **immutable after activation**; editing an active template creates
  a new version via `create-version`, preserving the prior snapshot.
- **At most one default** template per (report_type, language) — enforced by a
  partial unique index (`uq_template_default_per_type_lang`).

## Declarative schema (§12)

`validate_template_config(sections, formatting)` returns a list of errors (empty
= valid). It enforces closed allowlists:

- **Section types**: `narrative`, `table`, `statistics`, `references`, `chart`.
- **Sources** (synthesis blocks a section binds to): `executive_overview`,
  `key_findings`, `detailed_analysis`, `timeline`, `entities`, `vulnerabilities`,
  `contradictions`, `information_gaps`, `analytical_assessments`,
  `recommended_considerations`, `source_coverage`.
- **Formatting keys**: body/heading font (safe allowlist), sizes, colors
  (6-digit hex), cover/TOC/page-number toggles, header/footer text, margins,
  citation style, chart config, organization name.
- **Conditional display**: a small operator set (`exists`, `not_exists`, `equals`,
  `not_equals`, `gt`, `lt`) on validated report fields — never arbitrary
  expression evaluation.

Unsafe content is rejected outright: Jinja `{{ }}`/`{% %}`, Python
(`__import__`/`eval`/`exec`), shell metacharacters, network URLs, absolute paths,
macro/object keywords (VBA/OLE/ActiveX), and `.svg` assets.

Validation must pass before a template can be **activated** (fail-closed).

## Formatting tokens (§17)

`body_font`, `body_size_pt`, `heading_font`, `heading_color`, `accent_color`,
`base_style`, `cover_page`, `table_of_contents`, `page_numbers`, `header_text`,
`footer_text`, `margins_cm` (top/bottom/left/right), `citation_style`,
`organization_name`, `chart_type`, `chart_source`, `chart_title`.

Safe fonts (with fallbacks, no proprietary assumptions): Calibri, Arial,
Helvetica, Georgia, Times New Roman, Cambria, Verdana, Segoe UI, DejaVu Sans,
Liberation Sans, Liberation Serif.

## Section configuration (§14)

A section is `{"type": ..., "title_key"|"title": ..., "source": ...,
"condition": {...}}`. `title_key` maps to a localized heading; `source` selects
the synthesis block. Sections bind to validated data; an empty block renders an
explicit "insufficient information" notice rather than an empty heading.

## Default templates (§13)

Idempotent seeds create active defaults for all 12 report types × {en, id} using a
shared, referenced common style pack (no per-type duplication). Seed data is
deterministic. **No fictitious logos, certification marks, or government insignia
are embedded.**

## Template lifecycle APIs (§37)

| Method | Path | Purpose |
|---|---|---|
| POST | `/report-templates/{id}/validate` | validate config against the safe schema |
| POST | `/report-templates/{id}/create-version` | new immutable version (validated) |
| POST | `/report-templates/{id}/activate` | activate after validation |
| POST | `/report-templates/{id}/retire` | retire (clears default) |
| POST | `/report-templates/{id}/set-default` | exclusive default for type+language |
| GET  | `/report-templates/{id}/export` | export declarative JSON (no secrets/paths) |
| GET  | `/report-templates/{id}/versions` | immutable version history |

## Template import/export (§34) — status

**Export** is implemented (declarative JSON, versioned schema `report-template/1`,
no secrets, no file paths, no executable expressions). **Import** and **template
assets** (logo upload with content-type/signature/dimension validation, §33) are
**not implemented** in this milestone and are documented as deferred.

## Frontend (§39)

`/templates` provides a structured management UI (no WYSIWYG): list with
type/language filters, per-template validate / activate / retire / set-default /
export actions, and immutable version history.
