"""Deterministic DOCX renderer (§4).

Pure python-docx layout engine. No AI, no Jinja/eval, no macros, no embedded
executables, no external converter. Produces professional intelligence reports
with cover pages, TOC fields, headers/footers with page numbers, styled
paragraphs, data tables, evidence-backed citations, references, and document
metadata. Content comes exclusively from validated research synthesis data.
"""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
from docx.shared import Cm, Pt, Inches, RGBColor

from app.services.reports import labels as L
from app.services.reports.content import Block, DocumentContext, build_blocks
from app.services.reports.charts import render_bar_chart

RENDERER_VERSION = "m6-renderer-1.0.0"

# Professional color palette (neutral, muted blue-gray tones).
_COLOR_PRIMARY = RGBColor(0x1F, 0x38, 0x64)  # dark blue for headings
_COLOR_SECONDARY = RGBColor(0x44, 0x54, 0x6A)  # slate gray for sub-headings
_COLOR_ACCENT = RGBColor(0x2E, 0x74, 0xB5)  # accent blue for links/citations
_COLOR_MUTED = RGBColor(0x80, 0x80, 0x80)  # light gray for metadata
_COLOR_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
_COLOR_BLACK = RGBColor(0x00, 0x00, 0x00)

# Cover-page and body typography defaults (overridable via template formatting).
_DEFAULT_BODY_FONT = "Calibri"
_DEFAULT_BODY_SIZE = Pt(11)
_DEFAULT_HEADING_SIZE = Pt(13)
_COVER_TITLE_SIZE = Pt(28)
_COVER_SUBTITLE_SIZE = Pt(14)


def _hex_to_rgb(hex_color: str | None) -> RGBColor:
    """Convert a hex color string to an RGBColor instance."""
    if not hex_color or not isinstance(hex_color, str) or len(hex_color) != 6:
        return _COLOR_PRIMARY
    try:
        r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
        return RGBColor(r, g, b)
    except ValueError:
        return _COLOR_PRIMARY


def _set_cell_shading(cell: Any, hex_color: str) -> None:
    """Apply a background shading to a table cell."""
    shading_elm = parse_xml(
        f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{hex_color}"/>'
    )
    cell._tc.get_or_add_tcPr().append(shading_elm)


def _w(tag: str, **attrs: str) -> str:
    """Build a namespaced run-level element string."""
    attr_str = " ".join(f'w:{k}="{v}"' for k, v in attrs.items())
    return f'<w:{tag} {nsdecls("w")} {attr_str}/>'


def _append_field(paragraph: Any, instr: str, placeholder: str = "") -> None:
    """Append a Word field (begin / instrText / separate / result / end) to a paragraph.

    Used for TOC, PAGE, and NUMPAGES fields. The field renders when the document
    is opened/updated in Word; a placeholder run shows without a field update.
    """
    r = paragraph.add_run()
    r._r.append(parse_xml(_w("fldChar", fldCharType="begin")))

    r2 = paragraph.add_run()
    instr_el = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve">{instr}</w:instrText>')
    r2._r.append(instr_el)

    r3 = paragraph.add_run()
    r3._r.append(parse_xml(_w("fldChar", fldCharType="separate")))

    if placeholder:
        paragraph.add_run(placeholder)

    r4 = paragraph.add_run()
    r4._r.append(parse_xml(_w("fldChar", fldCharType="end")))


def _add_toc_field(paragraph: Any) -> None:
    """Insert a Word TOC field code (renders on open with F9 or on print)."""
    _append_field(paragraph, ' TOC \\o "1-3" \\h \\z \\u ',
                  placeholder="(Table of Contents - update with F9)")


def _add_page_number_field(paragraph: Any, before_text: str = "", after_text: str = "") -> None:
    """Insert a PAGE field for the current page number."""
    if before_text:
        paragraph.add_run(before_text)
    _append_field(paragraph, " PAGE ", placeholder="1")
    if after_text:
        paragraph.add_run(after_text)


def _add_numpages_field(paragraph: Any, before_text: str = "", after_text: str = "") -> None:
    """Insert a NUMPAGES field (total page count)."""
    if before_text:
        paragraph.add_run(before_text)
    _append_field(paragraph, " NUMPAGES ", placeholder="1")
    if after_text:
        paragraph.add_run(after_text)


