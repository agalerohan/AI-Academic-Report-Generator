import io
import re
from pathlib import Path
from typing import Any, Optional

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

from app.core.config import get_settings
from app.core.storage import resolve_storage_path
from app.models.models import Report, ReportDiagram, ReportReference, ReportSection

settings = get_settings()
BLACK = RGBColor(0x00, 0x00, 0x00)


def _to_roman(num: int) -> str:
    vals = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    res = []
    n = max(1, int(num))
    for v, sym in vals:
        while n >= v:
            res.append(sym)
            n -= v
    return "".join(res)


def _resolve_logo_path(filename: str) -> Optional[Path]:
    if not filename:
        return None
    for candidate in (
        settings.storage_path / "template_assets" / filename,
        Path(settings.TEMPLATE_ASSETS_DIR) / filename,
    ):
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _configure_section_page(section, tpl_cfg: dict[str, Any]):
    ps = tpl_cfg.get("page_setup", {})
    m = ps.get("margins_in", {"left": 1.5, "right": 1.0, "top": 1.0, "bottom": 1.0, "header": 0.5, "footer": 0.5})
    section.page_width = Inches(float(ps.get("width_in", 8.27)))
    section.page_height = Inches(float(ps.get("height_in", 11.69)))
    section.left_margin = Inches(float(m.get("left", 1.5)))
    section.right_margin = Inches(float(m.get("right", 1.0)))
    section.top_margin = Inches(float(m.get("top", 1.0)))
    section.bottom_margin = Inches(float(m.get("bottom", 1.0)))
    section.header_distance = Inches(float(m.get("header", 0.5)))
    section.footer_distance = Inches(float(m.get("footer", 0.5)))


def _set_section_page_number_format(section, fmt: Optional[str], start: Optional[int] = None):
    """Set w:pgNumType (lowerRoman / decimal) and optionally add PAGE field to footer."""
    sectPr = section._sectPr
    for old in sectPr.findall(qn("w:pgNumType")):
        sectPr.remove(old)
    if fmt is not None:
        pgNumType = OxmlElement("w:pgNumType")
        pgNumType.set(qn("w:fmt"), fmt)
        if start is not None:
            pgNumType.set(qn("w:start"), str(start))
        sectPr.append(pgNumType)


def _configure_footer_page_number(section, enabled: bool, font_family: str = "Times New Roman", align: str = "center"):
    section.footer.is_linked_to_previous = False
    ftr = section.footer
    for p in list(ftr.paragraphs):
        p.text = ""
    p = ftr.paragraphs[0] if ftr.paragraphs else ftr.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if align == "right" else WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    if not enabled:
        return
    run = p.add_run()
    run.font.name = font_family
    run.font.size = Pt(11)
    run.font.color.rgb = BLACK
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def _set_run_font(run, font_family: str, size_pt: float, bold: bool = False, italic: bool = False):
    run.font.name = font_family
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = BLACK
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
        rFonts.set(qn(f"w:{attr}"), font_family)


def _add_styled_paragraph(
    doc: Document,
    text: str,
    font_family: str = "Times New Roman",
    size_pt: float = 12.0,
    bold: bool = False,
    italic: bool = False,
    align: str = "justify",
    line_spacing: float = 1.5,
    first_indent_cm: float = 0.0,
    space_before_pt: float = 0.0,
    space_after_pt: float = 6.0,
    keep_with_next: bool = False,
    page_break_before: bool = False,
    style_name: Optional[str] = None,
):
    p = doc.add_paragraph(style=style_name) if style_name else doc.add_paragraph()
    align_map = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }
    p.alignment = align_map.get(align, WD_ALIGN_PARAGRAPH.JUSTIFY)
    pf = p.paragraph_format
    pf.line_spacing = line_spacing
    pf.first_line_indent = Cm(first_indent_cm)
    pf.space_before = Pt(space_before_pt)
    pf.space_after = Pt(space_after_pt)
    pf.keep_with_next = keep_with_next
    pf.page_break_before = page_break_before
    if text:
        run = p.add_run(text)
        _set_run_font(run, font_family, size_pt, bold=bold, italic=italic)
    return p


def _set_table_borders(table, bordered: bool = True):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    if bordered:
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
            '<w:left w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
            '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
            '<w:right w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
            '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
            '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
            "</w:tblBorders>"
        )
    else:
        borders = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
            "</w:tblBorders>"
        )
    tblPr.append(borders)


def _mark_header_row(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))


def _prevent_row_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))


