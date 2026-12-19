import io
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm, inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image as RLImage,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)
from PIL import Image as PILImage

from app.core.config import get_settings
from app.core.storage import resolve_storage_path
from app.models.models import Report, ReportAnalysis, ReportDiagram, ReportReference, ReportSection
from app.services.docx_builder import _format_student_phrase, _resolve_logo_path, _to_roman

settings = get_settings()

# Register genuine TrueType Times New Roman & Courier New when available so ₹, Σ, ×, →, ≤, ≥ render natively!
_UNICODE_FONTS_READY = False
FONT_REG = "Times-Roman"
FONT_BOLD = "Times-Bold"
FONT_ITAL = "Times-Italic"
FONT_BI = "Times-BoldItalic"
FONT_MONO = "Courier"


def _init_pdf_fonts() -> None:
    global _UNICODE_FONTS_READY, FONT_REG, FONT_BOLD, FONT_ITAL, FONT_BI, FONT_MONO
    if _UNICODE_FONTS_READY:
        return
    win_fonts = Path(r"C:\Windows\Fonts")
    t_reg = win_fonts / "times.ttf"
    t_bd = win_fonts / "timesbd.ttf"
    t_it = win_fonts / "timesi.ttf"
    t_bi = win_fonts / "timesbi.ttf"
    c_reg = win_fonts / "cour.ttf"
    if t_reg.exists() and t_bd.exists() and t_it.exists() and t_bi.exists():
        try:
            pdfmetrics.registerFont(TTFont("TNR", str(t_reg)))
            pdfmetrics.registerFont(TTFont("TNR-Bold", str(t_bd)))
            pdfmetrics.registerFont(TTFont("TNR-Italic", str(t_it)))
            pdfmetrics.registerFont(TTFont("TNR-BoldItalic", str(t_bi)))
            registerFontFamily("TNR", normal="TNR", bold="TNR-Bold", italic="TNR-Italic", boldItalic="TNR-BoldItalic")
            FONT_REG, FONT_BOLD, FONT_ITAL, FONT_BI = "TNR", "TNR-Bold", "TNR-Italic", "TNR-BoldItalic"
            if c_reg.exists():
                pdfmetrics.registerFont(TTFont("CourierNewTTF", str(c_reg)))
                FONT_MONO = "CourierNewTTF"
            _UNICODE_FONTS_READY = True
        except Exception:
            pass


_init_pdf_fonts()


def _safe_text(s: str) -> str:
    import html
    txt = html.unescape(str(s or ""))
    if not _UNICODE_FONTS_READY:
        txt = txt.replace("₹", "Rs. ").replace("→", "->").replace("≤", "<=").replace("≥", ">=").replace("Σ", "Sum")
    return txt


def _compute_col_widths(headers: list[Any], rows: list[list[Any]], ncols: int, usable_w: float, explicit: Optional[list[float]] = None) -> list[float]:
    if explicit and len(explicit) == ncols and sum(explicit) > 0:
        tot = float(sum(explicit))
        return [usable_w * (float(w) / tot) for w in explicit]
    if ncols <= 1:
        return [usable_w]
    scores = []
    for c in range(ncols):
        h_len = len(str(headers[c])) if c < len(headers) else 4
        sample_lens = [len(str(r[c])) for r in rows[:25] if c < len(r)]
        avg_len = (sum(sample_lens) / len(sample_lens)) if sample_lens else h_len
        max_len = max(sample_lens, default=h_len)
        # Blend header length, average length, and square-root of max length for balanced columns
        score = max(6.0, min(68.0, 0.35 * h_len + 0.45 * avg_len + 0.20 * min(max_len, 80)))
        scores.append(score)
    tot = sum(scores) or 1.0
    raw = [usable_w * (s / tot) for s in scores]
    # Clamp minimum column width to prevent single-letter vertical wrapping
    min_w = max(0.45 * inch, usable_w * 0.08)
    clamped = [max(min_w, w) for w in raw]
    scale = usable_w / sum(clamped)
    return [w * scale for w in clamped]


def find_libreoffice_binary() -> Optional[str]:
    if settings.LIBREOFFICE_PATH and Path(settings.LIBREOFFICE_PATH).exists():
        return settings.LIBREOFFICE_PATH
    for cand in ("soffice", "libreoffice"):
        found = shutil.which(cand)
        if found:
            return found
    for win_path in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ):
        if Path(win_path).exists():
            return win_path
    return None


def convert_docx_to_pdf_libreoffice(docx_bytes: bytes) -> Optional[bytes]:
    soffice = find_libreoffice_binary()
    if not soffice:
        return None
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            in_path = Path(tmpdir) / "report.docx"
            in_path.write_bytes(docx_bytes)
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", tmpdir, str(in_path)],
                check=True,
                timeout=90,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            pdf_path = Path(tmpdir) / "report.pdf"
            if pdf_path.exists():
                return pdf_path.read_bytes()
    except Exception:
        return None
    return None


