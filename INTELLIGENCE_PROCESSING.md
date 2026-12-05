# Intelligence Classification & Entity Foundation (Milestone 3)

Deterministic, evidence-backed classification and entity extraction. **No AI
provider is integrated** — the fail-closed `AIService` interface is preserved and
all processing is rule/regex-based and reproducible.

## Taxonomy (§8)

Centralized in `app/services/intelligence/taxonomy.py` with a version
(`TAXONOMY_VERSION`). Categories: MALWARE, RANSOMWARE, APT, THREAT_ACTOR,
CYBER_CAMPAIGN, SECURITY_INCIDENT, DATA_BREACH, VULNERABILITY, SECURITY_ADVISORY,
AI_DRIVEN_THREAT, GENERAL_CYBERSECURITY_NEWS, plus an explicit UNCLASSIFIED state.

- Multi-label: an article may have zero or more secondary categories.
- Primary: at most one primary category per article.
- No category is forced when evidence is insufficient.

## Rule engine (§9, §11)

`classification_engine.py` evaluates versioned rules stored in
`classification_rule_sets` / `classification_rules`. A rule definition supports:

- `positive` patterns (regex, per-field).
- `required_any` term OR-groups (avoid single-keyword proof).
- `negative` patterns (veto).
- `field_scope`, `weight`, `priority`, `min_matches`.

Example: the word "campaign" alone never proves CYBER_CAMPAIGN; a required
co-occurring term is needed. Regex is validated against pathological backtracking.

## Confidence semantics (§10)

The numeric `score` is a **weighted rule score, not a probability**. Documented
versioned bands (`ConfidenceThresholds`):

| Band | Meaning | Review |
|---|---|---|
| HIGH | Strong rule evidence | auto-accepted (machine label, ≠ human confirmation) |
| MEDIUM | Moderate evidence | enters review |
| LOW | Weak evidence | candidate |
| INSUFFICIENT | No evidence | unclassified |

## Structured extraction (§14)

`extraction.py` extracts:

- **CVEs** — case-insensitive, canonical uppercase, dedup, occurrence count.
  Marked `format_observed`; **not** NVD-validated.
- **ATT&CK IDs** — technique (T1059) and sub-technique (T1059.001), canonical
  uppercase. No technique names unless a versioned local dataset is added.
- **Indicators** — IPv4 (public only), domain, URL, email, MD5/SHA-1/SHA-256 with
  context filtering (publisher/analytics/asset URLs excluded).

### Defanging (§14.3)

Recognizes `hxxp`, `hxxps`, `[.]`, `[@]`. The **observed** form (defanged) is
preserved separately from the **normalized** value. Indicators are never labeled
malicious without evidence/human review, and are never visited or resolved.

## Entities & aliases (§12, §13)

`intelligence_entities` are canonical records with type, normalized name, and
verification state. Similar names are **never auto-merged**; safe merge uses
`merged_into_id`. `entity_aliases` support typed aliases (official, common,
acronym, former, candidate). Alias uniqueness is scoped to (entity, alias, type)
— one alias may map to different entity types.

## Mentions (§16)

`article_entity_mentions` links articles to entities (entity_id nullable for
unresolved candidates). Processing is idempotent via a unique constraint.
Linking/rejecting a mention preserves the original extraction evidence.

## Relationships (§17)

`relationship_observations` records evidence-backed subject→predicate→object with
preserved qualifiers (confirmed/reported/suspected/denied/unknown). Attribution is
sensitive: hedges keep LOW confidence + PENDING_REVIEW and are never escalated to
confirmed fact. No graph database.

## Processing & idempotency (§19, §20)

`ArticleProcessingRun` uses a deterministic identity from article + content
fingerprint + taxonomy/rule/pipeline versions (never a Celery task ID).

- Same identity + completed → result reused.
- Pending/running → not duplicated.
- Failed → safely retried.
- Rule update / explicit reprocess → new `processing_revision`; prior results are
  marked SUPERSEDED and retained.

Sequential workflow (no framework): load → extract → indicators → aliases →
classify → relationships → persist → update state.

## Review & audit (§18)

Review states: PENDING_REVIEW, AUTO_ACCEPTED, CONFIRMED, REJECTED, SUPERSEDED.
Review actions never erase original machine evidence.

## Background processing (§20)

Celery tasks: `process_article` (one), `batch_process_articles` (bounded), plus
an outbox handler `article.process` emitted after collection. Low concurrency for
InstaBox Free.

## API (§22)

See API.md for the full endpoint list: classifications, processing runs,
entities/aliases/mentions, indicators, and relationships — all with pagination,
filters, validated sorting, and sanitized errors.

## Tests

`backend/tests/test_classification_engine.py`, `test_extraction.py`,
`test_intelligence_pipeline.py`. Deterministic; no network or AI dependency.

## Known limitations / deferred

- No AI/LLM classification or extraction (provider not selected).
- No vector search, embeddings, or knowledge-graph infrastructure.
- Indicator "malicious" verdicts require human review; nothing auto-confirmed.
- ATT&CK technique names not assigned (no local dataset).
- Attribution is never auto-confirmed.

## Advisory & vulnerability extraction (Milestone 4)

Deterministic advisory extraction (`app/services/advisory/extraction.py`)
conservatively pulls: advisory identifiers, CVE IDs, vendor, product, affected and
fixed version phrases, patch availability, workaround and mitigation phrases, CVSS
vectors and scores, CWE identifiers, exploitation-status phrases, and publication
and update dates.

Preserved for each item: exact observed text, bounded context, source field,
extraction rule version, and review state. Free-form version text is **not**
converted into a structured range unless the parser can do so safely; uncertain
parses create an unresolved candidate requiring review.

CVE, ATT&CK, and indicator extraction from Milestone 3 feed the advisory and
vulnerability records. All extraction remains deterministic — no AI, no model
inference, no fabricated attribution, CVSS, or affected versions.

## Deferred AI functionality

No AI provider is integrated. Advisory and vulnerability classification and
extraction are deterministic. The fail-closed `AIService` interface is preserved;
a future provider can supplement (never replace) the domain model, evidence model,
review workflow, and API without redesign.