def _format_student_phrase(students) -> str:
    if not students:
        return "Mr./Ms. Student Name (PRN No. Pending)"
    items = []
    for st in students:
        sal = (st.salutation or "Mr./Ms.").strip()
        prn = f" (PRN No. {st.prn_number})" if st.prn_number else ""
        items.append(f"{sal} {st.full_name}{prn}")
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def _add_cover_page(doc: Document, report: Report, tpl_cfg: dict[str, Any], font: str):
    inst = tpl_cfg.get("institution", {})
    fac = report.faculty_info_json or {}
    profiles = {p["id"]: p for p in tpl_cfg.get("report_profiles", [])}
    prof = profiles.get(report.report_type, {})
    report_label = prof.get("label") or inst.get("default_report_type", "Seminar & Mini-Project Report")
    degree_name = prof.get("degree_name") or inst.get("degree_name", "Bachelor of Technology in Artificial Intelligence and Data Science")
    university = fac.get("university_name") or inst.get("university_name", "Dr. Babasaheb Ambedkar Technological University, Lonere")
    dept = fac.get("department_name") or inst.get("department_name", "Department of Artificial Intelligence and Data Science")
    guide = fac.get("guide_name") or "Project Guide"
    acad_year = report.academic_year or inst.get("default_academic_year", "2026 – 2027")

    _add_styled_paragraph(doc, university, font, 16, bold=True, align="center", line_spacing=1.2, space_after_pt=8)

    # DBATU Crest
    uni_logo = _resolve_logo_path(inst.get("logos", {}).get("university_cover", "dbatu_logo_cover.jpg"))
    if uni_logo:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(8)
        p.add_run().add_picture(str(uni_logo), width=Inches(0.85))

    _add_styled_paragraph(doc, "A", font, 12, bold=True, align="center", line_spacing=1.2, space_after_pt=2)
    _add_styled_paragraph(doc, report_label, font, 16, bold=True, align="center", line_spacing=1.2, space_after_pt=2)
    _add_styled_paragraph(doc, "on", font, 14, bold=True, align="center", line_spacing=1.2, space_after_pt=6)
    _add_styled_paragraph(doc, f"“{report.title}”", font, 16, bold=True, align="center", line_spacing=1.35, space_after_pt=10)
    _add_styled_paragraph(
        doc,
        f"Submitted in partial fulfillment of the requirements of the degree of {degree_name}",
        font, 14, bold=False, align="center", line_spacing=1.35, space_after_pt=8,
    )
    _add_styled_paragraph(doc, "by", font, 14, bold=False, align="center", line_spacing=1.2, space_after_pt=6)

    students = report.students or []
    if students:
        for st in students:
            sal = (st.salutation or "Mr./Ms.").strip()
            _add_styled_paragraph(doc, f"{sal} {st.full_name}", font, 14, bold=True, align="center", line_spacing=1.15, space_after_pt=1)
            if st.prn_number:
                _add_styled_paragraph(doc, f"PRN No.: {st.prn_number}", font, 13, bold=True, align="center", line_spacing=1.15, space_after_pt=5)
    else:
        _add_styled_paragraph(doc, "Student Name (Pending Entry)", font, 14, bold=True, align="center", line_spacing=1.2, space_after_pt=6)

    _add_styled_paragraph(doc, "Under the guidance of", font, 14, bold=False, align="center", line_spacing=1.2, space_before_pt=8, space_after_pt=2)
    _add_styled_paragraph(doc, guide, font, 15, bold=True, align="center", line_spacing=1.2, space_after_pt=8)

    # CSMSS Logo
    col_logo = _resolve_logo_path(inst.get("logos", {}).get("college_cover", "csmss_coe_logo_hd.png"))
    if col_logo:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(6)
        p.add_run().add_picture(str(col_logo), width=Inches(1.35))

    _add_styled_paragraph(doc, dept, font, 14, bold=True, align="center", line_spacing=1.2, space_after_pt=4)
    cover_lines = inst.get("college_cover_lines") or [fac.get("college_name") or inst.get("college_name", "")]
    for line in cover_lines:
        _add_styled_paragraph(doc, line, font, 14, bold=True, align="center", line_spacing=1.15, space_after_pt=1)
    _add_styled_paragraph(doc, f"Academic Year: {acad_year}", font, 14, bold=True, align="center", line_spacing=1.2, space_before_pt=6, space_after_pt=0)


def _add_signature_block(doc: Document, fac: dict[str, Any], inst: dict[str, Any], font: str, include_examiner: bool = False):
    guide = fac.get("guide_name") or "Project Guide"
    hod = fac.get("hod_name") or inst.get("default_hod_name", "Dr. S. R. Zanwar")
    principal = fac.get("principal_name") or inst.get("default_principal_name", "Dr. G. B. Dongre")
    dept = fac.get("department_name") or inst.get("department_name", "Department of Artificial Intelligence and Data Science")
    college = fac.get("college_name") or inst.get("college_name", "CSMSS Chh. Shahu College of Engineering, Kanchanwadi, Chhatrapati Sambhajinagar")

    # Blank vertical space intentionally preserved for physical authorized signatures
    _add_styled_paragraph(doc, "", font, 12, space_after_pt=18)

    tbl = doc.add_table(rows=4, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, bordered=False)
    col_data = [
        (guide, hod),
        ("Guide", "HOD"),
        (dept, dept),
        (college, college),
    ]
    for r_i, (left_txt, right_txt) in enumerate(col_data):
        _prevent_row_split(tbl.rows[r_i])
        for c_i, txt in enumerate((left_txt, right_txt)):
            cell = tbl.rows[r_i].cells[c_i]
            cell.width = Inches(2.85)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            run = p.add_run(txt)
            _set_run_font(run, font, 11.5 if r_i >= 2 else 12.0, bold=(r_i <= 1))

    if include_examiner:
        _add_styled_paragraph(doc, "", font, 12, space_after_pt=16)
        _add_styled_paragraph(doc, "Examiners Name & Sign", font, 13, bold=False, align="center", line_spacing=1.2, space_after_pt=16)
        _add_styled_paragraph(doc, "__________________________________", font, 13, bold=False, align="center", line_spacing=1.2, space_after_pt=18)
    else:
        _add_styled_paragraph(doc, "", font, 12, space_after_pt=24)

    _add_styled_paragraph(doc, principal, font, 12, bold=True, align="center", line_spacing=1.2, space_after_pt=1)
    _add_styled_paragraph(doc, "Principal", font, 12, bold=True, align="center", line_spacing=1.2, space_after_pt=1)
    _add_styled_paragraph(doc, college, font, 11.5, bold=False, align="center", line_spacing=1.2, space_after_pt=0)


