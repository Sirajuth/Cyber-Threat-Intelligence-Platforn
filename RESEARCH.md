# Intelligence Research & Evidence Synthesis (Milestone 5)

Deterministic intelligence research with immutable revisions, an evidence packet,
a claim ledger, contradictions/gaps, source coverage, and a canonical
`ResearchSynthesis` output. Deterministic synthesis works **without AI**; an
optional runtime-configurable AI provider can produce an AI-proposed synthesis
that is reconciled against stored evidence before review.

## Research identities and revisions (§1-§3, §19)

- `ResearchTask` (Foundation) owns research parameters and the canonical
  fingerprint; refresh semantics live there.
- `ResearchExecution` is an **immutable revision** of a task. Re-executing a
  completed/awaiting-review task creates a new revision; a `pending`/`running`
  execution is reused. Revisions are ordered and never overwritten.
- Each execution freezes its own provider/model snapshot and prompt-template
  version (see [AI_PROVIDERS.md](AI_PROVIDERS.md)).

## Evidence retrieval and ranking (§4-§5)

`app/services/research/evidence.py` retrieves eligible articles deterministically
(no AI, no embeddings, no vector search). Only published articles with usable text
are eligible; ranking is a documented weighted score:

| Component | Weight | Notes |
|---|---|---|
| Recency | 0.35 | Exponential decay, 180-day half-life; unknown → 0.5 |
| Source reliability tier | 0.30 | authoritative 1.0 → unknown 0.25 |
| Topic overlap | 0.25 | Fraction of topic terms present |
| Content length | 0.10 | Bounded normalization |

## Evidence packets (§6)

`EvidencePacket` freezes bounded excerpts (never full article bodies) with
provenance: publisher, source URL, published date, reliability tier, rank score,
and a stable `citation_key` (`CIT-001`…). A per-publisher diversity cap favours
independent reporting over repetition.

## Claim ledger and claim-to-evidence links (§7-§8)

`ResearchClaim` (claim ledger) states: confirmed, corroborated, reported, disputed,
unconfirmed, analytical_assessment, unknown, rejected, superseded.

`ClaimEvidenceLink` types: `SUPPORTS`, `CONTRADICTS`, `QUALIFIES`, `CONTEXT`,
`SOURCE_OF_CLAIM`. Unique on (claim, evidence, kind) so duplicate delivery creates
no duplicate links.

## Contradictions and information gaps (§9-§10)

`ResearchContradiction` tracks conflicting claims (resolution_state OPEN/RESOLVED/
UNRESOLVED). `ResearchInformationGap` tracks what is unknown (importance
HIGH/MEDIUM/LOW, status OPEN/CLOSED).

## Source coverage and citation registry (§11)

`SourceCoverage` records eligible/selected evidence counts, independent publishers,
authoritative sources, and date-range coverage with limitations. Each evidence item
carries a stable `citation_key` used throughout the synthesis.

## Deterministic synthesis (§12)

`build_deterministic_synthesis()` (`app/services/research/synthesis.py`) produces
the canonical `ResearchSynthesis` schema **without AI**: executive overview,
key findings (each with claim/evidence/citation grounding and a confidence band),
timeline, contradictions, information gaps, source coverage, and validation
warnings. See the schema in the
[Milestone 5 spec](MILESTONE5.md) and `app/ai/synthesis_validator.py`.

## Review and approval (§16, §23.4)

An execution lands in `awaiting_review`. Operators approve or reject it
(`POST /research/{id}/approve|reject`); review actions are recorded. Evidence and
claim review expose the frozen packet and ledger.

## APIs

See [API.md](API.md) research section: execute (202), executions, synthesis,
evidence, approve/reject. Synchronous deterministic execution returns the run
summary; no live broker is required.

## Idempotency, outbox, and Celery (§20, §22)

Execution reuses a `pending`/`running` revision; completed runs create a new
revision on refresh. The existing transactional outbox and Celery conventions are
preserved; Celery task IDs are never business identities.

## Recovery after InstaBox pause

Research runs, evidence packets, claims, and synthesis are in PostgreSQL and
survive pause/resume. No schedule-bound work is lost.

## Known limitations

- Deterministic synthesis is template-driven; it organizes evidence but does not
  perform open-ended reasoning.
- Timeline precision is currently `DAY` from article publication dates.
- Entities/vulnerabilities sections are populated from linked evidence where
  available; richer cross-linking is deferred.
- Full authentication/RBAC is deferred (see [AI_PROVIDERS.md](AI_PROVIDERS.md)).
