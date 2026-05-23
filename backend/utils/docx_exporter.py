"""
utils/docx_exporter.py
=======================
Generates a professional .docx proposal document from the 6 proposal sections.

Uses python-docx to create a formatted Word document with:
  - Cover page with RFP title, client name, vendor name, date
  - Table of contents (manual)
  - Each of the 6 sections as Heading 1 with body text
  - Pricing section includes a formatted table
  - Header with vendor name on every page
  - Footer with page numbers

Called by: GET /api/proposal/{rfp_id}/export
"""

import io
import re
from datetime import datetime

from docx import Document
from docx.shared import Pt, Inches, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


def _set_cell_bg(cell, hex_color: str):
    """Set table cell background colour."""
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd  = OxmlElement('w:shd')
    shd.set(qn('w:val'),   'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'),  hex_color)
    tcPr.append(shd)


def _add_page_number(paragraph):
    """Add auto page number field to a paragraph."""
    run = paragraph.add_run()
    fldChar1 = OxmlElement('w:fldChar')
    fldChar1.set(qn('w:fldCharType'), 'begin')
    instrText = OxmlElement('w:instrText')
    instrText.text = 'PAGE'
    fldChar2 = OxmlElement('w:fldChar')
    fldChar2.set(qn('w:fldCharType'), 'end')
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)


def _parse_pricing_table(content: str) -> list:
    """
    Extract pricing table rows from section 6 content.
    Returns list of (col1, col2, col3, col4, col5) tuples.
    """
    rows = []
    lines = content.split('\n')
    for line in lines:
        if '|' in line and not line.strip().startswith('---'):
            cols = [c.strip() for c in line.strip().strip('|').split('|')]
            if len(cols) >= 2 and cols[0]:
                rows.append(cols)
    return rows


def generate_proposal_docx(
    sections: list,
    rfp_title: str,
    client_name: str,
    vendor_name: str = "NovaSpark Technologies Pvt. Ltd.",
) -> bytes:
    """
    Generate a .docx proposal document from the 6 sections.

    Args:
      sections:    list of {section_number, title, content} dicts
      rfp_title:   title of the RFP
      client_name: name of the issuing organisation
      vendor_name: name of the bidding company

    Returns: bytes of the .docx file
    """
    doc = Document()

    # ── Page setup ────────────────────────────────────────────────────────────
    section = doc.sections[0]
    section.page_width  = Cm(21)    # A4
    section.page_height = Cm(29.7)
    section.left_margin   = Inches(1.25)
    section.right_margin  = Inches(1.25)
    section.top_margin    = Inches(1.0)
    section.bottom_margin = Inches(1.0)

    # ── Styles ────────────────────────────────────────────────────────────────
    styles = doc.styles

    # Normal text
    normal = styles['Normal']
    normal.font.name = 'Calibri'
    normal.font.size = Pt(11)

    # Heading 1
    h1 = styles['Heading 1']
    h1.font.name  = 'Calibri'
    h1.font.size  = Pt(14)
    h1.font.bold  = True
    h1.font.color.rgb = RGBColor(0x1F, 0x49, 0x7D)

    # Heading 2
    h2 = styles['Heading 2']
    h2.font.name  = 'Calibri'
    h2.font.size  = Pt(12)
    h2.font.bold  = True
    h2.font.color.rgb = RGBColor(0x2E, 0x75, 0xB6)

    # ── Header (vendor name on all pages) ────────────────────────────────────
    header = section.header
    hp = header.paragraphs[0]
    hp.text = vendor_name
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.runs[0].font.size  = Pt(9)
    hp.runs[0].font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)

    # ── Footer (page number) ──────────────────────────────────────────────────
    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.add_run("Page ").font.size = Pt(9)
    _add_page_number(fp)

    # ── Cover Page ────────────────────────────────────────────────────────────
    doc.add_paragraph()
    doc.add_paragraph()

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_p.add_run("PROPOSAL RESPONSE")
    title_run.font.size  = Pt(24)
    title_run.font.bold  = True
    title_run.font.color.rgb = RGBColor(0x1F, 0x49, 0x7D)

    doc.add_paragraph()

    rfp_p = doc.add_paragraph()
    rfp_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rfp_run = rfp_p.add_run(rfp_title)
    rfp_run.font.size  = Pt(14)
    rfp_run.font.bold  = True
    rfp_run.font.color.rgb = RGBColor(0x2E, 0x75, 0xB6)

    doc.add_paragraph()

    for label, value in [
        ("Submitted to:",   client_name),
        ("Submitted by:",   vendor_name),
        ("Date:",           datetime.now().strftime("%B %d, %Y")),
        ("Document Status:", "Draft — For Review"),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_label = p.add_run(f"{label}  ")
        run_label.font.size = Pt(11)
        run_label.font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)
        run_value = p.add_run(value)
        run_value.font.size = Pt(11)
        run_value.font.bold = True

    # Divider line under cover
    div_p = doc.add_paragraph()
    div_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    div_p.add_run("─" * 60).font.color.rgb = RGBColor(0xCC, 0xCC, 0xCC)

    # Page break after cover
    doc.add_page_break()

    # ── Table of Contents ─────────────────────────────────────────────────────
    toc_heading = doc.add_paragraph("Table of Contents", style='Heading 1')
    doc.add_paragraph()

    toc_items = [
        (1, "Executive Summary"),
        (2, "Understanding of the Requirement"),
        (3, "Solution"),
        (4, "Delivery Approach"),
        (5, "Other Value Adds"),
        (6, "Pricing"),
    ]
    for num, title in toc_items:
        p = doc.add_paragraph()
        run = p.add_run(f"{num}.  {title}")
        run.font.size  = Pt(11)
        run.font.color.rgb = RGBColor(0x2E, 0x75, 0xB6)
        p.paragraph_format.space_after = Pt(4)

    doc.add_page_break()

    # ── Proposal Sections ─────────────────────────────────────────────────────
    for sec in sections:
        # Section heading
        heading = doc.add_heading(
            f"{sec['section_number']}.  {sec['title']}", level=1
        )
        heading.paragraph_format.space_before = Pt(12)
        heading.paragraph_format.space_after  = Pt(6)

        content = sec.get("content", "")

        # For section 6 (Pricing) — try to render a table
        if sec["section_number"] == 6:
            _add_pricing_section(doc, content)
        else:
            _add_section_content(doc, content)

        # Space between sections
        doc.add_paragraph()

    # ── Confidentiality footer ────────────────────────────────────────────────
    doc.add_page_break()
    conf_p = doc.add_paragraph()
    conf_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    conf_run = conf_p.add_run(
        "This document is confidential and intended solely for the named recipient. "
        "Any reproduction or distribution without written consent is prohibited."
    )
    conf_run.font.size  = Pt(9)
    conf_run.font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)
    conf_run.font.italic = True

    # ── Save to bytes ─────────────────────────────────────────────────────────
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()