def _add_certificates(doc: Document, report: Report, tpl_cfg: dict[str, Any], font: str):
    inst = tpl_cfg.get("institution", {})
    fac = report.faculty_info_json or {}
    tpl_fm = tpl_cfg.get("front_pages", {}).get("templates", {})
    profiles = {p["id"]: p for p in tpl_cfg.get("report_profiles", [])}
    prof = profiles.get(report.report_type, {})
    is_group = len(report.students or []) > 1
    fmt_vars = {
        "title": report.title,
        "title_upper": report.title.upper(),
        "student_phrase": _format_student_phrase(report.students),
        "college_short_name": fac.get("college_short_name") or inst.get("college_short_name", "CSMSS's Chh. Shahu College of Engineering, Chhatrapati Sambhajinagar"),
        "degree_name": prof.get("degree_name") or inst.get("degree_name", "Bachelor of Technology in Artificial Intelligence and Data Science"),
        "degree_short": prof.get("degree_short") or "Bachelor of Technology",
        "department_name": fac.get("department_name") or inst.get("department_name", "Department of Artificial Intelligence and Data Science"),
        "university_name": fac.get("university_name") or inst.get("university_name", "Dr. Babasaheb Ambedkar Technological University, Lonere"),
    }
    place = fac.get("place") or inst.get("default_place", "Chhatrapati Sambhajinagar")

    # 1. THESIS APPROVAL CERTIFICATE
    doc.add_page_break()
    _add_styled_paragraph(doc, "THESIS APPROVAL CERTIFICATE", font, 16, bold=True, align="center", line_spacing=1.3, space_after_pt=20)
    appr_key = "thesis_approval_plural" if is_group else "thesis_approval_singular"
    appr_txt = tpl_fm.get(appr_key, "").format(**fmt_vars)
    _add_styled_paragraph(doc, appr_txt, font, 13.5, align="justify", line_spacing=1.5, first_indent_cm=1.0, space_after_pt=18)
    _add_styled_paragraph(doc, "Date:", font, 13, bold=True, align="left", line_spacing=1.3, space_after_pt=4)
    _add_styled_paragraph(doc, f"Place: {place}", font, 13, bold=True, align="left", line_spacing=1.3, space_after_pt=10)
    _add_signature_block(doc, fac, inst, font, include_examiner=True)

    # 2. CERTIFICATE
    doc.add_page_break()
    cert_logo = _resolve_logo_path(inst.get("logos", {}).get("university_certificate", "dbatu_logo_certificate.png"))
    if cert_logo:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(8)
        p.add_run().add_picture(str(cert_logo), width=Inches(1.55))

    _add_styled_paragraph(doc, "CERTIFICATE", font, 16, bold=True, align="center", line_spacing=1.3, space_after_pt=16)
    c1_key = "certificate_para1_plural" if is_group else "certificate_para1_singular"
    _add_styled_paragraph(doc, tpl_fm.get(c1_key, "").format(**fmt_vars), font, 13.5, align="justify", line_spacing=1.4, first_indent_cm=1.0, space_after_pt=12)
    _add_styled_paragraph(doc, tpl_fm.get("certificate_para2", "").format(**fmt_vars), font, 13.5, align="justify", line_spacing=1.4, first_indent_cm=1.0, space_after_pt=18)
    _add_styled_paragraph(doc, "Date:", font, 12, bold=True, align="left", line_spacing=1.25, space_after_pt=4)
    _add_styled_paragraph(doc, f"Place: {place}", font, 12, bold=True, align="left", line_spacing=1.25, space_after_pt=10)
    _add_signature_block(doc, fac, inst, font, include_examiner=False)


def _add_code_block_docx(doc: Document, code_text: str):
    """Render a crisp, shaded, wrapped monospace code listing box that fits cleanly within A4 margins."""
    import textwrap
    wrapped_lines: list[str] = []
    for raw_ln in (code_text or "").splitlines():
        if len(raw_ln) <= 84:
            wrapped_lines.append(raw_ln)
        else:
            indent = len(raw_ln) - len(raw_ln.lstrip(" "))
            sub_lines = textwrap.wrap(
                raw_ln,
                width=84,
                subsequent_indent=" " * min(indent + 4, 16),
                replace_whitespace=False,
                drop_whitespace=False,
            )
            wrapped_lines.extend(sub_lines or [raw_ln[:84]])

    # Split very long code blocks into ~42-line chunks so Word paginates cleanly without giant unbreakable cells
    chunk_size = 42
    for start in range(0, max(1, len(wrapped_lines)), chunk_size):
        chunk = "\n".join(wrapped_lines[start:start + chunk_size])
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = tbl._tbl.tblPr
        for old in tblPr.findall(qn("w:tblBorders")):
            tblPr.remove(old)
        tblPr.append(parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:left w:val="single" w:sz="12" w:space="0" w:color="1E3A8A"/>'
            '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            "</w:tblBorders>"
        ))
        cell = tbl.rows[0].cells[0]
        cell.width = Inches(5.75)
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>'))
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.08
        run = p.add_run(chunk)
        _set_run_font(run, "Courier New", 8.2, bold=False, italic=False)
    _add_styled_paragraph(doc, "", "Times New Roman", 6, space_after_pt=4)


