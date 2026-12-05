"""Declarative report-template schema validation (§12).

A report template is **data**, never code. This module validates a template's
declarative configuration (sections + formatting) against a small allowlist and
rejects anything that could execute or reach outside the application:

- Python / shell / arbitrary Jinja expressions
- Network requests, file-system paths, imports, macros
- Dynamic code, embedded objects, SVG assets

Conditional display may use only a tiny allowlisted rule set (§12) — never
arbitrary expression evaluation. Call :func:`validate_template_config` before
activating a template; it returns a list of human-readable error strings (empty
means valid).
"""

from __future__ import annotations

import re
from typing import Any

# Section renderers the engine knows how to lay out. Anything else is rejected
# at validation time (unknown renderer components are a hard error).
ALLOWED_SECTION_TYPES = {
    "narrative",      # prose rendered from a synthesis block
    "table",          # tabular data from a synthesis list block
    "statistics",     # key/value metric summary
    "references",     # citation registry listing
    "chart",          # visual summary from stored data (§22)
}

# Synthesis blocks a section may bind to (validated against the canonical schema).
ALLOWED_SOURCES = {
    "none", "executive_overview", "key_findings", "detailed_analysis",
    "timeline", "entities", "vulnerabilities", "contradictions",
    "information_gaps", "analytical_assessments", "recommended_considerations",
    "source_coverage",
}

# Typographic / color tokens allowed in formatting (closed set).
ALLOWED_FORMAT_KEYS = {
    "body_font", "body_size_pt", "heading_font", "heading_color", "base_style",
    "cover_page", "table_of_contents", "page_numbers", "header_text", "footer_text",
    "margins_cm", "accent_color", "organization_name", "citation_style",
    "chart_type", "chart_source", "chart_title",   # §22 chart configuration
}

# Allowlisted chart types and their bound data sources (§22 initial types).
ALLOWED_CHART_TYPES = {
    "bar", "distribution", "timeline_counts", "confidence", "source_coverage",
}

ALLOWED_FONTS = {
    "Calibri", "Arial", "Helvetica", "Georgia", "Times New Roman",
    "Cambria", "Verdana", "Segoe UI", "DejaVu Sans", "Liberation Sans",
    "Liberation Serif",
}

# Allowlisted conditional rule operators (§12 small rule set).
ALLOWED_CONDITION_OPS = {"exists", "not_exists", "equals", "not_equals", "gt", "lt"}

_MAX_MARKING_LEN = 100
_MARKING_RE = re.compile(r"^[A-Za-z0-9 \-_/()]+$")

# Patterns that indicate an attempt to smuggle executable content into a
# template string (Jinja, Python, shell, imports, file paths, network).
_UNSAFE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("jinja_expression", re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.DOTALL)),
    ("python_code", re.compile(r"\b(__import__|eval|exec|compile|getattr|globals)\s*\(")),
    ("import_stmt", re.compile(r"^\s*(import|from)\s+\w+", re.MULTILINE)),
    ("shell_meta", re.compile(r"[`$]\(|&&|\|\||;\s*rm\s|>\s*/dev/")),
    ("network_call", re.compile(r"\b(https?://|ftp://|requests\.|urllib\.|socket\.)", re.IGNORECASE)),
    ("absolute_path", re.compile(r"(?:^|[\s\"'=(])/[A-Za-z0-9_.\-]+")),
    ("macro_or_object", re.compile(r"\b(VBA|Macro|OLEObject|EmbeddedObject|ActiveX)\b", re.IGNORECASE)),
    ("svg_asset", re.compile(r"\.svg\b", re.IGNORECASE)),
]

_MAX_STRING_LEN = 4000
_MAX_SECTIONS = 64
_MAX_FORMAT_DEPTH = 4


def _scan_unsafe_strings(value: Any, errors: list[str], path: str) -> None:
    """Recursively scan strings for executable/unsafe content."""
    if isinstance(value, str):
        if len(value) > _MAX_STRING_LEN:
            errors.append(f"{path}: string exceeds maximum length {_MAX_STRING_LEN}")
        for label, pattern in _UNSAFE_PATTERNS:
            if pattern.search(value):
                errors.append(f"{path}: contains unsafe content ({label})")
    elif isinstance(value, dict):
        if _depth(value) > _MAX_FORMAT_DEPTH:
            errors.append(f"{path}: nesting exceeds maximum depth {_MAX_FORMAT_DEPTH}")
            return
        for key, sub in value.items():
            _scan_unsafe_strings(sub, errors, f"{path}.{key}")
    elif isinstance(value, list):
        for i, sub in enumerate(value):
            _scan_unsafe_strings(sub, errors, f"{path}[{i}]")


def _depth(obj: Any, current: int = 0) -> int:
    if current > _MAX_FORMAT_DEPTH + 2:
        return current
    if isinstance(obj, dict):
        return max((_depth(v, current + 1) for v in obj.values()), default=current)
    if isinstance(obj, list):
        return max((_depth(v, current + 1) for v in obj), default=current)
    return current