def _add_section_content(doc: Document, content: str):
    """
    Add section content to document, detecting sub-headings and paragraphs.
    Sub-section labels like "4a." or "DELIVERY METHODOLOGY" become Heading 2.
    """
    lines = content.split('\n')
    current_para_lines = []

    def flush_para():
        if current_para_lines:
            text = ' '.join(current_para_lines).strip()
            if text:
                p = doc.add_paragraph(text)
                p.paragraph_format.space_after  = Pt(6)
                p.paragraph_format.space_before = Pt(0)
                p.runs[0].font.size = Pt(11) if p.runs else None
            current_para_lines.clear()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush_para()
            continue

        # Detect sub-headings: lines starting with number+letter like "3a." or
        # ALL CAPS lines shorter than 60 chars, or lines ending with ":"
        is_subheading = (
            re.match(r'^\d+[a-e][.)]\s', stripped) or
            (stripped.isupper() and len(stripped) < 60 and not stripped.endswith('.')) or
            re.match(r'^[A-Z][A-Z\s]{5,40}:?\s*$', stripped)
        )

        if is_subheading:
            flush_para()
            h = doc.add_heading(stripped.rstrip(':'), level=2)
            h.paragraph_format.space_before = Pt(10)
            h.paragraph_format.space_after  = Pt(4)
        else:
            current_para_lines.append(stripped)

    flush_para()


def _add_pricing_section(doc: Document, content: str):
    """
    Add pricing section — renders narrative text and detects table rows.
    """
    lines = content.split('\n')
    table_started = False
    table_rows    = []
    prose_lines   = []

    for line in lines:
        stripped = line.strip()
        if '|' in stripped and not stripped.startswith('---'):
            table_started = True
            cols = [c.strip() for c in stripped.strip('|').split('|')]
            if any(c for c in cols):
                table_rows.append(cols)
        elif table_started and stripped.startswith('---'):
            continue  # skip separator rows
        else:
            if not table_started:
                if stripped:
                    prose_lines.append(stripped)

    # Add prose before table
    if prose_lines:
        p = doc.add_paragraph(' '.join(prose_lines[:8]))
        p.paragraph_format.space_after = Pt(10)

    # Add pricing table
    if table_rows:
        max_cols = max(len(r) for r in table_rows)
        table    = doc.add_table(rows=0, cols=max_cols)
        table.style = 'Table Grid'
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        for i, row_data in enumerate(table_rows):
            row = table.add_row()
            for j, cell_text in enumerate(row_data[:max_cols]):
                cell = row.cells[j]
                cell.text = cell_text
                cell.paragraphs[0].runs[0].font.size = Pt(10)
                # Header row styling
                if i == 0:
                    _set_cell_bg(cell, '1F497D')
                    cell.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    cell.paragraphs[0].runs[0].font.bold = True
                # Total/summary rows
                elif any(kw in cell_text.lower() for kw in ['total', 'grand', 'gst', 'margin']):
                    _set_cell_bg(cell, 'EBF3FB')
                    if 'grand' in cell_text.lower():
                        cell.paragraphs[0].runs[0].font.bold = True

        doc.add_paragraph()

    # Add remaining prose after table
    if len(prose_lines) > 8:
        p = doc.add_paragraph(' '.join(prose_lines[8:]))
        p.paragraph_format.space_after = Pt(6)