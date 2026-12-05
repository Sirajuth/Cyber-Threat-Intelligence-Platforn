"""Visual summaries rendered from stored, traceable data (§22).

No external charting library is available in this environment (matplotlib is not
a dependency), and §2/§22 forbid adding heavy/office-suite infrastructure. These
summaries are therefore rendered **natively** with python-docx using a shaded-bar
table: deterministic, bounded, dependency-free, and openable in any Word
processor. Every chart embeds a title, category labels, bounded bar values, and a
data-source note. No values are invented — a chart with no data renders an
explicit "insufficient information" notice rather than an empty graphic.
"""

from __future__ import annotations

from typing import Any

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import nsdecls
from docx.oxml import parse_xml
from docx.shared import Pt, RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph

# Accessible, colorblind-aware palette (§22 accessible colors).
_PALETTE = ["1F3864", "2E74B5", "5B9BD5", "9DC3E6", "7F7F7F", "A6A6A6"]
_MAX_BARS = 12          # §22/§44 bounded dimensions
_MAX_LABEL_LEN = 40
_BAR_UNIT = "█"


def _shade(cell: Any, hex_color: str) -> None:
    shading = parse_xml(
        f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{hex_color}"/>'
    )
    cell._tc.get_or_add_tcPr().append(shading)


def distribution_from_rows(
    rows: list[list[str]], value_column: int, *, label_column: int | None = None
) -> dict[str, int]:
    """Build a category->count distribution from stored table rows (§22).

    Deterministic; only counts values that already exist in the data. Ties are
    ordered by category name for stable output.
    """
    counts: dict[str, int] = {}
    for row in rows:
        if value_column >= len(row):
            continue
        key = row[value_column] if label_column is None else row[label_column]
        key = (key or "").strip()
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:_MAX_BARS])


def confidence_distribution(synthesis: dict[str, Any]) -> dict[str, int]:
    """Confidence-band distribution across key findings (§22)."""
    counts: dict[str, int] = {}
    for finding in synthesis.get("key_findings") or []:
        if not isinstance(finding, dict):
            continue
        band = (str(finding.get("confidence") or "UNKNOWN")).upper()
        counts[band] = counts.get(band, 0) + 1
    return dict(sorted(counts.items()))


def render_bar_chart(
    container,
    *,
    title: str,
    data: dict[str, int],
    language: str,
    source_note: str,
    value_label: str | None = None,
) -> None:
    """Render a bounded horizontal bar chart as a shaded table (§22).

    ``container`` is a Document or a _Cell. Deterministic: bar length is
    proportional to value/max within the dataset (never invented).
    """
    total = sum(data.values())
    max_value = max(data.values()) if data else 0

    p: Paragraph = container.add_paragraph()
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)

    if not data:
        notice = ("Insufficient data to render this chart."
                  if language == "en" else
                  "Data tidak memadai untuk menampilkan grafik ini.")
        ep = container.add_paragraph()
        er = ep.add_run(notice)
        er.italic = True
        _note(container, source_note, language)
        return

    unit = value_label or ("count" if language == "en" else "jumlah")

    table: Table = container.add_table(rows=0, cols=3)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False

    for idx, (category, value) in enumerate(data.items()):
        row = table.add_row().cells
        label = (category[:_MAX_LABEL_LEN] + "…") if len(category) > _MAX_LABEL_LEN else category
        row[0].text = ""
        row[0].width = Pt(140)
        lp = row[0].paragraphs[0]
        lr = lp.add_run(label)
        lr.font.size = Pt(9)

        bar_len = max(1, round((value / max_value) * 20)) if max_value else 1
        color = _PALETTE[idx % len(_PALETTE)]
        row[1].text = ""
        bp = row[1].paragraphs[0]
        br = bp.add_run(_BAR_UNIT * bar_len)
        br.font.size = Pt(10)
        br.font.color.rgb = RGBColor.from_string(color)
        _shade(row[1], "F2F5FA")

        row[2].text = ""
        vp = row[2].paragraphs[0]
        vr = vp.add_run(f"{value}")
        vr.font.size = Pt(9)
        vp.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    _note(container, f"{source_note} — n={total} {unit}", language)


def _note(container, text: str, language: str) -> None:
    p = container.add_paragraph()
    r = p.add_run(text)
    r.italic = True
    r.font.size = Pt(8)
    r.font.color.rgb = RGBColor(0x80, 0x80, 0x80)