def validate_sections(sections: Any) -> list[str]:
    """Validate the section list of a template (§12)."""
    errors: list[str] = []
    if not isinstance(sections, list):
        return ["sections: must be a list"]
    if not sections:
        return ["sections: must contain at least one section"]
    if len(sections) > _MAX_SECTIONS:
        errors.append(f"sections: too many sections (max {_MAX_SECTIONS})")
        return errors

    for i, section in enumerate(sections):
        path = f"sections[{i}]"
        if not isinstance(section, dict):
            errors.append(f"{path}: must be an object")
            continue

        stype = section.get("type")
        if stype not in ALLOWED_SECTION_TYPES:
            errors.append(
                f"{path}.type: unknown renderer component {stype!r} "
                f"(allowed: {sorted(ALLOWED_SECTION_TYPES)})"
            )

        # title_key or explicit title is required for heading text.
        if not section.get("title_key") and not section.get("title"):
            errors.append(f"{path}: requires 'title_key' or 'title'")

        source = section.get("source")
        if source is not None and source not in ALLOWED_SOURCES:
            errors.append(f"{path}.source: unknown source {source!r}")

        # Conditional display uses only the allowlisted rule set.
        condition = section.get("condition")
        if condition is not None:
            errors.extend(_validate_condition(condition, f"{path}.condition"))

        _scan_unsafe_strings(section, errors, path)
    return errors


def _validate_condition(condition: Any, path: str) -> list[str]:
    """Validate an allowlisted conditional-display rule (§12)."""
    errors: list[str] = []
    if not isinstance(condition, dict):
        return [f"{path}: must be an object"]
    op = condition.get("op")
    if op not in ALLOWED_CONDITION_OPS:
        errors.append(
            f"{path}.op: unknown operator {op!r} (allowed: {sorted(ALLOWED_CONDITION_OPS)})"
        )
    if "field" not in condition:
        errors.append(f"{path}: requires 'field'")
    elif not isinstance(condition["field"], str):
        errors.append(f"{path}.field: must be a string")
    _scan_unsafe_strings(condition, errors, path)
    return errors


def validate_formatting(formatting: Any) -> list[str]:
    """Validate the formatting block of a template (§11, §12, §17)."""
    errors: list[str] = []
    if formatting is None:
        return errors
    if not isinstance(formatting, dict):
        return ["formatting: must be an object"]

    for key, value in formatting.items():
        if key not in ALLOWED_FORMAT_KEYS:
            errors.append(f"formatting.{key}: not an allowed configuration key")
            continue
        if key.endswith("_font") and isinstance(value, str) and value not in ALLOWED_FONTS:
            errors.append(
                f"formatting.{key}: font {value!r} not in the safe font allowlist"
            )
        if key.endswith("_color") and isinstance(value, str) and not re.fullmatch(
            r"[0-9A-Fa-f]{6}", value
        ):
            errors.append(f"formatting.{key}: color must be a 6-digit hex value")
        if key in ("body_size_pt",) and isinstance(value, (int, float)):
            if not (6 <= float(value) <= 24):
                errors.append(f"formatting.{key}: body size must be between 6 and 24 pt")
        if key == "citation_style" and isinstance(value, str) and value not in {"numbered"}:
            errors.append(f"formatting.{key}: unsupported citation style {value!r}")

    margins = formatting.get("margins_cm")
    if isinstance(margins, dict):
        for side, cm in margins.items():
            if not isinstance(cm, (int, float)) or not (0.5 <= float(cm) <= 6):
                errors.append(
                    f"formatting.margins_cm.{side}: margin must be between 0.5 and 6 cm"
                )

    _scan_unsafe_strings(formatting, errors, "formatting")
    return errors


def validate_classification_marking(marking: Any) -> list[str]:
    """Validate a classification marking (§26 bounded chars + length)."""
    if marking is None:
        return []
    if not isinstance(marking, str) or not marking.strip():
        return ["classification_marking: must be a non-empty string"]
    if len(marking) > _MAX_MARKING_LEN:
        return [f"classification_marking: exceeds maximum length {_MAX_MARKING_LEN}"]
    if not _MARKING_RE.fullmatch(marking):
        return ["classification_marking: contains disallowed characters"]
    return []


def validate_template_config(
    sections: Any,
    formatting: Any = None,
    *,
    classification_marking: Any = None,
) -> list[str]:
    """Validate a complete template configuration (§12).

    Returns a list of error strings; an empty list means the configuration is
    safe and well-formed. This must pass before a template can be activated.
    """
    errors: list[str] = []
    errors.extend(validate_sections(sections))
    errors.extend(validate_formatting(formatting))
    errors.extend(validate_classification_marking(classification_marking))
    return errors