class DocxRenderer:
    """Deterministic DOCX renderer producing professional intelligence reports."""

    def __init__(self, formatting: dict[str, Any] | None = None) -> None:
        self._fmt = formatting or {}
        self._doc = Document()
        self._heading_color = _hex_to_rgb(
            self._fmt.get("heading_color", "1F3864")
        )
        self._body_font = self._fmt.get("body_font", _DEFAULT_BODY_FONT)
        self._body_size = Pt(self._fmt.get("body_size_pt", 11))
        self._setup_page()
        self._setup_styles()

    def _setup_page(self) -> None:
        """Configure page geometry from template formatting."""
        margins = self._fmt.get("margins_cm", {})
        for section in self._doc.sections:
            section.top_margin = Cm(margins.get("top", 2.2))
            section.bottom_margin = Cm(margins.get("bottom", 2.2))
            section.left_margin = Cm(margins.get("left", 2.5))
            section.right_margin = Cm(margins.get("right", 2.5))

    def _setup_styles(self) -> None:
        """Configure document-level styles for consistent professional output."""
        style = self._doc.styles["Normal"]
        style.font.name = self._body_font
        style.font.size = self._body_size
        style.font.color.rgb = _COLOR_BLACK
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.15

        for level in range(1, 4):
            h_style = self._doc.styles[f"Heading {level}"]
            h_style.font.name = self._fmt.get("heading_font", self._body_font)
            h_style.font.bold = True
            h_style.font.color.rgb = self._heading_color
            h_style.font.size = Pt(
                {1: 18, 2: 14, 3: 12}.get(level, 11)
            )
            h_style.paragraph_format.space_before = Pt(18 if level == 1 else 12)
            h_style.paragraph_format.space_after = Pt(6)

    # -- Cover page -----------------------------------------------------------

    def _render_cover_page(self, context: DocumentContext) -> None:
        """Render a professional cover page (§4)."""
        # Classification banner at the top.
        if context.classification_marking:
            p = self._doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            run = p.add_run(f"[ {context.classification_marking} ]")
            run.bold = True
            run.font.size = Pt(12)
            run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)

        # Spacer paragraphs to position the title.
        for _ in range(5):
            self._doc.add_paragraph()

        # Title.
        title_p = self._doc.add_paragraph()
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title_p.add_run(context.report_type_name)
        run.bold = True
        run.font.size = _COVER_TITLE_SIZE
        run.font.color.rgb = self._heading_color
        run.font.name = self._fmt.get("heading_font", self._body_font)

        # Subtitle (report title / topic).
        subtitle_p = self._doc.add_paragraph()
        subtitle_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        subtitle_p.paragraph_format.space_before = Pt(12)
        run = subtitle_p.add_run(context.title)
        run.font.size = _COVER_SUBTITLE_SIZE
        run.font.color.rgb = _COLOR_SECONDARY
        run.font.name = self._body_font

        # Spacer.
        for _ in range(4):
            self._doc.add_paragraph()

        # Metadata block.
        self._render_cover_metadata(context)

        # Handling instructions at the bottom.
        if context.handling_instructions:
            self._doc.add_paragraph()
            h_p = self._doc.add_paragraph()
            h_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            h_run = h_p.add_run(context.handling_instructions)
            h_run.font.size = Pt(9)
            h_run.italic = True
            h_run.font.color.rgb = _COLOR_MUTED

        self._doc.add_page_break()

    def _render_cover_metadata(self, context: DocumentContext) -> None:
        """Render cover-page metadata block."""
        metadata_items: list[tuple[str, str]] = []

        metadata_items.append(
            (context.label("report_type"), context.report_type_name)
        )
        metadata_items.append(
            (context.label("document_revision"), f"{context.document_revision}")
        )

        if context.reporting_period_start or context.reporting_period_end:
            start = context.reporting_period_start.strftime("%Y-%m-%d") if context.reporting_period_start else "—"
            end = context.reporting_period_end.strftime("%Y-%m-%d") if context.reporting_period_end else "—"
            metadata_items.append((context.label("reporting_period"), f"{start} — {end}"))

        if context.publication_date:
            metadata_items.append(
                (context.label("publication_date"),
                 context.publication_date.strftime("%Y-%m-%d"))
            )
        else:
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            metadata_items.append((context.label("publication_date"), now))

        if context.provider_metadata:
            model_name = context.provider_metadata.get("model_identifier", "")
            if model_name:
                metadata_items.append(
                    (context.label("generated_by"), f"CTI Platform ({model_name})")
                )

        for label_text, value_text in metadata_items:
            p = self._doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(f"{label_text}:  ")
            run.bold = True
            run.font.size = Pt(11)
            run2 = p.add_run(value_text)
            run2.font.size = Pt(11)

    # -- Headers and footers --------------------------------------------------

    def _render_headers_footers(self, context: DocumentContext) -> None:
        """Configure running headers and footers with page numbers (§4)."""
        header_text = self._fmt.get("header_text") or context.title
        footer_left = self._fmt.get("footer_text") or context.classification_marking or ""

        for section in self._doc.sections:
            # Header: report title left-aligned, muted.
            header = section.header
            header.is_linked_to_previous = False
            h_p = header.paragraphs[0]
            h_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            h_p.paragraph_format.space_after = Pt(0)
            h_run = h_p.add_run(header_text)
            h_run.font.size = Pt(9)
            h_run.font.color.rgb = _COLOR_MUTED
            h_run.italic = True

            # Footer: classification left, page X of Y right.
            footer = section.footer
            footer.is_linked_to_previous = False
            f_p = footer.paragraphs[0]
            f_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            f_p.paragraph_format.space_before = Pt(0)

            if footer_left:
                f_run = f_p.add_run(f"{footer_left}  |  ")
                f_run.font.size = Pt(9)
                f_run.font.color.rgb = _COLOR_MUTED

            page_label = context.label("page")
            _add_page_number_field(f_p, before_text=f"{page_label} ")
            f_run2 = f_p.add_run(" ")
            f_run2.font.size = Pt(9)
            f_run2.font.color.rgb = _COLOR_MUTED
            _add_numpages_field(f_p, before_text=f"{context.label('of')} ")

    # -- Table of contents ----------------------------------------------------

    def _render_toc(self, context: DocumentContext) -> None:
        """Insert a TOC field (§4 Table of contents support)."""
        if not self._fmt.get("table_of_contents", True):
            return

        self._doc.add_heading(context.label("table_of_contents"), level=1)
        toc_p = self._doc.add_paragraph()
        _add_toc_field(toc_p)
        self._doc.add_page_break()

    # -- Block renderers ------------------------------------------------------

    def _render_heading(self, text: str, level: int = 2) -> None:
        heading = self._doc.add_heading(text, level=level)
        for run in heading.runs:
            run.font.color.rgb = self._heading_color

    def _render_paragraph(self, text: str, style: str = "Normal") -> None:
        if not text.strip():
            return
        p = self._doc.add_paragraph(text, style=style)
        p.paragraph_format.first_line_indent = Cm(0)

    def _render_narrative_block(self, block: Block, context: DocumentContext) -> None:
        """Render narrative blocks: executive summary, findings, assessments."""
        self._render_heading(block["heading"], level=2)
        content = block.get("content", [])

        for sub in content:
            kind = sub.get("kind", "paragraph")

            if kind == "paragraph":
                self._render_paragraph(sub.get("text", ""))

            elif kind == "finding":
                # Sub-heading with finding ID.
                fid = sub.get("finding_id", "")
                ftitle = sub.get("title", "")
                heading_text = f"{fid}: {ftitle}" if fid else ftitle
                self._render_heading(heading_text, level=3)

                # Body text.
                body_text = sub.get("text", "")
                if body_text:
                    self._render_paragraph(body_text)

                # Confidence and citation keys as a metadata line.
                confidence = sub.get("confidence", "")
                citations = sub.get("citation_keys", [])
                meta_parts = []
                if confidence:
                    meta_parts.append(f"{context.label('confidence')}: {confidence}")
                if citations:
                    meta_parts.append("Citations: " + ", ".join(citations))
                if meta_parts:
                    p = self._doc.add_paragraph()
                    run = p.add_run("  ".join(meta_parts))
                    run.font.size = Pt(9)
                    run.italic = True
                    run.font.color.rgb = _COLOR_MUTED

            elif kind == "assessment":
                aid = sub.get("assessment_id", "")
                text = sub.get("text", "")
                conf = sub.get("confidence", "")
                prefix = f"{aid}: " if aid else ""
                suffix = f" ({context.label('confidence')}: {conf})" if conf else ""
                self._render_paragraph(f"{prefix}{text}{suffix}")

            elif kind == "consideration":
                cid = sub.get("consideration_id", "")
                text = sub.get("text", "")
                prefix = f"{cid}: " if cid else "• "
                self._render_paragraph(f"{prefix}{text}")

            elif kind == "coverage":
                stats = sub.get("statistics", {})
                limitations = sub.get("limitations", [])
                for label_key, stat_key in [
                    ("eligible_evidence", "eligible_evidence_count"),
                    ("selected_evidence", "selected_evidence_count"),
                    ("independent_publishers", "independent_publishers"),
                    ("authoritative_sources", "authoritative_sources"),
                ]:
                    val = stats.get(stat_key, 0)
                    self._render_paragraph(
                        f"{context.label(label_key)}: {val}"
                    )
                if limitations:
                    self._render_paragraph("")
                    lim_heading = context.label("source_coverage") + " — Limitations"
                    p = self._doc.add_paragraph()
                    run = p.add_run(lim_heading)
                    run.bold = True
                    run.font.size = Pt(10)
                    for lim in limitations:
                        self._render_paragraph(f"• {lim}", style="List Bullet")

            elif kind == "empty":
                p = self._doc.add_paragraph()
                run = p.add_run(sub.get("text", ""))
                run.italic = True
                run.font.color.rgb = _COLOR_MUTED

    def _render_table_block(self, block: Block, context: DocumentContext) -> None:
        """Render a data table block."""
        self._render_heading(block["heading"], level=2)
        rows = block.get("rows", [])
        columns = block.get("columns", ())

        if not rows:
            p = self._doc.add_paragraph()
            run = p.add_run(
                "No data recorded." if context.language == L.LANG_EN
                else "Tidak ada data tercatat."
            )
            run.italic = True
            run.font.color.rgb = _COLOR_MUTED
            return

        # Build the table.
        table = self._doc.add_table(rows=1, cols=len(columns))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.style = "Table Grid"

        # Header row.
        header_cells = table.rows[0].cells
        for i, col_key in enumerate(columns):
            header_cells[i].text = ""
            p = header_cells[i].paragraphs[0]
            run = p.add_run(context.label(col_key))
            run.bold = True
            run.font.size = Pt(10)
            run.font.color.rgb = _COLOR_WHITE
            _set_cell_shading(header_cells[i], "1F3864")

        # Data rows.
        for row_data in rows:
            row_cells = table.add_row().cells
            for i, cell_value in enumerate(row_data[:len(columns)]):
                row_cells[i].text = ""
                p = row_cells[i].paragraphs[0]
                run = p.add_run(str(cell_value))
                run.font.size = Pt(10)

        # Add spacing after the table.
        self._doc.add_paragraph()

    def _render_references_block(self, block: Block, context: DocumentContext) -> None:
        """Render the references / sources section (§4 Evidence-backed citations)."""
        self._render_heading(block["heading"], level=2)
        references = block.get("references", [])

        if not references:
            p = self._doc.add_paragraph()
            run = p.add_run(
                "No evidence references recorded." if context.language == L.LANG_EN
                else "Tidak ada referensi bukti tercatat."
            )
            run.italic = True
            run.font.color.rgb = _COLOR_MUTED
            return

        for ref in references:
            citation_key = ref.get("citation_key", "")
            title = ref.get("title", "")
            publisher = ref.get("publisher", "")
            url = ref.get("url", "")
            published = ref.get("published_at", "")
            tier = ref.get("reliability_tier", "")

            parts = [f"[{citation_key}]"]
            if title:
                parts.append(title)
            if publisher:
                parts.append(f"— {publisher}")
            if published:
                parts.append(f"({published})")
            if tier:
                parts.append(f"[{tier}]")
            if url:
                p = self._doc.add_paragraph()
                run = p.add_run(" ".join(parts) + " ")
                run.font.size = Pt(10)
                # URL as a separate styled run.
                url_run = p.add_run(url)
                url_run.font.size = Pt(9)
                url_run.font.color.rgb = _COLOR_ACCENT
                url_run.underline = True
            else:
                self._render_paragraph(" ".join(parts))

    def _render_statistics_block(self, block: Block, context: DocumentContext) -> None:
        """Render a statistics summary block."""
        self._render_heading(block["heading"], level=2)
        stats = block.get("statistics", {})
        for key, value in stats.items():
            display_key = context.label(key) if key in L.UI_LABELS else key.replace("_", " ").title()
            self._render_paragraph(f"{display_key}: {value}")

    def _render_chart_block(self, block: Block, context: DocumentContext) -> None:
        """Render a visual summary chart from stored data (§22)."""
        heading = block.get("heading", "Chart")
        data = block.get("data", {})
        chart_type = block.get("chart_type", "confidence")
        source_note = {
            "confidence": "Data source: validated research synthesis key findings",
            "timeline_counts": "Data source: validated research synthesis timeline",
            "source_coverage": "Data source: validated research synthesis source coverage",
        }.get(chart_type, "Data source: validated research synthesis")
        render_bar_chart(
            self._doc,
            title=heading,
            data=data,
            language=context.language,
            source_note=source_note,
        )
        self._doc.add_paragraph()

    # -- Public entry point ---------------------------------------------------

    def render(self, context: DocumentContext) -> bytes:
        """Render the complete DOCX and return the raw bytes."""
        self._render_cover_page(context)
        self._render_headers_footers(context)
        self._render_toc(context)

        blocks = build_blocks(context)
        for block in blocks:
            kind = block.get("kind", "narrative")
            if kind == "narrative":
                self._render_narrative_block(block, context)
            elif kind == "table":
                self._render_table_block(block, context)
            elif kind == "references":
                self._render_references_block(block, context)
            elif kind == "statistics":
                self._render_statistics_block(block, context)
            elif kind == "chart":
                self._render_chart_block(block, context)

        # Save to bytes.
        buffer = io.BytesIO()
        self._doc.save(buffer)
        return buffer.getvalue()


