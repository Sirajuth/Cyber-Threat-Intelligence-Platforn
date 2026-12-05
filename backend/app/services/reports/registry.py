"""Extensible report-type registry with default templates and approval policy (§5).

A single registry drives all report types through reusable section renderers —
no per-type rendering code is required. Defaults are initial configuration, not
hardcoded permanent restrictions: every default can be overridden at runtime by
editing the corresponding template row.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.models.enums import ApprovalStatus
from app.services.reports.labels import LANG_EN, LANG_ID


@dataclass(frozen=True)
class ReportTypeSpec:
    """One report-type definition: identity, approval default, and sections."""

    report_type: str
    name_en: str
    name_id: str
    approval_workflow: str  # automatic | review_required
    sections: tuple[dict, ...] = field(default_factory=tuple)

    def name(self, language: str) -> str:
        from app.services.reports.labels import normalize_language

        return self.name_id if normalize_language(language) == LANG_ID else self.name_en

    @property
    def approval_status(self) -> str:
        """Approval state a freshly-created report of this type enters (§5)."""
        if self.approval_workflow == "automatic":
            return ApprovalStatus.NOT_REQUIRED
        return ApprovalStatus.PENDING_REVIEW


def _narrative(title_key: str) -> dict:
    return {"type": "narrative", "title_key": title_key}


def _table(title_key: str, source: str) -> dict:
    return {"type": "table", "title_key": title_key, "source": source}


# Canonical section plan reused across report types. Section ``title_key`` values
# map to localized headings; ``source`` selects the synthesis block to render.
_CORE_SECTIONS: tuple[dict, ...] = (
    _narrative("executive_summary"),
    _narrative("key_findings"),
    _narrative("detailed_analysis"),
    _table("timeline", "timeline"),
    _table("entities", "entities"),
    _table("vulnerabilities", "vulnerabilities"),
    _narrative("analytical_assessments"),
    _narrative("recommended_considerations"),
    _table("contradictions", "contradictions"),
    _table("information_gaps", "information_gaps"),
    _narrative("source_coverage"),
    {"type": "references", "title_key": "references"},
)

_BRIEF_SECTIONS: tuple[dict, ...] = (
    _narrative("executive_summary"),
    _narrative("key_findings"),
    _table("timeline", "timeline"),
    _narrative("source_coverage"),
    {"type": "references", "title_key": "references"},
)

REPORT_TYPES: tuple[ReportTypeSpec, ...] = (
    ReportTypeSpec("daily_cti_brief", "Daily Cyber Threat Intelligence Brief",
                   "Ringkasan Singkat Intelijen Siber Harian", "automatic",
                   _BRIEF_SECTIONS),
    ReportTypeSpec("internal_research_note", "Internal Research Note",
                   "Catatan Riset Internal", "automatic", _CORE_SECTIONS),
    ReportTypeSpec("weekly_cti_report", "Weekly Cyber Threat Intelligence Report",
                   "Laporan Intelijen Siber Mingguan", "review_required",
                   _CORE_SECTIONS),
    ReportTypeSpec("master_cti_report", "Master Cyber Threat Intelligence Report",
                   "Laporan Induk Intelijen Siber", "review_required",
                   _CORE_SECTIONS),
    ReportTypeSpec("malware_analysis", "Malware Analysis Report",
                   "Laporan Analisis Malware", "review_required", _CORE_SECTIONS),
    ReportTypeSpec("apt_intelligence", "APT Intelligence Report",
                   "Laporan Intelijen APT", "review_required", _CORE_SECTIONS),
    ReportTypeSpec("threat_actor_profile", "Threat Actor Profile",
                   "Profil Aktor Ancaman", "review_required", _CORE_SECTIONS),
    ReportTypeSpec("cyber_campaign_analysis", "Cyber Campaign Analysis",
                   "Analisis Kampanye Siber", "review_required", _CORE_SECTIONS),
    ReportTypeSpec("cybersecurity_incident_report", "Cybersecurity Incident Report",
                   "Laporan Insiden Keamanan Siber", "review_required",
                   _CORE_SECTIONS),
    ReportTypeSpec("security_advisory_report", "Security Advisory Report",
                   "Laporan Artikel Keamanan", "review_required", _CORE_SECTIONS),
    ReportTypeSpec("vulnerability_intelligence_report",
                   "Vulnerability Intelligence Report",
                   "Laporan Intelijen Kerentanan", "review_required",
                   _CORE_SECTIONS),
    ReportTypeSpec("ai_driven_threat_research", "AI-Driven Cyber Threat Research",
                   "Riset Ancaman Siber Berbasis AI", "review_required",
                   _CORE_SECTIONS),
)

_REPORT_TYPE_INDEX: dict[str, ReportTypeSpec] = {s.report_type: s for s in REPORT_TYPES}

# Default template formatting shared by seeded templates (professional
# typography; configurable per template via the formatting JSONB column).
DEFAULT_FORMATTING: dict = {
    "body_font": "Calibri",
    "body_size_pt": 11,
    "heading_font": "Calibri",
    "heading_color": "1F3864",
    "base_style": "Normal",
    "cover_page": True,
    "table_of_contents": True,
    "page_numbers": True,
    "header_text": None,   # defaults to the report title at render time
    "footer_text": None,
    "margins_cm": {"top": 2.2, "bottom": 2.2, "left": 2.5, "right": 2.5},
}


def get_report_type(report_type: str) -> ReportTypeSpec | None:
    return _REPORT_TYPE_INDEX.get(report_type)


def all_report_types() -> tuple[ReportTypeSpec, ...]:
    return REPORT_TYPES


def default_sections(report_type: str) -> list[dict]:
    """Return the default section plan for a report type (copy, caller-owned)."""
    spec = get_report_type(report_type)
    sections = spec.sections if spec else _CORE_SECTIONS
    return [dict(section) for section in sections]


def default_approval_status(report_type: str) -> str:
    """Default approval state for a new report of this type (configurable, §5)."""
    spec = get_report_type(report_type)
    return spec.approval_status if spec else ApprovalStatus.PENDING_REVIEW


def default_approval_workflow(report_type: str) -> str:
    spec = get_report_type(report_type)
    return spec.approval_workflow if spec else "review_required"
