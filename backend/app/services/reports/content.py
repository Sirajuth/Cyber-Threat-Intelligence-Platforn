"""Build typed document blocks from a validated research synthesis (§4).

The builder maps the canonical ``ResearchSynthesis`` schema (Milestone 5) and its
frozen evidence packet into typed blocks the renderer can lay out. It reads only
stored, already-validated research data and **generates no facts**: empty
synthesis sections render as explicit "no data recorded" rather than invented
content. No model is invoked and no canonical research record is mutated.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.services.reports import labels as L
from app.services.reports.charts import confidence_distribution, distribution_from_rows


@dataclass
class DocumentContext:
    """Everything the renderer needs, prepared deterministically up front."""

    title: str
    report_type: str
    report_type_name: str
    language: str
    classification_marking: str
    handling_instructions: str
    synthesis: dict[str, Any]
    sections: list[dict[str, Any]]
    references: list[dict[str, str]] = field(default_factory=list)
    statistics: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    provider_metadata: dict[str, Any] | None = None
    reporting_period_start: datetime | None = None
    reporting_period_end: datetime | None = None
    publication_date: datetime | None = None
    document_revision: int = 1

    def label(self, key: str) -> str:
        return L.label(key, self.language)


# Block types produced for the renderer. Kept as plain dicts so the renderer
# stays a thin, deterministic layout engine.
Block = dict[str, Any]


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ("" if value is None else str(value))


def input_snapshot_fingerprint(
    synthesis: dict[str, Any],
    references: list[dict[str, str]],
    config_snapshot: dict[str, Any],
) -> str:
    """Deterministic fingerprint of everything that determines the content (§10)."""
    payload = json.dumps(
        {"synthesis": synthesis, "references": references, "config": config_snapshot},
        sort_keys=True, separators=(",", ":"), default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_document_context(
    *,
    title: str,
    report_type: str,
    report_type_name: str,
    language: str,
    sections: list[dict[str, Any]],
    synthesis: dict[str, Any],
    evidence: list[dict[str, Any]],
    classification_marking: str,
    handling_instructions: str,
    document_revision: int = 1,
    provider_metadata: dict[str, Any] | None = None,
    reporting_period_start: datetime | None = None,
    reporting_period_end: datetime | None = None,
    publication_date: datetime | None = None,
    metadata: dict[str, Any] | None = None,
) -> DocumentContext:
    """Assemble a DocumentContext from validated synthesis + evidence packets.

    ``evidence`` is the frozen evidence packet for the source research revision,
    as a list of dicts with citation_key / publisher / title / source_url /
    published_at / reliability_tier. It populates the references section and the
    ``CIT-001`` citation keys used across findings.
    """
    lang = L.normalize_language(language)
    overview = synthesis.get("executive_overview") or {}

    references = _build_references(evidence)

    coverage = synthesis.get("source_coverage") or {}
    statistics = {
        "eligible_evidence_count": coverage.get("eligible_evidence_count", 0),
        "selected_evidence_count": coverage.get("selected_evidence_count", 0),
        "independent_publishers": coverage.get("independent_publishers", 0),
        "authoritative_sources": coverage.get("authoritative_sources", 0),
        "key_findings_count": len(_as_list(synthesis.get("key_findings"))),
        "references_count": len(references),
    }

    return DocumentContext(
        title=title,
        report_type=report_type,
        report_type_name=report_type_name,
        language=lang,
        classification_marking=classification_marking,
        handling_instructions=handling_instructions,
        synthesis=synthesis,
        sections=[dict(section) for section in sections],
        references=references,
        statistics=statistics,
        metadata=metadata or {},
        provider_metadata=provider_metadata,
        reporting_period_start=reporting_period_start,
        reporting_period_end=reporting_period_end,
        publication_date=publication_date,
        document_revision=document_revision,
    )


def _build_references(evidence: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Build the ordered references list from the frozen evidence packet."""
    refs: list[dict[str, str]] = []
    for item in evidence:
        key = _text(item.get("citation_key"))
        if not key:
            continue
        published = item.get("published_at")
        refs.append({
            "citation_key": key,
            "title": _text(item.get("title")),
            "publisher": _text(item.get("publisher")),
            "url": _text(item.get("source_url")),
            "published_at": (
                published.strftime("%Y-%m-%d")
                if isinstance(published, datetime) else _text(published)
            ),
            "reliability_tier": _text(item.get("reliability_tier")),
        })
    refs.sort(key=lambda r: r["citation_key"])
    return refs


def build_blocks(context: DocumentContext) -> list[Block]:
    """Produce the ordered, typed block list for the configured sections."""
    blocks: list[Block] = []
    for section in context.sections:
        stype = section.get("type", "narrative")
        title_key = section.get("title_key") or section.get("title") or ""
        heading = (context.label(title_key) if title_key in L.UI_LABELS
                   else _text(title_key) or _text(section.get("title")))
        source = section.get("source") or _source_for_key(title_key)

        if stype == "references":
            blocks.append({
                "kind": "references", "heading": heading, "references": context.references,
            })
        elif stype == "table" or source in _TABLE_SOURCES:
            blocks.append({
                "kind": "table", "heading": heading,
                "source": source,
                "columns": _TABLE_COLUMNS.get(source, ("description",)),
                "rows": _table_rows(context.synthesis, source),
            })
        elif stype == "statistics":
            blocks.append({
                "kind": "statistics", "heading": heading,
                "statistics": context.statistics,
            })
        elif stype == "chart":
            chart_type = section.get("chart_type", "confidence")
            chart_data = _chart_data(context.synthesis, chart_type)
            blocks.append({
                "kind": "chart", "heading": heading,
                "chart_type": chart_type,
                "data": chart_data,
            })
        else:  # narrative (default)
            blocks.append({
                "kind": "narrative", "heading": heading,
                "source": source, "content": _narrative_content(context, source),
            })
    return blocks