def _render_markdown_block(
    doc: Document,
    md_text: str,
    font: str,
    body_size: float,
    line_spacing: float,
    first_indent_cm: float,
    space_after_pt: float,
):
    text = md_text or ""
    # Split fenced code blocks first so internal blank lines stay inside the code listing
    segments = re.split(r"(```[^\n]*\n[\s\S]*?```)", text)
    for seg in segments:
        if not seg.strip():
            continue
        m_code = re.match(r"^```[^\n]*\n([\s\S]*?)```$", seg.strip())
        if m_code:
            _add_code_block_docx(doc, m_code.group(1).rstrip("\n"))
            continue
        blocks = [b.strip() for b in re.split(r"\n\s*\n", seg) if b.strip()]
        for blk in blocks:
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            if len(lines) == 1 and lines[0].startswith("### "):
                _add_styled_paragraph(doc, lines[0][4:].replace("`", "").strip(), font, body_size, bold=True, align="left", line_spacing=1.25, space_before_pt=10, space_after_pt=4, keep_with_next=True)
                continue
            if len(lines) == 1 and lines[0].startswith("#### "):
                _add_styled_paragraph(doc, lines[0][5:].replace("`", "").strip(), font, body_size - 0.5, bold=True, italic=True, align="left", line_spacing=1.25, space_before_pt=7, space_after_pt=3, keep_with_next=True)
                continue
            if all(re.match(r"^(?:[-*•]|\d+\.)\s+", ln) for ln in lines):
                for ln in lines:
                    clean_ln = re.sub(r"^[-*•]\s+", "• ", ln)
                    p = doc.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                    pf = p.paragraph_format
                    pf.line_spacing = line_spacing
                    pf.left_indent = Cm(0.75)
                    pf.first_line_indent = Cm(-0.35)
                    pf.space_before = Pt(0)
                    pf.space_after = Pt(3)
                    _append_inline_runs(p, clean_ln, font, body_size)
            else:
                joined = " ".join(lines)
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                pf = p.paragraph_format
                pf.line_spacing = line_spacing
                pf.first_line_indent = Cm(first_indent_cm)
                pf.space_before = Pt(0)
                pf.space_after = Pt(space_after_pt)
                _append_inline_runs(p, joined, font, body_size)


def _append_inline_runs(p, text: str, font: str, size_pt: float):
    """Support **bold**, *italic*, and `inline code` cleanly without leaving literal backticks."""
    parts = re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = p.add_run(part[2:-2].replace("`", ""))
            _set_run_font(r, font, size_pt, bold=True)
        elif part.startswith("*") and part.endswith("*"):
            r = p.add_run(part[1:-1].replace("`", ""))
            _set_run_font(r, font, size_pt, italic=True)
        elif part.startswith("`") and part.endswith("`"):
            r = p.add_run(part[1:-1])
            _set_run_font(r, "Courier New", max(9.5, size_pt - 1.5))
        else:
            r = p.add_run(part)
            _set_run_font(r, font, size_pt)


def _add_data_table(doc: Document, tbl_spec: dict[str, Any], font: str, tpl_cfg: dict[str, Any]):
    typo = tpl_cfg.get("typography", {})
    tcap = typo.get("table_caption", {})
    tcell = typo.get("table_cell", {})

    # Mandatory college rule: Table caption ABOVE the table, 12 pt Bold, keep_with_next
    caption = tbl_spec.get("caption") or f"Table {tbl_spec.get('number', '')}"
    _add_styled_paragraph(
        doc,
        caption,
        font,
        float(tcap.get("size_pt", 12.0)),
        bold=bool(tcap.get("bold", True)),
        align=tcap.get("align", "center"),
        line_spacing=1.25,
        space_before_pt=float(tcap.get("space_before_pt", 8.0)),
        space_after_pt=float(tcap.get("space_after_pt", 4.0)),
        keep_with_next=True,
    )

    headers = tbl_spec.get("headers") or []
    rows = tbl_spec.get("rows") or []
    col_count = max(len(headers), max((len(r) for r in rows), default=1))
    if col_count == 0:
        return

    all_rows = ([headers] if headers else []) + rows
    table = doc.add_table(rows=len(all_rows), cols=col_count)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_borders(table, bordered=True)

    # Smart proportional widths across 5.75 in usable A4 content width
    usable_in = 5.75
    explicit_w = tbl_spec.get("col_widths")
    if explicit_w and len(explicit_w) == col_count and sum(explicit_w) > 0:
        tot_w = float(sum(explicit_w))
        col_in = [usable_in * (float(w) / tot_w) for w in explicit_w]
    else:
        scores = []
        for ci in range(col_count):
            hl = len(str(headers[ci])) if ci < len(headers) else 4
            sl = [len(str(r[ci])) for r in rows[:25] if ci < len(r)]
            av = (sum(sl) / len(sl)) if sl else hl
            mx = max(sl, default=hl)
            scores.append(max(6.0, min(68.0, 0.35 * hl + 0.45 * av + 0.20 * min(mx, 80))))
        tot_s = sum(scores) or 1.0
        raw_in = [max(0.45, usable_in * (s / tot_s)) for s in scores]
        scale = usable_in / sum(raw_in)
        col_in = [w * scale for w in raw_in]

    cell_size = float(tcell.get("size_pt", 9.8))
    cell_ls = float(tcell.get("line_spacing", 1.15))

    for ri, row_vals in enumerate(all_rows):
        row = table.rows[ri]
        if ri == 0 and headers:
            _mark_header_row(row)
        else:
            _prevent_row_split(row)
        for ci in range(col_count):
            val = str(row_vals[ci]) if ci < len(row_vals) else ""
            cell = row.cells[ci]
            cell.width = Inches(col_in[ci])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if ri == 0 and headers:
                shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="EFEFEF"/>')
                cell._tc.get_or_add_tcPr().append(shading)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = cell_ls
            run = p.add_run(val)
            _set_run_font(run, font, cell_size, bold=(ri == 0 and bool(headers)))

    _add_styled_paragraph(doc, "", font, 6, space_after_pt=4)