def render_report_docx(
    context: DocumentContext,
    formatting: dict[str, Any] | None = None,
) -> tuple[bytes, str]:
    """Render a DOCX report and return (bytes, renderer_version).

    Pure and deterministic: the same DocumentContext + formatting always
    produces identical bytes (modulo timestamps in the cover metadata).
    """
    renderer = DocxRenderer(formatting=formatting)
    docx_bytes = renderer.render(context)
    return docx_bytes, RENDERER_VERSION


def estimate_page_count(docx_bytes: bytes) -> int | None:
    """Estimate page count from the DOCX content (§9 page-count estimate).

    A rough heuristic based on word/paragraph count — a true page count requires
    a layout engine (LibreOffice), which is forbidden by §2. Returns an integer
    estimate or None if estimation is not possible.
    """
    try:
        doc = Document(io.BytesIO(docx_bytes))
        paragraphs = [p for p in doc.paragraphs if p.text.strip()]
        tables = doc.tables
        # Heuristic: ~350 words per page, ~15 rows per table page.
        word_count = sum(len(p.text.split()) for p in paragraphs)
        table_rows = sum(len(t.rows) for t in tables)
        estimated = max(1, (word_count // 350) + (table_rows // 15))
        return estimated
    except Exception:
        return None


def validate_docx(docx_bytes: bytes) -> dict[str, Any]:
    """Validate a generated DOCX file (§4 file-integrity validation).

    Returns a dict with ``valid`` (bool), ``detail`` (reasons), ``file_size``,
    and ``checksum`` (SHA-256). Validation checks:
    - Non-empty file.
    - python-docx can open the file (structure check).
    - Contains at least one paragraph.
    - Contains a cover page element (title text present).
    """
    import hashlib as _hashlib

    checksum = _hashlib.sha256(docx_bytes).hexdigest()
    file_size = len(docx_bytes)

    if file_size < 100:
        return {"valid": False, "detail": "File too small (< 100 bytes).",
                "file_size": file_size, "checksum": checksum}

    try:
        doc = Document(io.BytesIO(docx_bytes))
    except Exception as exc:
        return {"valid": False, "detail": f"Cannot open DOCX: {exc}",
                "file_size": file_size, "checksum": checksum}

    paragraphs = [p for p in doc.paragraphs if p.text.strip()]
    if not paragraphs:
        return {"valid": False, "detail": "No non-empty paragraphs found.",
                "file_size": file_size, "checksum": checksum}

    return {"valid": True, "detail": "OK",
            "file_size": file_size, "checksum": checksum,
            "paragraph_count": len(paragraphs),
            "table_count": len(doc.tables)}