class _IndexedReportDocTemplate(BaseDocTemplate):
    """
    Two-pass aware ReportLab A4 DocTemplate that tracks exact rendered Roman & Arabic
    page positions for every heading, figure, table, front-matter page, and back-matter section.
    """

    def __init__(self, buf: io.BytesIO, margins_in: dict[str, float], footer_align: str = "center"):
        self.margins_in = margins_in
        self.footer_align = footer_align
        self.phase = "unnumbered"  # unnumbered | roman | arabic
        self.roman_counter = 0
        self.arabic_counter = 0
        self.recorded_markers: dict[str, dict[str, Any]] = {}
        self.total_physical_pages = 0

        super().__init__(
            buf,
            pagesize=A4,
            leftMargin=margins_in["left"] * inch,
            rightMargin=margins_in["right"] * inch,
            topMargin=margins_in["top"] * inch,
            bottomMargin=margins_in["bottom"] * inch,
        )

        frame = Frame(
            self.leftMargin,
            self.bottomMargin,
            self.width,
            self.height,
            id="main_frame",
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
        )
        self.addPageTemplates([
            PageTemplate(id="unnumbered", frames=[frame], onPage=self._on_page_unnumbered),
            PageTemplate(id="roman", frames=[frame], onPage=self._on_page_roman),
            PageTemplate(id="arabic", frames=[frame], onPage=self._on_page_arabic),
        ])

    def _draw_footer(self, canvas, label: str):
        canvas.saveState()
        canvas.setFont(FONT_REG, 11)
        canvas.setFillColor(colors.black)
        y = 0.52 * inch
        if self.footer_align == "right":
            canvas.drawRightString(A4[0] - self.rightMargin, y, label)
        else:
            cx = self.leftMargin + self.width / 2.0
            canvas.drawCentredString(cx, y, label)
        canvas.restoreState()

    def _on_page_unnumbered(self, canvas, doc):
        self.phase = "unnumbered"
        self.total_physical_pages += 1

    def _on_page_roman(self, canvas, doc):
        self.phase = "roman"
        self.roman_counter += 1
        self.total_physical_pages += 1
        self._draw_footer(canvas, _to_roman(self.roman_counter))

    def _on_page_arabic(self, canvas, doc):
        self.phase = "arabic"
        self.arabic_counter += 1
        self.total_physical_pages += 1
        self._draw_footer(canvas, str(self.arabic_counter))

    def handle_nextPageTemplate(self, pt):
        super().handle_nextPageTemplate(pt)

    def afterFlowable(self, flowable):
        marker = getattr(flowable, "_index_marker", None)
        if not marker:
            return
        # ReportLab invokes onPage (beforeDrawPage) before flowables on the page are laid out,
        # so roman_counter / arabic_counter / total_physical_pages already reflect the exact current page.
        tpl_id = self.pageTemplate.id
        if tpl_id == "roman":
            page_num = max(1, self.roman_counter)
            page_label = _to_roman(page_num)
        elif tpl_id == "arabic":
            page_num = max(1, self.arabic_counter)
            page_label = str(page_num)
        else:
            page_num = max(1, self.total_physical_pages)
            page_label = ""
        self.recorded_markers[marker["key"]] = {
            **marker,
            "page_num": page_num,
            "page_label": page_label,
            "physical_page": max(1, self.total_physical_pages),
        }


def _safe_rl_image(path: Path, max_w_in: float, max_h_in: float = 5.4) -> Optional[RLImage]:
    try:
        with PILImage.open(path) as im:
            pw, ph = im.size
        if pw <= 0 or ph <= 0:
            return None
        aspect = ph / float(pw)
        w = max_w_in * inch
        h = w * aspect
        if h > max_h_in * inch:
            h = max_h_in * inch
            w = h / aspect
        return RLImage(str(path), width=w, height=h)
    except Exception:
        return None


def _md_to_rl_xml(text: str) -> str:
    esc = escape(_safe_text(text or ""))
    esc = re.sub(r"`([^`]+)`", rf'<font name="{FONT_MONO}" size="10.2">\1</font>', esc)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", esc)
    esc = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", esc)
    return esc


def _append_rl_markdown_with_code(
    story: list[Any],
    md_text: str,
    usable_w: float,
    st_body,
    st_body_noindent,
    st_bullet,
    st_sub3,
    st_sub4,
    st_code,
    use_indent: bool = True,
):
    import textwrap

    segments = re.split(r"(```[^\n]*\n[\s\S]*?```)", md_text or "")
    for seg in segments:
        if not seg.strip():
            continue
        m_code = re.match(r"^```[^\n]*\n([\s\S]*?)```$", seg.strip())
        if m_code:
            raw_code = _safe_text(m_code.group(1).rstrip("\n"))
            wrapped_lines: list[str] = []
            for ln in raw_code.splitlines():
                if len(ln) <= 84:
                    wrapped_lines.append(ln)
                else:
                    indent = len(ln) - len(ln.lstrip(" "))
                    parts = textwrap.wrap(
                        ln,
                        width=84,
                        subsequent_indent=" " * min(indent + 4, 16),
                        replace_whitespace=False,
                        drop_whitespace=False,
                    )
                    wrapped_lines.extend(parts or [ln[:84]])
            # Chunk into ~38-line blocks so ReportLab never raises LayoutError on oversized tables
            chunk_sz = 38
            for start in range(0, max(1, len(wrapped_lines)), chunk_sz):
                chunk_txt = "\n".join(wrapped_lines[start:start + chunk_sz])
                ctbl = Table([[Preformatted(chunk_txt, st_code)]], colWidths=[usable_w])
                ctbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("LINEBEFORE", (0, 0), (0, -1), 2.2, colors.HexColor("#1E3A8A")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]))
                story.append(ctbl)
                story.append(Spacer(1, 5))
            continue

        for blk in [b.strip() for b in re.split(r"\n\s*\n", seg) if b.strip()]:
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            if len(lines) == 1 and lines[0].startswith("### "):
                story.append(Paragraph(_md_to_rl_xml(lines[0][4:].strip()), st_sub3))
                continue
            if len(lines) == 1 and lines[0].startswith("#### "):
                story.append(Paragraph(_md_to_rl_xml(lines[0][5:].strip()), st_sub4))
                continue
            if all(re.match(r"^(?:[-*•]|\d+\.)\s+", ln) for ln in lines):
                for ln in lines:
                    story.append(Paragraph(_md_to_rl_xml(re.sub(r"^[-*•]\s+", "• ", ln)), st_bullet))
            else:
                story.append(Paragraph(_md_to_rl_xml(" ".join(lines)), st_body if use_indent else st_body_noindent))