def _add_equation_block(doc: Document, eq: dict[str, Any], font: str):
    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, bordered=False)
    row = tbl.rows[0]
    _prevent_row_split(row)
    c0, c1 = row.cells[0], row.cells[1]
    c0.width = Inches(4.9)
    c1.width = Inches(0.85)

    p0 = c0.paragraphs[0]
    p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p0.paragraph_format.space_before = Pt(4)
    p0.paragraph_format.space_after = Pt(4)
    r0 = p0.add_run(str(eq.get("expression", "")))
    _set_run_font(r0, font, 12.0, italic=True)

    p1 = c1.paragraphs[0]
    p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p1.paragraph_format.space_before = Pt(4)
    p1.paragraph_format.space_after = Pt(4)
    r1 = p1.add_run(str(eq.get("number", "")))
    _set_run_font(r1, font, 12.0)

    if eq.get("explanation"):
        _add_styled_paragraph(doc, str(eq["explanation"]), font, 11.5, align="justify", line_spacing=1.35, first_indent_cm=0.0, space_after_pt=6)


def _add_figure_block(doc: Document, diag: ReportDiagram, font: str, tpl_cfg: dict[str, Any]):
    max_w = float(tpl_cfg.get("validation_rules", {}).get("max_image_width_in", 5.5))
    fcap = tpl_cfg.get("typography", {}).get("figure_caption", {})
    if diag.image_storage_path:
        try:
            abs_img = resolve_storage_path(diag.image_storage_path)
            if abs_img.exists():
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(8)
                p.paragraph_format.space_after = Pt(3)
                p.paragraph_format.keep_with_next = True
                w_in = min(max_w, max(2.0, float(diag.width_in or 5.0)))
                p.add_run().add_picture(str(abs_img), width=Inches(w_in))
        except Exception:
            pass

    # Mandatory college rule: Figure caption BELOW the figure, 12 pt Normal (non-bold)
    caption_text = diag.caption or f"Figure {diag.figure_number}: {diag.title}"
    _add_styled_paragraph(
        doc,
        caption_text,
        font,
        float(fcap.get("size_pt", 12.0)),
        bold=bool(fcap.get("bold", False)),
        align=fcap.get("align", "center"),
        line_spacing=1.25,
        space_before_pt=float(fcap.get("space_before_pt", 3.0)),
        space_after_pt=float(fcap.get("space_after_pt", 10.0)),
    )