_TABLE_SOURCES = {"timeline", "entities", "vulnerabilities", "contradictions",
                  "information_gaps"}

_TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "timeline": ("date", "description", "confidence"),
    "entities": ("observed_name", "entity_type", "role"),
    "vulnerabilities": ("canonical_identifier", "description", "confidence"),
    "contradictions": ("description", "resolution_state"),
    "information_gaps": ("description", "importance", "status"),
}


def _source_for_key(title_key: str) -> str:
    return title_key if title_key in _TABLE_SOURCES or title_key in {
        "executive_summary", "key_findings", "detailed_analysis",
        "analytical_assessments", "recommended_considerations", "source_coverage",
    } else "none"


def _table_rows(synthesis: dict[str, Any], source: str) -> list[list[str]]:
    """Render a synthesis list block into table rows; empty -> explicit marker."""
    items = _as_list(synthesis.get(source))
    rows: list[list[str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if source == "timeline":
            rows.append([_text(item.get("occurred_at")), _text(item.get("description")),
                         _confidence(item.get("confidence"))])
        elif source == "entities":
            rows.append([_text(item.get("observed_name")), _text(item.get("entity_type")),
                         _text(item.get("role"))])
        elif source == "vulnerabilities":
            rows.append([_text(item.get("canonical_identifier")),
                         _text(item.get("description")), ""])
        elif source == "contradictions":
            rows.append([_text(item.get("description")),
                         _text(item.get("resolution_state"))])
        elif source == "information_gaps":
            rows.append([_text(item.get("description")), _text(item.get("importance")),
                         _text(item.get("status"))])
    return rows


def _confidence(value: Any) -> str:
    raw = _text(value).upper()
    if raw in L.UI_LABELS:
        lang = None  # translated at render time via context
        return raw
    return raw


def _narrative_content(context: DocumentContext, source: str) -> list[dict[str, Any]]:
    """Return narrative sub-blocks; each is a paragraph or a finding card."""
    synthesis = context.synthesis
    if source == "executive_summary":
        overview = synthesis.get("executive_overview") or {}
        text = _text(overview.get("text"))
        return [{"kind": "paragraph", "text": text}] if text else [_empty(context)]
    if source == "key_findings":
        findings = []
        for finding in _as_list(synthesis.get("key_findings")):
            if not isinstance(finding, dict):
                continue
            findings.append({
                "kind": "finding",
                "finding_id": _text(finding.get("finding_id")),
                "title": _text(finding.get("title")),
                "text": _text(finding.get("text")),
                "confidence": _text(finding.get("confidence")).upper(),
                "citation_keys": [k for k in _as_list(finding.get("citation_keys")) if k],
            })
        return findings or [_empty(context)]
    if source == "analytical_assessments":
        return [_assessment(b) for b in _as_list(synthesis.get("analytical_assessments"))] \
            or [_empty(context)]
    if source == "recommended_considerations":
        return [_consideration(b) for b in _as_list(synthesis.get("recommended_considerations"))] \
            or [_empty(context)]
    if source == "source_coverage":
        return [{"kind": "coverage", "statistics": context.statistics,
                 "limitations": [x for x in _as_list(
                     (synthesis.get("source_coverage") or {}).get("limitations")) if x]}]
    if source == "detailed_analysis":
        # Deterministic detailed analysis: expand findings with their grounding.
        blocks: list[dict[str, Any]] = []
        for finding in _as_list(synthesis.get("key_findings")):
            if isinstance(finding, dict) and _text(finding.get("text")):
                blocks.append({"kind": "paragraph", "text": _text(finding.get("text"))})
        return blocks or [_empty(context)]
    return [_empty(context)]


def _assessment(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        return {"kind": "paragraph", "text": _text(item)}
    return {"kind": "assessment", "assessment_id": _text(item.get("assessment_id")),
            "text": _text(item.get("text")),
            "confidence": _text(item.get("confidence")).upper()}


def _consideration(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        return {"kind": "paragraph", "text": _text(item)}
    return {"kind": "consideration", "consideration_id": _text(item.get("consideration_id")),
            "text": _text(item.get("text"))}


def _empty(context: DocumentContext) -> dict[str, Any]:
    marker = ("No data recorded for this section in the validated research revision."
              if context.language == L.LANG_EN else
              "Tidak ada data tercatat untuk bagian ini pada revisi riset tervalidasi.")
    return {"kind": "empty", "text": marker}

def _chart_data(synthesis: dict[str, Any], chart_type: str) -> dict[str, int]:
    """Compute a chart dataset strictly from stored synthesis data (§22).

    No values are invented; an unknown/empty dataset yields {} which the renderer
    turns into an explicit insufficient-information notice.
    """
    if chart_type == "confidence":
        return confidence_distribution(synthesis)
    if chart_type == "timeline_counts":
        rows = [[str(item.get("occurred_at", "")), "", str(item.get("confidence", ""))]
                for item in _as_list(synthesis.get("timeline")) if isinstance(item, dict)]
        return distribution_from_rows(rows, 2)
    if chart_type == "source_coverage":
        coverage = synthesis.get("source_coverage") or {}
        return {k: int(coverage.get(k, 0) or 0) for k in (
            "eligible_evidence_count", "selected_evidence_count",
            "independent_publishers", "authoritative_sources")}
    return {}