def _build_pdf_pass(
    report: Report,
    sections: list[ReportSection],
    diagrams: list[ReportDiagram],
    references: list[ReportReference],
    index_data: dict[str, Any],
) -> tuple[bytes, dict[str, dict[str, Any]], int]:
    tpl_cfg = report.template_version.config_json
    ps = tpl_cfg.get("page_setup", {})
    margins_in = ps.get("margins_in", {"left": 1.5, "right": 1.0, "top": 1.0, "bottom": 1.0})
    footer_align = tpl_cfg.get("pagination", {}).get("footer_alignment", "center")
    typo = tpl_cfg.get("typography", {})
    body_cfg = typo.get("body", {})
    body_size = float(body_cfg.get("size_pt", 12.0))
    body_leading = body_size * float(body_cfg.get("line_spacing", 1.5))
    body_indent = float(body_cfg.get("first_line_indent_cm", 0.5)) * cm
    body_after = float(body_cfg.get("space_after_pt", 6.0))
    max_img_w = float(tpl_cfg.get("validation_rules", {}).get("max_image_width_in", 5.5))

    st_cover_b = ParagraphStyle("CoverB", fontName=FONT_BOLD, fontSize=15.5, leading=20, alignment=TA_CENTER, spaceAfter=6)
    st_cover_r = ParagraphStyle("CoverR", fontName=FONT_REG, fontSize=14, leading=19, alignment=TA_CENTER, spaceAfter=6)
    st_cert_t = ParagraphStyle("CertT", fontName=FONT_BOLD, fontSize=16, leading=21, alignment=TA_CENTER, spaceAfter=18)
    st_cert_b = ParagraphStyle("CertB", fontName=FONT_REG, fontSize=13, leading=19.5, alignment=TA_JUSTIFY, firstLineIndent=1.0 * cm, spaceAfter=12)
    st_ch = ParagraphStyle("Chapter", fontName=FONT_BOLD, fontSize=14, leading=18, alignment=TA_CENTER, spaceAfter=14, keepWithNext=True)
    st_h2 = ParagraphStyle("H2", fontName=FONT_BOLD, fontSize=12, leading=16, alignment=TA_LEFT, spaceBefore=12, spaceAfter=6, keepWithNext=True)
    st_h3 = ParagraphStyle("H3", fontName=FONT_ITAL, fontSize=12, leading=16, alignment=TA_LEFT, spaceBefore=8, spaceAfter=4, keepWithNext=True)
    st_sub3 = ParagraphStyle("Sub3", fontName=FONT_BOLD, fontSize=11.5, leading=15, alignment=TA_LEFT, spaceBefore=10, spaceAfter=4, keepWithNext=True)
    st_sub4 = ParagraphStyle("Sub4", fontName=FONT_BI, fontSize=11, leading=14.5, alignment=TA_LEFT, spaceBefore=7, spaceAfter=3, keepWithNext=True)
    st_code = ParagraphStyle("Code", fontName=FONT_MONO, fontSize=7.8, leading=9.8, alignment=TA_LEFT)
    st_body = ParagraphStyle("Body", fontName=FONT_REG, fontSize=body_size, leading=body_leading, alignment=TA_JUSTIFY, firstLineIndent=body_indent, spaceAfter=body_after)
    st_body_noindent = ParagraphStyle("BodyNoInd", fontName=FONT_REG, fontSize=body_size, leading=body_leading, alignment=TA_JUSTIFY, spaceAfter=body_after)
    st_bullet = ParagraphStyle("Bullet", fontName=FONT_REG, fontSize=body_size, leading=body_leading, alignment=TA_JUSTIFY, leftIndent=0.75 * cm, firstLineIndent=-0.35 * cm, spaceAfter=3)
    st_tcap = ParagraphStyle("TCap", fontName=FONT_BOLD, fontSize=11.5, leading=15, alignment=TA_CENTER, spaceBefore=8, spaceAfter=4, keepWithNext=True)
    st_fcap = ParagraphStyle("FCap", fontName=FONT_REG, fontSize=11.5, leading=15, alignment=TA_CENTER, spaceBefore=3, spaceAfter=10)
    st_cell = ParagraphStyle("Cell", fontName=FONT_REG, fontSize=9.3, leading=11.8, alignment=TA_LEFT)
    st_cell_b = ParagraphStyle("CellB", fontName=FONT_BOLD, fontSize=9.3, leading=11.8, alignment=TA_LEFT)
    st_cell_c = ParagraphStyle("CellC", fontName=FONT_REG, fontSize=9.8, leading=12.5, alignment=TA_CENTER)
    st_cell_r = ParagraphStyle("CellR", fontName=FONT_REG, fontSize=9.8, leading=12.5, alignment=TA_RIGHT)
    st_ref = ParagraphStyle("Ref", fontName=FONT_REG, fontSize=11.5, leading=17, alignment=TA_JUSTIFY, leftIndent=0.85 * cm, firstLineIndent=-0.85 * cm, spaceAfter=6)
    st_right = ParagraphStyle("Right", fontName=FONT_BOLD, fontSize=12, leading=16, alignment=TA_RIGHT, spaceAfter=2)
    st_left_b = ParagraphStyle("LeftB", fontName=FONT_BOLD, fontSize=12.5, leading=16, alignment=TA_LEFT, spaceAfter=4)

    buf = io.BytesIO()
    doc = _IndexedReportDocTemplate(buf, margins_in=margins_in, footer_align=footer_align)
    story: list[Any] = []
    usable_w = doc.width

    inst = tpl_cfg.get("institution", {})
    fac = report.faculty_info_json or {}
    profiles = {p["id"]: p for p in tpl_cfg.get("report_profiles", [])}
    prof = profiles.get(report.report_type, {})
    report_label = prof.get("label") or inst.get("default_report_type", "Seminar & Mini-Project Report")
    degree_name = prof.get("degree_name") or inst.get("degree_name", "Bachelor of Technology in Artificial Intelligence and Data Science")
    degree_short = prof.get("degree_short") or "Bachelor of Technology"
    university = fac.get("university_name") or inst.get("university_name", "Dr. Babasaheb Ambedkar Technological University, Lonere")
    dept = fac.get("department_name") or inst.get("department_name", "Department of Artificial Intelligence and Data Science")
    college = fac.get("college_name") or inst.get("college_name", "CSMSS Chh. Shahu College of Engineering, Kanchanwadi, Chhatrapati Sambhajinagar")
    college_short = fac.get("college_short_name") or inst.get("college_short_name", "CSMSS's Chh. Shahu College of Engineering, Chhatrapati Sambhajinagar")
    guide = fac.get("guide_name") or "Project Guide"
    hod = fac.get("hod_name") or inst.get("default_hod_name", "Dr. S. R. Zanwar")
    principal = fac.get("principal_name") or inst.get("default_principal_name", "Dr. G. B. Dongre")
    place = fac.get("place") or inst.get("default_place", "Chhatrapati Sambhajinagar")

    def mark(flowable, key: str, **meta):
        flowable._index_marker = {"key": key, **meta}
        return flowable

    def add_cover():
        story.append(Paragraph(escape(university), st_cover_b))
        uni_logo = _resolve_logo_path(inst.get("logos", {}).get("university_cover", "dbatu_logo_cover.jpg"))
        if uni_logo:
            img = _safe_rl_image(uni_logo, 0.85, 1.1)
            if img:
                img.hAlign = "CENTER"
                story.append(Spacer(1, 4))
                story.append(img)
                story.append(Spacer(1, 6))
        story.append(Paragraph("A", ParagraphStyle("CoverA", parent=st_cover_b, fontSize=12)))
        story.append(Paragraph(escape(report_label), st_cover_b))
        story.append(Paragraph("on", ParagraphStyle("CoverOn", parent=st_cover_b, fontSize=14)))
        story.append(Paragraph(escape(f"“{report.title}”"), st_cover_b))
        story.append(Spacer(1, 6))
        story.append(Paragraph(escape(f"Submitted in partial fulfillment of the requirements of the degree of {degree_name}"), st_cover_r))
        story.append(Paragraph("by", st_cover_r))
        for st in (report.students or []):
            sal = (st.salutation or "Mr./Ms.").strip()
            story.append(Paragraph(escape(f"{sal} {st.full_name}"), ParagraphStyle("StN", parent=st_cover_b, fontSize=13.5, spaceAfter=1)))
            if st.prn_number:
                story.append(Paragraph(escape(f"PRN No.: {st.prn_number}"), ParagraphStyle("StP", parent=st_cover_b, fontSize=12.5, spaceAfter=5)))
        story.append(Spacer(1, 6))
        story.append(Paragraph("Under the guidance of", st_cover_r))
        story.append(Paragraph(escape(guide), ParagraphStyle("Gd", parent=st_cover_b, fontSize=14.5)))
        col_logo = _resolve_logo_path(inst.get("logos", {}).get("college_cover", "csmss_coe_logo_hd.png"))
        if col_logo:
            img = _safe_rl_image(col_logo, 1.3, 1.05)
            if img:
                img.hAlign = "CENTER"
                story.append(Spacer(1, 4))
                story.append(img)
                story.append(Spacer(1, 6))
        story.append(Paragraph(escape(dept), ParagraphStyle("Dp", parent=st_cover_b, fontSize=13.5, spaceAfter=3)))
        for ln in (inst.get("college_cover_lines") or [college]):
            story.append(Paragraph(escape(ln), ParagraphStyle("Cl", parent=st_cover_b, fontSize=13.5, spaceAfter=1)))
        story.append(Spacer(1, 4))
        story.append(Paragraph(escape(f"Academic Year: {report.academic_year}"), ParagraphStyle("Ay", parent=st_cover_b, fontSize=13.5)))

    # 1. Cover (+ optional separate Title Page)
    add_cover()
    gen_opts = getattr(report, "generation_options_json", None) or {}
    if gen_opts.get("include_separate_title_page") or tpl_cfg.get("front_pages", {}).get("include_separate_title_page"):
        story.append(PageBreak())
        add_cover()

    # 2. Certificates
    tpl_fm = tpl_cfg.get("front_pages", {}).get("templates", {})
    is_group = len(report.students or []) > 1
    fmt_vars = {
        "title": report.title,
        "title_upper": report.title.upper(),
        "student_phrase": _format_student_phrase(report.students),
        "college_short_name": college_short,
        "degree_name": degree_name,
        "degree_short": degree_short,
        "department_name": dept,
        "university_name": university,
    }

    def add_sig_table(include_examiner: bool):
        story.append(Spacer(1, 24))
        sc = ParagraphStyle("SigC", fontName=FONT_REG, fontSize=11, leading=14, alignment=TA_CENTER)
        scb = ParagraphStyle("SigCB", fontName=FONT_BOLD, fontSize=11.5, leading=14, alignment=TA_CENTER)
        sig_data = [
            [Paragraph(escape(guide), scb), Paragraph(escape(hod), scb)],
            [Paragraph("Guide", scb), Paragraph("HOD", scb)],
            [Paragraph(escape(dept), sc), Paragraph(escape(dept), sc)],
            [Paragraph(escape(college), sc), Paragraph(escape(college), sc)],
        ]
        stbl = Table(sig_data, colWidths=[usable_w * 0.49, usable_w * 0.49])
        stbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        story.append(stbl)
        if include_examiner:
            story.append(Spacer(1, 22))
            story.append(Paragraph("Examiners Name & Sign", ParagraphStyle("Ex", parent=st_cover_r, fontSize=12.5, spaceAfter=20)))
            story.append(Paragraph("__________________________________", ParagraphStyle("ExL", parent=st_cover_r, fontSize=12.5, spaceAfter=20)))
        else:
            story.append(Spacer(1, 28))
        story.append(Paragraph(escape(principal), ParagraphStyle("PrN", parent=st_cover_b, fontSize=12, spaceAfter=1)))
        story.append(Paragraph("Principal", ParagraphStyle("PrR", parent=st_cover_b, fontSize=12, spaceAfter=1)))
        story.append(Paragraph(escape(college), ParagraphStyle("PrC", parent=st_cover_r, fontSize=11, spaceAfter=0)))

    story.append(PageBreak())
    story.append(Paragraph("THESIS APPROVAL CERTIFICATE", st_cert_t))
    appr_txt = tpl_fm.get("thesis_approval_plural" if is_group else "thesis_approval_singular", "").format(**fmt_vars)
    story.append(Paragraph(escape(appr_txt), st_cert_b))
    story.append(Spacer(1, 14))
    story.append(Paragraph("Date:", st_left_b))
    story.append(Paragraph(escape(f"Place: {place}"), st_left_b))
    add_sig_table(include_examiner=True)

    story.append(PageBreak())
    cert_logo = _resolve_logo_path(inst.get("logos", {}).get("university_certificate", "dbatu_logo_certificate.png"))
    if cert_logo:
        img = _safe_rl_image(cert_logo, 1.45, 1.45)
        if img:
            img.hAlign = "CENTER"
            story.append(img)
            story.append(Spacer(1, 8))
    story.append(Paragraph("CERTIFICATE", st_cert_t))
    c1_txt = tpl_fm.get("certificate_para1_plural" if is_group else "certificate_para1_singular", "").format(**fmt_vars)
    story.append(Paragraph(escape(c1_txt), st_cert_b))
    story.append(Paragraph(escape(tpl_fm.get("certificate_para2", "").format(**fmt_vars)), st_cert_b))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Date:", st_left_b))
    story.append(Paragraph(escape(f"Place: {place}"), st_left_b))
    add_sig_table(include_examiner=False)

    # 3. ROMAN FRONT MATTER
    fm = report.front_matter_json or {}
    story.append(NextPageTemplate("roman"))
    story.append(PageBreak())

    story.append(mark(Paragraph("ACKNOWLEDGEMENT", st_ch), "fm_acknowledgement", kind="toc", level=1, sr_no="", title="Acknowledgement"))
    for ap in (fm.get("acknowledgement_paragraphs") or []):
        story.append(Paragraph(escape(ap), ParagraphStyle("AckP", parent=st_body, firstLineIndent=1.0 * cm, spaceAfter=8)))
    story.append(Spacer(1, 16))
    for st in (report.students or []):
        roll_part = f" (Roll No. {st.roll_number})" if st.roll_number else (f" (PRN: {st.prn_number})" if st.prn_number else "")
        story.append(Paragraph(escape(f"{st.full_name}{roll_part}"), st_right))
    story.append(Paragraph(escape(report.class_label or inst.get("default_class_label", "")), ParagraphStyle("RightR", parent=st_right, fontName=FONT_REG, fontSize=11.5)))

    story.append(PageBreak())
    story.append(mark(Paragraph("ABSTRACT", st_ch), "fm_abstract", kind="toc", level=1, sr_no="", title="Abstract"))
    for blk in [b.strip() for b in re.split(r"\n\s*\n", fm.get("abstract") or report.short_description or "") if b.strip()]:
        story.append(Paragraph(_md_to_rl_xml(blk), st_body))
    kws = fm.get("keywords") or []
    if kws:
        kw_str = ", ".join(kws) if isinstance(kws, list) else str(kws)
        story.append(Spacer(1, 8))
        story.append(Paragraph(f"<b>KEYWORDS:</b> {escape(kw_str)}", st_body_noindent))

    # TABLE OF CONTENTS (Borderless)
    story.append(PageBreak())
    story.append(mark(Paragraph("TABLE OF CONTENTS", st_ch), "fm_toc", kind="toc", level=1, sr_no="", title="Table of Contents"))
    toc_rows = index_data.get("toc") or []
    toc_table_data = [[Paragraph("<b>Sr. No.</b>", st_cell_c), Paragraph("<b>Title of Chapter / Section</b>", st_cell_b), Paragraph("<b>Page No.</b>", ParagraphStyle("TR", parent=st_cell_r, fontName=FONT_BOLD))]]
    for item in toc_rows:
        lvl = int(item.get("level", 1))
        title_str = escape(str(item.get("title", "")))
        if lvl <= 1:
            title_p = Paragraph(f"<b>{title_str}</b>", st_cell)
        elif lvl == 2:
            title_p = Paragraph(title_str, ParagraphStyle("TL2", parent=st_cell, leftIndent=0.45 * cm))
        else:
            title_p = Paragraph(f"<i>{title_str}</i>", ParagraphStyle("TL3", parent=st_cell, leftIndent=0.9 * cm))
        toc_table_data.append([
            Paragraph(f"<b>{escape(str(item.get('sr_no', '')))}</b>" if lvl <= 1 else escape(str(item.get("sr_no", ""))), st_cell_c),
            title_p,
            Paragraph(f"<b>{escape(str(item.get('page_label', '')))}</b>" if lvl <= 1 else escape(str(item.get("page_label", ""))), st_cell_r),
        ])
    toc_tbl = Table(toc_table_data, colWidths=[0.8 * inch, usable_w - 1.55 * inch, 0.75 * inch], repeatRows=1)
    toc_style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if not tpl_cfg.get("validation_rules", {}).get("toc_borderless", True):
        toc_style.append(("GRID", (0, 0), (-1, -1), 0.5, colors.black))
    toc_tbl.setStyle(TableStyle(toc_style))
    story.append(toc_tbl)

    # LIST OF ABBREVIATIONS
    story.append(PageBreak())
    story.append(mark(Paragraph("LIST OF ABBREVIATIONS", st_ch), "fm_loa", kind="toc", level=1, sr_no="", title="List of Abbreviations"))
    abbrs = fm.get("abbreviations") or []
    loa_data = [[Paragraph("<b>Sr. No.</b>", st_cell_c), Paragraph("<b>Abbreviation</b>", st_cell_b), Paragraph("<b>Full Form</b>", st_cell_b)]]
    for idx, ab in enumerate(abbrs, 1):
        loa_data.append([Paragraph(str(idx), st_cell_c), Paragraph(f"<b>{escape(str(ab.get('symbol', '')))}</b>", st_cell), Paragraph(escape(str(ab.get("illustration", ""))), st_cell)])
    if len(loa_data) == 1:
        loa_data.append([Paragraph("—", st_cell_c), Paragraph("—", st_cell), Paragraph("No abbreviations listed", st_cell)])
    loa_tbl = Table(loa_data, colWidths=[0.7 * inch, 1.45 * inch, usable_w - 2.15 * inch], repeatRows=1)
    loa_tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("PADDING", (0, 0), (-1, -1), 5)]))
    story.append(loa_tbl)

    # LIST OF FIGURES
    story.append(PageBreak())
    story.append(mark(Paragraph("LIST OF FIGURES", st_ch), "fm_lof", kind="toc", level=1, sr_no="", title="List of Figures"))
    lof_rows = index_data.get("lof") or []
    lof_data = [[Paragraph("<b>Figure No.</b>", st_cell_c), Paragraph("<b>Title</b>", st_cell_b), Paragraph("<b>Page No.</b>", ParagraphStyle("FR", parent=st_cell_r, fontName=FONT_BOLD))]]
    for it in lof_rows:
        lof_data.append([Paragraph(escape(str(it.get("number", ""))), st_cell_c), Paragraph(escape(str(it.get("title", ""))), st_cell), Paragraph(escape(str(it.get("page_label", ""))), st_cell_r)])
    if len(lof_data) == 1:
        lof_data.append([Paragraph("—", st_cell_c), Paragraph("<i>No figures included</i>", st_cell), Paragraph("—", st_cell_r)])
    lof_tbl = Table(lof_data, colWidths=[1.15 * inch, usable_w - 1.9 * inch, 0.75 * inch], repeatRows=1)
    lof_tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("PADDING", (0, 0), (-1, -1), 5)]))
    story.append(lof_tbl)

    # LIST OF TABLES
    story.append(PageBreak())
    story.append(mark(Paragraph("LIST OF TABLES", st_ch), "fm_lot", kind="toc", level=1, sr_no="", title="List of Tables"))
    lot_rows = index_data.get("lot") or []
    lot_data = [[Paragraph("<b>Table No.</b>", st_cell_c), Paragraph("<b>Title</b>", st_cell_b), Paragraph("<b>Page No.</b>", ParagraphStyle("TbR", parent=st_cell_r, fontName=FONT_BOLD))]]
    for it in lot_rows:
        lot_data.append([Paragraph(escape(str(it.get("number", ""))), st_cell_c), Paragraph(escape(str(it.get("title", ""))), st_cell), Paragraph(escape(str(it.get("page_label", ""))), st_cell_r)])
    if len(lot_data) == 1:
        lot_data.append([Paragraph("—", st_cell_c), Paragraph("<i>No tables included</i>", st_cell), Paragraph("—", st_cell_r)])
    lot_tbl = Table(lot_data, colWidths=[1.15 * inch, usable_w - 1.9 * inch, 0.75 * inch], repeatRows=1)
    lot_tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("PADDING", (0, 0), (-1, -1), 5)]))
    story.append(lot_tbl)

    # LIST OF SYMBOLS (conditional)
    symbols = fm.get("symbols") or []
    if symbols:
        story.append(PageBreak())
        story.append(mark(Paragraph("LIST OF SYMBOLS", st_ch), "fm_los", kind="toc", level=1, sr_no="", title="List of Symbols"))
        sym_data = [[Paragraph("<b>Sr. No.</b>", st_cell_c), Paragraph("<b>Symbol</b>", st_cell_b), Paragraph("<b>Definition</b>", st_cell_b)]]
        for idx, sy in enumerate(symbols, 1):
            sym_data.append([Paragraph(str(idx), st_cell_c), Paragraph(f"<b>{escape(str(sy.get('symbol', '')))}</b>", st_cell), Paragraph(escape(str(sy.get("meaning", ""))), st_cell)])
        sym_tbl = Table(sym_data, colWidths=[0.7 * inch, 1.2 * inch, usable_w - 1.9 * inch], repeatRows=1)
        sym_tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")), ("PADDING", (0, 0), (-1, -1), 5)]))
        story.append(sym_tbl)

    # 4. ARABIC MAIN CHAPTERS
    story.append(NextPageTemplate("arabic"))
    story.append(PageBreak())

    diags_by_sec: dict[str, list[ReportDiagram]] = {}
    diags_unplaced: list[ReportDiagram] = []
    sec_nums = {s.section_number for s in sections}
    for d in diagrams:
        if d.section_number in sec_nums:
            diags_by_sec.setdefault(d.section_number, []).append(d)
        else:
            diags_unplaced.append(d)

    current_ch: Optional[int] = None
    ch_fmt = typo.get("chapter_title", {}).get("format", "CHAPTER {roman} – {title}")
    tbl_counter = 0

    for s in sections:
        if s.chapter_number != current_ch:
            if current_ch is not None:
                story.append(PageBreak())
            current_ch = s.chapter_number
            ch_txt = ch_fmt.format(roman=s.chapter_roman, title=s.chapter_title.upper())
            story.append(mark(Paragraph(escape(ch_txt), st_ch), f"ch_{s.chapter_number}", kind="toc", level=1, sr_no=f"{s.chapter_number}.", title=f"CHAPTER {s.chapter_roman} – {s.chapter_title.upper()}"))
        elif s.page_break_before:
            story.append(PageBreak())

        is_sub = int(s.level) >= 3
        story.append(mark(
            Paragraph(escape(f"{s.section_number} {s.section_title}"), st_h3 if is_sub else st_h2),
            f"sec_{s.id}",
            kind="toc",
            level=3 if is_sub else 2,
            sr_no="",
            title=f"{s.section_number} {s.section_title}",
            section_id=s.id,
        ))

        _append_rl_markdown_with_code(story, s.content_markdown or "", usable_w, st_body, st_body_noindent, st_bullet, st_sub3, st_sub4, st_code, use_indent=True)

        for eq in (s.equations_json or []):
            eq_tbl = Table(
                [[Paragraph(f"<i>{escape(_safe_text(str(eq.get('expression', ''))))}</i>", ParagraphStyle("Eq", parent=st_cell_c, fontSize=11.5)),
                  Paragraph(escape(_safe_text(str(eq.get("number", "")))), ParagraphStyle("EqN", parent=st_cell_r, fontSize=11.5))]],
                colWidths=[usable_w - 0.85 * inch, 0.85 * inch],
            )
            eq_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            story.append(eq_tbl)
            if eq.get("explanation"):
                story.append(Paragraph(escape(_safe_text(str(eq["explanation"]))), ParagraphStyle("EqE", parent=st_body_noindent, fontSize=11.2, leading=15.0)))

        for tbl_spec in (s.tables_json or []):
            tbl_counter += 1
            cap = _safe_text(tbl_spec.get("caption") or f"Table {tbl_spec.get('number', tbl_counter)}")
            t_num = f"Table {tbl_spec.get('number', tbl_counter)}"
            t_title = re.sub(r"^Table\s+[\d.]+\s*[:\-]?\s*", "", cap, flags=re.I).strip() or cap
            story.append(mark(Paragraph(escape(cap), st_tcap), f"lot_{tbl_counter}", kind="lot", number=t_num, title=t_title))
            headers = tbl_spec.get("headers") or []
            rows = tbl_spec.get("rows") or []
            ncols = max(len(headers), max((len(r) for r in rows), default=1))
            if ncols > 0:
                tdata = []
                if headers:
                    tdata.append([Paragraph(f"<b>{escape(_safe_text(str(headers[c]) if c < len(headers) else ''))}</b>", st_cell_b) for c in range(ncols)])
                for r in rows:
                    tdata.append([Paragraph(escape(_safe_text(str(r[c]) if c < len(r) else "")), st_cell) for c in range(ncols)])
                col_widths = _compute_col_widths(headers, rows, ncols, usable_w, tbl_spec.get("col_widths"))
                rtbl = Table(tdata, colWidths=col_widths, repeatRows=1 if headers else 0)
                rtbl.setStyle(TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")) if headers else ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ]))
                story.append(rtbl)
                story.append(Spacer(1, 8))

        for diag in diags_by_sec.get(s.section_number, []):
            _append_rl_figure(story, diag, max_img_w, st_fcap, mark)

    for diag in diags_unplaced:
        _append_rl_figure(story, diag, max_img_w, st_fcap, mark)

    # REFERENCES
    story.append(PageBreak())
    story.append(mark(Paragraph("REFERENCES", st_ch), "bm_references", kind="toc", level=1, sr_no="", title="REFERENCES"))
    style_choice = (report.reference_style or "IEEE").upper()
    for ref in references:
        line = ref.formatted_apa if style_choice == "APA" else (ref.formatted_custom if style_choice == "CSMSS_CUSTOM" else ref.formatted_ieee)
        story.append(Paragraph(escape(_safe_text(line or ref.title)), st_ref))

    # APPENDICES
    for idx, app in enumerate(report.appendices_json or [], 1):
        if not app.get("enabled", True):
            continue
        story.append(PageBreak())
        app_title = f"APPENDIX {app.get('code', idx)} – {str(app.get('title', 'SUPPLEMENT')).upper()}"
        story.append(mark(Paragraph(escape(_safe_text(app_title)), st_ch), f"bm_app_{idx}", kind="toc", level=1, sr_no="", title=app_title))
        _append_rl_markdown_with_code(story, app.get("content") or "", usable_w, st_body, st_body_noindent, st_bullet, st_sub3, st_sub4, st_code, use_indent=False)

    doc.build(story)
    return buf.getvalue(), doc.recorded_markers, doc.total_physical_pages


def _append_rl_figure(story, diag: ReportDiagram, max_img_w: float, st_fcap, mark):
    cap = _safe_text(diag.caption or f"Figure {diag.figure_number}: {diag.title}")
    cap_p = mark(
        Paragraph(escape(cap), st_fcap),
        f"lof_{diag.id}",
        kind="lof",
        number=f"Figure {diag.figure_number}",
        title=_safe_text(diag.title),
        diagram_id=diag.id,
    )
    img_obj = None
    if diag.image_storage_path:
        try:
            abs_p = resolve_storage_path(diag.image_storage_path)
            if abs_p.exists():
                w_in = min(max_img_w, max(2.2, float(diag.width_in or 5.0)))
                max_h = 4.6 if diag.diagram_type == "uploaded_image" else 3.55
                img_obj = _safe_rl_image(abs_p, w_in, max_h)
                if img_obj:
                    img_obj.hAlign = "CENTER"
                    img_obj.keepWithNext = True
        except Exception:
            img_obj = None
    if img_obj is not None:
        story.append(Spacer(1, 5))
        story.append(img_obj)
    story.append(cap_p)


def render_two_pass_report_pdf(
    report: Report,
    sections: list[ReportSection],
    diagrams: list[ReportDiagram],
    references: list[ReportReference],
) -> tuple[bytes, dict[str, Any], int]:
    """
    Two-pass deterministic PDF render:
      Pass 1 computes exact rendered Roman & Arabic page numbers for every TOC, LOF, and LOT entry.
      Pass 2 re-renders with finalized TOC/LOF/LOT tables and verifies convergence.
    Returns: (pdf_bytes, index_data, total_physical_pages)
    """
    # Pass 1 (with placeholder empty index)
    _, markers_p1, _ = _build_pdf_pass(report, sections, diagrams, references, index_data={"toc": [], "lof": [], "lot": []})
    index_p1 = _markers_to_index(markers_p1)

    # Pass 2 (with populated TOC/LOF/LOT so TOC length shifts are accounted for!)
    pdf_bytes, markers_p2, total_pages = _build_pdf_pass(report, sections, diagrams, references, index_data=index_p1)
    index_p2 = _markers_to_index(markers_p2)

    # Pass 3 only if TOC pagination shifted between Pass 1 and Pass 2
    if index_p2 != index_p1:
        pdf_bytes, markers_p3, total_pages = _build_pdf_pass(report, sections, diagrams, references, index_data=index_p2)
        index_p2 = _markers_to_index(markers_p3)

    return pdf_bytes, index_p2, total_pages


def _markers_to_index(markers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    toc = []
    lof = []
    lot = []
    sec_pages: dict[str, int] = {}
    diag_pages: dict[str, int] = {}

    for m in markers.values():
        kind = m.get("kind")
        if kind == "toc":
            toc.append({
                "key": m["key"],
                "level": m.get("level", 1),
                "sr_no": m.get("sr_no", ""),
                "title": m.get("title", ""),
                "page_num": m.get("page_num", 1),
                "page_label": m.get("page_label", ""),
            })
            if m.get("section_id"):
                sec_pages[m["section_id"]] = m.get("page_num", 1)
        elif kind == "lof":
            lof.append({
                "number": m.get("number", ""),
                "title": m.get("title", ""),
                "page_num": m.get("page_num", 1),
                "page_label": m.get("page_label", ""),
            })
            if m.get("diagram_id"):
                diag_pages[m["diagram_id"]] = m.get("page_num", 1)
        elif kind == "lot":
            lot.append({
                "number": m.get("number", ""),
                "title": m.get("title", ""),
                "page_num": m.get("page_num", 1),
                "page_label": m.get("page_label", ""),
            })

    return {
        "toc": toc,
        "lof": lof,
        "lot": lot,
        "section_pages": sec_pages,
        "diagram_pages": diag_pages,
    }


def render_analysis_summary_pdf(report: Report, analysis: ReportAnalysis) -> bytes:
    """Mode B Step 8: Generate a professional downloadable Analysis & Corrections Summary PDF."""
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=1.0 * inch, rightMargin=1.0 * inch, topMargin=0.9 * inch, bottomMargin=0.9 * inch)
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="main", frames=[frame])])

    st_t = ParagraphStyle("T", fontName="Times-Bold", fontSize=16, leading=20, alignment=TA_CENTER, spaceAfter=8)
    st_sub = ParagraphStyle("Sub", fontName="Times-Bold", fontSize=12.5, leading=16, spaceBefore=12, spaceAfter=6)
    st_p = ParagraphStyle("P", fontName="Times-Roman", fontSize=11, leading=15, spaceAfter=5)
    st_c = ParagraphStyle("C", fontName="Times-Roman", fontSize=9.5, leading=12.5)
    st_cb = ParagraphStyle("CB", fontName="Times-Bold", fontSize=9.5, leading=12.5)

    scores = analysis.scores_json or {}
    findings = analysis.findings_json or []
    applied = analysis.corrections_applied_json or []

    story = [
        Paragraph("DOCUMENT COMPLIANCE ANALYSIS & CORRECTION SUMMARY", st_t),
        Paragraph(escape(f"Report Title: {report.title}"), st_p),
        Paragraph(escape(f"Extraction Method: {analysis.extraction_method} | OCR Used: {'Yes' if analysis.ocr_used else 'No'} | Correction Level: {analysis.correction_level}"), st_p),
        Spacer(1, 8),
        Paragraph("1. Compliance Scores Breakdown", st_sub),
    ]

    score_rows = [[Paragraph("<b>Category</b>", st_cb), Paragraph("<b>Compliance (%)</b>", st_cb)]]
    for k, label in [
        ("structure", "Document Structure"),
        ("formatting", "Formatting Rules"),
        ("index_pagination", "Index & Pagination"),
        ("references", "References & Citations"),
        ("figures_tables", "Figures & Tables"),
        ("content", "Academic Content & Style"),
        ("overall", "Overall Compliance Score"),
    ]:
        score_rows.append([Paragraph(label, st_cb if k == "overall" else st_c), Paragraph(f"{scores.get(k, 0)}%", st_cb if k == "overall" else st_c)])
    stbl = Table(score_rows, colWidths=[doc.width * 0.7, doc.width * 0.3])
    stbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")), ("PADDING", (0, 0), (-1, -1), 5)]))
    story.append(stbl)

    story.append(Paragraph(f"2. Detailed Findings ({len(findings)} issues detected)", st_sub))
    f_rows = [[Paragraph("<b>Category</b>", st_cb), Paragraph("<b>Issue Description</b>", st_cb), Paragraph("<b>Location</b>", st_cb), Paragraph("<b>Required Correction</b>", st_cb), Paragraph("<b>Auto-Fix</b>", st_cb)]]
    for f in findings[:60]:
        f_rows.append([
            Paragraph(escape(str(f.get("category", "")).replace("_", " ").title()), st_c),
            Paragraph(escape(str(f.get("description", ""))), st_c),
            Paragraph(escape(str(f.get("location", ""))), st_c),
            Paragraph(escape(str(f.get("required_correction", ""))), st_c),
            Paragraph("Yes" if f.get("auto_fixable") else "Manual", st_c),
        ])
    ftbl = Table(f_rows, colWidths=[0.85 * inch, 2.0 * inch, 1.0 * inch, 1.85 * inch, 0.55 * inch], repeatRows=1)
    ftbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("PADDING", (0, 0), (-1, -1), 4)]))
    story.append(ftbl)

    if applied:
        story.append(Paragraph("3. Corrections Performed", st_sub))
        for item in applied:
            story.append(Paragraph(f"• {escape(str(item))}", st_p))

    doc.build(story)
    return buf.getvalue()