def build_report_docx_bytes(
    report: Report,
    sections: list[ReportSection],
    diagrams: list[ReportDiagram],
    references: list[ReportReference],
    index_data: Optional[dict[str, Any]] = None,
) -> bytes:
    """
    Build a complete, editable, strictly template-compliant DOCX report in memory.
    Uses verified rendered page numbers from index_data (populated by the two-pass pagination engine).
    """
    tpl_cfg = report.template_version.config_json
    typo = tpl_cfg.get("typography", {})
    font = typo.get("font_family", "Times New Roman")
    body_cfg = typo.get("body", {})
    body_size = float(body_cfg.get("size_pt", 12.0))
    body_ls = float(body_cfg.get("line_spacing", 1.5))
    body_indent = float(body_cfg.get("first_line_indent_cm", 0.5))
    body_after = float(body_cfg.get("space_after_pt", 6.0))
    ch_cfg = typo.get("chapter_title", {})
    sec_cfg = typo.get("section_heading", {})
    sub_cfg = typo.get("subsection_heading", {})
    fm_title_cfg = typo.get("front_matter_title", {})
    footer_align = tpl_cfg.get("pagination", {}).get("footer_alignment", "center")

    doc = Document()

    # Configure base styles cleanly in Times New Roman Black
    normal = doc.styles["Normal"]
    normal.font.name = font
    normal.font.size = Pt(body_size)
    normal.font.color.rgb = BLACK
    for hname, hsz, hbold, hital in [
        ("Heading 1", float(ch_cfg.get("size_pt", 14.0)), True, False),
        ("Heading 2", float(sec_cfg.get("size_pt", 12.0)), True, False),
        ("Heading 3", float(sub_cfg.get("size_pt", 12.0)), False, True),
    ]:
        if hname in doc.styles:
            hs = doc.styles[hname]
            hs.font.name = font
            hs.font.size = Pt(hsz)
            hs.font.bold = hbold
            hs.font.italic = hital
            hs.font.color.rgb = BLACK

    # =========================================================================
    # SECTION 1 (UNNUMBERED): Cover Page + Optional Title Page + Certificates
    # =========================================================================
    sec0 = doc.sections[0]
    _configure_section_page(sec0, tpl_cfg)
    _configure_footer_page_number(sec0, enabled=False, font_family=font, align=footer_align)

    _add_cover_page(doc, report, tpl_cfg, font)
    gen_opts = getattr(report, "generation_options_json", None) or {}
    if gen_opts.get("include_separate_title_page") or tpl_cfg.get("front_pages", {}).get("include_separate_title_page"):
        doc.add_page_break()
        _add_cover_page(doc, report, tpl_cfg, font)
    _add_certificates(doc, report, tpl_cfg, font)

    # =========================================================================
    # SECTION 2 (LOWERCASE ROMAN i, ii, iii...): Preliminary Front Matter
    # =========================================================================
    sec_roman = doc.add_section(WD_SECTION_START.NEW_PAGE)
    _configure_section_page(sec_roman, tpl_cfg)
    _set_section_page_number_format(sec_roman, "lowerRoman", start=1)
    _configure_footer_page_number(sec_roman, enabled=True, font_family=font, align=footer_align)

    fm = report.front_matter_json or {}
    inst = tpl_cfg.get("institution", {})

    # 2.1 ACKNOWLEDGEMENT
    _add_styled_paragraph(doc, "ACKNOWLEDGEMENT", font, float(fm_title_cfg.get("size_pt", 14.0)), bold=True, align="center", line_spacing=1.3, space_after_pt=14, keep_with_next=True)
    ack_paras = fm.get("acknowledgement_paragraphs") or []
    for ap in ack_paras:
        _add_styled_paragraph(doc, ap, font, body_size, align="justify", line_spacing=body_ls, first_indent_cm=1.0, space_after_pt=8)
    _add_styled_paragraph(doc, "", font, 12, space_after_pt=14)
    for st in (report.students or []):
        roll_part = f" (Roll No. {st.roll_number})" if st.roll_number else (f" (PRN: {st.prn_number})" if st.prn_number else "")
        _add_styled_paragraph(doc, f"{st.full_name}{roll_part}", font, 12, bold=True, align="right", line_spacing=1.2, space_after_pt=2)
    _add_styled_paragraph(doc, report.class_label or inst.get("default_class_label", ""), font, 11.5, bold=False, align="right", line_spacing=1.2, space_after_pt=0)

    # 2.2 ABSTRACT & KEYWORDS
    doc.add_page_break()
    _add_styled_paragraph(doc, "ABSTRACT", font, 14, bold=True, align="center", line_spacing=1.3, space_after_pt=14, keep_with_next=True)
    _render_markdown_block(doc, fm.get("abstract") or report.short_description or "", font, body_size, body_ls, body_indent, body_after)
    kws = fm.get("keywords") or []
    if kws:
        kw_str = ", ".join(kws) if isinstance(kws, list) else str(kws)
        p_kw = doc.add_paragraph()
        p_kw.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p_kw.paragraph_format.space_before = Pt(10)
        p_kw.paragraph_format.line_spacing = body_ls
        r1 = p_kw.add_run("KEYWORDS: ")
        _set_run_font(r1, font, body_size, bold=True)
        r2 = p_kw.add_run(kw_str)
        _set_run_font(r2, font, body_size, bold=False)

    # 2.3 TABLE OF CONTENTS (Borderless 3-column index per official template instruction!)
    doc.add_page_break()
    _add_styled_paragraph(doc, "TABLE OF CONTENTS", font, 14, bold=True, align="center", line_spacing=1.3, space_after_pt=12, keep_with_next=True)
    toc_rows = (index_data or {}).get("toc") or []
    toc_tbl = doc.add_table(rows=len(toc_rows) + 1, cols=3)
    toc_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    toc_bordered = not bool(tpl_cfg.get("validation_rules", {}).get("toc_borderless", True))
    _set_table_borders(toc_tbl, bordered=toc_bordered)
    toc_widths = [Inches(0.85), Inches(4.15), Inches(0.75)]
    for ci, hdr in enumerate(("Sr. No.", "Title of Chapter / Section", "Page No.")):
        cell = toc_tbl.rows[0].cells[ci]
        cell.width = toc_widths[ci]
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if ci == 2 else (WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(hdr)
        _set_run_font(r, font, 12, bold=True)
    _mark_header_row(toc_tbl.rows[0])

    for ri, item in enumerate(toc_rows, 1):
        row = toc_tbl.rows[ri]
        _prevent_row_split(row)
        lvl = int(item.get("level", 1))
        is_major = lvl <= 1
        vals = [str(item.get("sr_no", "")), str(item.get("title", "")), str(item.get("page_label", ""))]
        for ci, v in enumerate(vals):
            cell = row.cells[ci]
            cell.width = toc_widths[ci]
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if ci == 2 else (WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT)
            if ci == 1 and lvl == 2:
                p.paragraph_format.left_indent = Cm(0.45)
            elif ci == 1 and lvl >= 3:
                p.paragraph_format.left_indent = Cm(0.9)
            p.paragraph_format.space_before = Pt(2 if is_major else 1)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.2
            r = p.add_run(v)
            _set_run_font(r, font, 11.5 if lvl >= 2 else 12.0, bold=is_major, italic=(lvl >= 3))

    # 2.4 LIST OF ABBREVIATIONS
    doc.add_page_break()
    _add_styled_paragraph(doc, "LIST OF ABBREVIATIONS", font, 14, bold=True, align="center", line_spacing=1.3, space_after_pt=12, keep_with_next=True)
    abbrs = fm.get("abbreviations") or []
    loa_tbl = doc.add_table(rows=max(1, len(abbrs)) + 1, cols=3)
    loa_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(loa_tbl, bordered=True)
    for ci, hdr in enumerate(("Sr. No.", "Abbreviation", "Full Form")):
        p = loa_tbl.rows[0].cells[ci].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT
        _set_run_font(p.add_run(hdr), font, 11.5, bold=True)
    _mark_header_row(loa_tbl.rows[0])
    if abbrs:
        for ri, ab in enumerate(abbrs, 1):
            row = loa_tbl.rows[ri]
            _prevent_row_split(row)
            for ci, v in enumerate((str(ri), str(ab.get("symbol", "")), str(ab.get("illustration", "")))):
                p = row.cells[ci].paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT
                _set_run_font(p.add_run(v), font, 11.0, bold=(ci == 1))
    else:
        _set_run_font(loa_tbl.rows[1].cells[1].paragraphs[0].add_run("—"), font, 11.0)

    # 2.5 LIST OF FIGURES
    doc.add_page_break()
    _add_styled_paragraph(doc, "LIST OF FIGURES", font, 14, bold=True, align="center", line_spacing=1.3, space_after_pt=12, keep_with_next=True)
    lof_rows = (index_data or {}).get("lof") or [
        {"number": f"Figure {d.figure_number}", "title": d.title, "page_label": str(d.rendered_page or "")}
        for d in diagrams
    ]
    lof_tbl = doc.add_table(rows=max(1, len(lof_rows)) + 1, cols=3)
    lof_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(lof_tbl, bordered=True)
    for ci, hdr in enumerate(("Figure No.", "Title", "Page No.")):
        p = lof_tbl.rows[0].cells[ci].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if ci == 2 else (WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT)
        _set_run_font(p.add_run(hdr), font, 11.5, bold=True)
    _mark_header_row(lof_tbl.rows[0])
    if lof_rows:
        for ri, it in enumerate(lof_rows, 1):
            row = lof_tbl.rows[ri]
            _prevent_row_split(row)
            for ci, v in enumerate((str(it.get("number", "")), str(it.get("title", "")), str(it.get("page_label", "")))):
                p = row.cells[ci].paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if ci == 2 else (WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT)
                _set_run_font(p.add_run(v), font, 11.0)
    else:
        _set_run_font(lof_tbl.rows[1].cells[1].paragraphs[0].add_run("No figures included in report."), font, 11.0, italic=True)

    # 2.6 LIST OF TABLES
    doc.add_page_break()
    _add_styled_paragraph(doc, "LIST OF TABLES", font, 14, bold=True, align="center", line_spacing=1.3, space_after_pt=12, keep_with_next=True)
    lot_rows = (index_data or {}).get("lot") or []
    lot_tbl = doc.add_table(rows=max(1, len(lot_rows)) + 1, cols=3)
    lot_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(lot_tbl, bordered=True)
    for ci, hdr in enumerate(("Table No.", "Title", "Page No.")):
        p = lot_tbl.rows[0].cells[ci].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if ci == 2 else (WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT)
        _set_run_font(p.add_run(hdr), font, 11.5, bold=True)
    _mark_header_row(lot_tbl.rows[0])
    if lot_rows:
        for ri, it in enumerate(lot_rows, 1):
            row = lot_tbl.rows[ri]
            _prevent_row_split(row)
            for ci, v in enumerate((str(it.get("number", "")), str(it.get("title", "")), str(it.get("page_label", "")))):
                p = row.cells[ci].paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if ci == 2 else (WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT)
                _set_run_font(p.add_run(v), font, 11.0)
    else:
        _set_run_font(lot_tbl.rows[1].cells[1].paragraphs[0].add_run("No tables included in report."), font, 11.0, italic=True)

    # 2.7 LIST OF SYMBOLS (Conditional — auto-included when symbols present)
    symbols = fm.get("symbols") or []
    if symbols:
        doc.add_page_break()
        _add_styled_paragraph(doc, "LIST OF SYMBOLS", font, 14, bold=True, align="center", line_spacing=1.3, space_after_pt=12, keep_with_next=True)
        sym_tbl = doc.add_table(rows=len(symbols) + 1, cols=3)
        sym_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(sym_tbl, bordered=True)
        for ci, hdr in enumerate(("Sr. No.", "Symbol", "Definition / Meaning")):
            p = sym_tbl.rows[0].cells[ci].paragraphs[0]
            _set_run_font(p.add_run(hdr), font, 11.5, bold=True)
        _mark_header_row(sym_tbl.rows[0])
        for ri, sy in enumerate(symbols, 1):
            row = sym_tbl.rows[ri]
            _prevent_row_split(row)
            for ci, v in enumerate((str(ri), str(sy.get("symbol", "")), str(sy.get("meaning", "")))):
                p = row.cells[ci].paragraphs[0]
                _set_run_font(p.add_run(v), font, 11.0, bold=(ci == 1))

    # =========================================================================
    # SECTION 3 (ARABIC 1, 2, 3...): Main Chapters, References & Appendices
    # =========================================================================
    sec_arabic = doc.add_section(WD_SECTION_START.NEW_PAGE)
    _configure_section_page(sec_arabic, tpl_cfg)
    _set_section_page_number_format(sec_arabic, "decimal", start=1)
    _configure_footer_page_number(sec_arabic, enabled=True, font_family=font, align=footer_align)

    # Group diagrams by section_number for exact inline placement
    diags_by_sec: dict[str, list[ReportDiagram]] = {}
    diags_unplaced: list[ReportDiagram] = []
    sec_numbers = {s.section_number for s in sections}
    for d in diagrams:
        if d.section_number in sec_numbers:
            diags_by_sec.setdefault(d.section_number, []).append(d)
        else:
            diags_unplaced.append(d)

    current_ch: Optional[int] = None
    ch_fmt = ch_cfg.get("format", "CHAPTER {roman} – {title}")

    for s in sections:
        if s.chapter_number != current_ch:
            if current_ch is not None:
                doc.add_page_break()
            current_ch = s.chapter_number
            ch_heading_text = ch_fmt.format(roman=s.chapter_roman, title=s.chapter_title.upper())
            _add_styled_paragraph(
                doc,
                ch_heading_text,
                font,
                float(ch_cfg.get("size_pt", 14.0)),
                bold=True,
                align="center",
                line_spacing=1.3,
                space_before_pt=0,
                space_after_pt=float(ch_cfg.get("space_after_pt", 14.0)),
                keep_with_next=True,
                style_name="Heading 1",
            )
        elif s.page_break_before:
            doc.add_page_break()

        is_sub = int(s.level) >= 3
        h_cfg = sub_cfg if is_sub else sec_cfg
        _add_styled_paragraph(
            doc,
            f"{s.section_number} {s.section_title}",
            font,
            float(h_cfg.get("size_pt", 12.0)),
            bold=bool(h_cfg.get("bold", not is_sub)),
            italic=bool(h_cfg.get("italic", is_sub)),
            align="left",
            line_spacing=1.3,
            space_before_pt=float(h_cfg.get("space_before_pt", 8.0 if is_sub else 12.0)),
            space_after_pt=float(h_cfg.get("space_after_pt", 4.0 if is_sub else 6.0)),
            keep_with_next=True,
            style_name="Heading 3" if is_sub else "Heading 2",
        )

        _render_markdown_block(doc, s.content_markdown, font, body_size, body_ls, body_indent, body_after)

        for eq in (s.equations_json or []):
            _add_equation_block(doc, eq, font)

        for tbl_spec in (s.tables_json or []):
            _add_data_table(doc, tbl_spec, font, tpl_cfg)

        for diag in diags_by_sec.get(s.section_number, []):
            _add_figure_block(doc, diag, font, tpl_cfg)

    for diag in diags_unplaced:
        _add_figure_block(doc, diag, font, tpl_cfg)

    # REFERENCES
    doc.add_page_break()
    _add_styled_paragraph(doc, "REFERENCES", font, 14, bold=True, align="center", line_spacing=1.3, space_after_pt=14, keep_with_next=True, style_name="Heading 1")
    style_choice = (report.reference_style or "IEEE").upper()
    for ref in references:
        if style_choice == "APA":
            line = ref.formatted_apa or ref.formatted_ieee
        elif style_choice == "CSMSS_CUSTOM":
            line = ref.formatted_custom or ref.formatted_ieee
        else:
            line = ref.formatted_ieee
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format
        pf.line_spacing = body_ls
        pf.left_indent = Cm(0.85)
        pf.first_line_indent = Cm(-0.85)
        pf.space_after = Pt(6)
        _set_run_font(p.add_run(line), font, body_size)

    # OPTIONAL APPENDICES
    for app in (report.appendices_json or []):
        if not app.get("enabled", True):
            continue
        doc.add_page_break()
        app_title = f"APPENDIX {app.get('code', 'I')} – {str(app.get('title', 'SUPPLEMENTARY MATERIAL')).upper()}"
        _add_styled_paragraph(doc, app_title, font, 14, bold=True, align="center", line_spacing=1.3, space_after_pt=12, keep_with_next=True, style_name="Heading 1")
        _render_markdown_block(doc, app.get("content") or "", font, body_size, body_ls, 0.0, 6.0)

    out_buf = io.BytesIO()
    doc.save(out_buf)
    return out_buf.getvalue()
