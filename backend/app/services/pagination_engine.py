import re
from typing import Any

import pymupdf as fitz
from sqlalchemy.orm import Session

from app.models.models import Report, ReportDiagram, ReportReference, ReportSection
from app.services.docx_builder import build_report_docx_bytes
from app.services.pdf_renderer import (
    convert_docx_to_pdf_libreoffice,
    find_libreoffice_binary,
    render_two_pass_report_pdf,
)


def _extract_real_pages_from_libreoffice_pdf(
    pdf_bytes: bytes,
    sections: list[ReportSection],
    diagrams: list[ReportDiagram],
    fallback_index: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    """
    When LibreOffice renders the DOCX directly to PDF, inspect every rendered PDF page
    with PyMuPDF so TOC/LOF/LOT reflect exact LibreOffice-paginated page numbers!
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)
    page_texts = [doc[i].get_text("text") for i in range(total_pages)]
    doc.close()

    # Locate Chapter I start page (physical index) so we compute exact Arabic page numbers
    ch1_phys = None
    ack_phys = None
    for idx, txt in enumerate(page_texts):
        up = txt.upper()
        if ack_phys is None and "ACKNOWLEDGEMENT" in up:
            ack_phys = idx
        if ch1_phys is None and ("CHAPTER I" in up and "INTRODUCTION" in up) and "TABLE OF CONTENTS" not in up:
            ch1_phys = idx

    if ch1_phys is None:
        return fallback_index, total_pages

    from app.services.docx_builder import _to_roman

    def find_page_label(needle: str, min_phys: int = 0) -> tuple[int, str]:
        pat = re.compile(re.escape(needle), re.I)
        for i in range(min_phys, total_pages):
            if pat.search(page_texts[i]):
                if i >= ch1_phys:
                    p = (i - ch1_phys) + 1
                    return p, str(p)
                elif ack_phys is not None and i >= ack_phys:
                    p = (i - ack_phys) + 1
                    return p, _to_roman(p)
        return 1, "1"

    updated = dict(fallback_index)
    new_toc = []
    sec_pages = {}
    for item in fallback_index.get("toc", []):
        it = dict(item)
        min_p = ch1_phys if not str(it.get("key", "")).startswith("fm_") else (ack_phys or 0)
        pnum, plabel = find_page_label(it["title"], min_phys=min_p)
        it["page_num"] = pnum
        it["page_label"] = plabel
        new_toc.append(it)
    updated["toc"] = new_toc

    for s in sections:
        pnum, _ = find_page_label(f"{s.section_number} {s.section_title}", min_phys=ch1_phys)
        sec_pages[s.id] = pnum
    updated["section_pages"] = sec_pages

    new_lof = []
    diag_pages = {}
    for d in diagrams:
        pnum, plabel = find_page_label(f"Figure {d.figure_number}", min_phys=ch1_phys)
        new_lof.append({"number": f"Figure {d.figure_number}", "title": d.title, "page_num": pnum, "page_label": plabel})
        diag_pages[d.id] = pnum
    updated["lof"] = new_lof
    updated["diagram_pages"] = diag_pages

    new_lot = []
    for item in fallback_index.get("lot", []):
        it = dict(item)
        pnum, plabel = find_page_label(it["number"], min_phys=ch1_phys)
        it["page_num"] = pnum
        it["page_label"] = plabel
        new_lot.append(it)
    updated["lot"] = new_lot

    return updated, total_pages


def compile_indexed_docx_and_pdf(db: Session, report: Report) -> tuple[bytes, bytes, dict[str, Any], int]:
    """
    Master Indexing, Pagination, DOCX & PDF Compilation Pipeline:
    1. Runs two-pass pagination to compute exact rendered Roman + Arabic page positions.
    2. Builds editable DOCX with exact verified TOC / LOF / LOT page numbers.
    3. If LibreOffice is installed, renders DOCX -> PDF, re-measures exact LibreOffice pages,
       and rebuilds Pass 2 DOCX + PDF so DOCX and PDF match page-for-page.
    4. Persists verified index_data_json, rendered_page per section/diagram, and report.page_count in DB.
    """
    sections = (
        db.query(ReportSection)
        .filter(ReportSection.report_id == report.id)
        .order_by(ReportSection.order_index)
        .all()
    )
    diagrams = (
        db.query(ReportDiagram)
        .filter(ReportDiagram.report_id == report.id)
        .order_by(ReportDiagram.order_index)
        .all()
    )
    references = (
        db.query(ReportReference)
        .filter(ReportReference.report_id == report.id)
        .order_by(ReportReference.citation_key)
        .all()
    )

    # Pass 1 & 2 deterministic two-pass PDF + exact page index
    pdf_bytes, index_data, total_pages = render_two_pass_report_pdf(report, sections, diagrams, references)
    docx_bytes = build_report_docx_bytes(report, sections, diagrams, references, index_data=index_data)

    # If LibreOffice is available, sync DOCX & PDF via LibreOffice headless rendering!
    if find_libreoffice_binary():
        lo_pdf = convert_docx_to_pdf_libreoffice(docx_bytes)
        if lo_pdf:
            synced_index, lo_pages = _extract_real_pages_from_libreoffice_pdf(lo_pdf, sections, diagrams, index_data)
            docx_bytes = build_report_docx_bytes(report, sections, diagrams, references, index_data=synced_index)
            lo_pdf_final = convert_docx_to_pdf_libreoffice(docx_bytes)
            if lo_pdf_final:
                pdf_bytes = lo_pdf_final
                index_data = synced_index
                total_pages = lo_pages

    # Persist real calculated page numbers into DB
    sec_pages = index_data.get("section_pages") or {}
    for s in sections:
        if s.id in sec_pages:
            s.rendered_page = int(sec_pages[s.id])
    diag_pages = index_data.get("diagram_pages") or {}
    for d in diagrams:
        if d.id in diag_pages:
            d.rendered_page = int(diag_pages[d.id])

    report.index_data_json = index_data
    report.page_count = int(total_pages)
    db.commit()

    return docx_bytes, pdf_bytes, index_data, total_pages
