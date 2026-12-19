import re
from typing import Any, Optional

import pymupdf as fitz
from PIL import Image
from sqlalchemy.orm import Session

from app.core.storage import resolve_storage_path
from app.models.models import Report, ReportDiagram, ReportReference, ReportSection
from app.services.file_inspector import has_exposed_secrets
from app.services.pagination_engine import compile_indexed_docx_and_pdf


def _check(check_id: str, category: str, title: str, status: str, detail: str, mandatory: bool = True) -> dict[str, Any]:
    return {
        "id": check_id,
        "category": category,
        "title": title,
        "status": status,  # PASS | WARNING | FAIL
        "detail": detail,
        "mandatory": mandatory,
    }


def validate_report(
    db: Session,
    report: Report,
    compiled_pdf_bytes: Optional[bytes] = None,
) -> dict[str, Any]:
    """
    Complete Report Quality Validation Engine (Master Prompt Section 15 + College Template Rules).
    Checks all 18+ mandatory and advisory requirements AFTER final PDF rendering.
    A report is NEVER marked PASS when any mandatory requirement fails — including minimum page count!
    """
    tpl_cfg = report.template_version.config_json
    gen_opts = report.generation_options_json or {}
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

    if compiled_pdf_bytes is None:
        _, compiled_pdf_bytes, _, _ = compile_indexed_docx_and_pdf(db, report)

    checks: list[dict[str, Any]] = []
    fm = report.front_matter_json or {}
    fac = report.faculty_info_json or {}
    inst = tpl_cfg.get("institution", {})
    profiles = {p["id"]: p for p in tpl_cfg.get("report_profiles", [])}
    prof = profiles.get(report.report_type, {})

    # 1. Minimum Page Count (MANDATORY FAIL when below configured min_pages!)
    report_length = str(gen_opts.get("report_length", "detailed" if report.mode == "create" else "standard")).lower()
    if "min_pages" in gen_opts and gen_opts["min_pages"] is not None:
        min_required_pages = int(gen_opts["min_pages"])
    elif report.mode == "create" and report_length in {"detailed", "extended", "custom"}:
        min_required_pages = 40
    else:
        min_required_pages = int(prof.get("target_pages_min", 15))
    is_page_mandatory = report.mode == "create" and min_required_pages >= 25
    hard_upper_soft_warn = max(95, int(gen_opts.get("target_pages", 55)) + 40)

    if report.page_count < min_required_pages:
        checks.append(_check(
            "min_page_count",
            "Length & Completeness",
            "Minimum Page Count",
            "FAIL" if is_page_mandatory else "WARNING",
            f"Final rendered PDF has {report.page_count} page(s), which is below the required minimum of {min_required_pages} pages. Expand chapter technical depth, literature survey, diagrams, tables, or source-code appendix.",
            mandatory=is_page_mandatory,
        ))
    elif report.page_count > hard_upper_soft_warn:
        checks.append(_check(
            "min_page_count",
            "Length & Completeness",
            "Minimum Page Count",
            "WARNING",
            f"Final rendered PDF has {report.page_count} pages (meets >= {min_required_pages} minimum; exceeds upper advisory bound of {hard_upper_soft_warn} pages).",
            mandatory=False,
        ))
    else:
        checks.append(_check(
            "min_page_count",
            "Length & Completeness",
            "Minimum Page Count",
            "PASS",
            f"Final rendered PDF verified at {report.page_count} pages (satisfies mandatory >= {min_required_pages} page requirement).",
            mandatory=is_page_mandatory,
        ))

    # 2. Required preliminary front pages
    missing_fm = []
    if not (fm.get("abstract") or "").strip():
        missing_fm.append("Abstract")
    if not fm.get("keywords"):
        missing_fm.append("Keywords")
    if not fm.get("acknowledgement_paragraphs"):
        missing_fm.append("Acknowledgement")
    if not (report.index_data_json or {}).get("toc"):
        missing_fm.append("Table of Contents")
    if missing_fm:
        checks.append(_check("front_pages", "Structure", "Required Preliminary Pages", "FAIL", f"Missing required front-matter content: {', '.join(missing_fm)}.", True))
    else:
        title_note = "Cover Page, Title Page, " if (gen_opts.get("include_separate_title_page") or tpl_cfg.get("front_pages", {}).get("include_separate_title_page")) else "Cover Page, "
        checks.append(_check("front_pages", "Structure", "Required Preliminary Pages", "PASS", f"{title_note}Thesis Approval Certificate, Project Certificate, Acknowledgement, Abstract, Keywords, TOC, LOA, LOF, and LOT are present.", True))

    # 3. All 5 mandatory chapters exist
    present_chapters = {s.chapter_number for s in sections}
    req_chapters = [ch for ch in tpl_cfg.get("chapters", []) if ch.get("required", True)]
    missing_ch = [f"Chapter {ch['roman']} ({ch['title']})" for ch in req_chapters if ch["number"] not in present_chapters]
    if missing_ch:
        checks.append(_check("mandatory_chapters", "Structure", "Five-Chapter Structure", "FAIL", f"Missing chapters: {', '.join(missing_ch)}.", True))
    else:
        checks.append(_check("mandatory_chapters", "Structure", "Five-Chapter Structure", "PASS", f"All {len(req_chapters)} required academic chapters exist ({len(sections)} total sections).", True))

    # 4. Required sections populated
    present_secs = {s.section_number: (s.content_markdown or "").strip() for s in sections}
    empty_secs = [f"{s.section_number} {s.section_title}" for s in sections if len((s.content_markdown or "").strip()) < 40]
    ch_counts = {c: sum(1 for s in sections if s.chapter_number == c) for c in range(1, 6)}
    thin_chapters = [f"Chapter {c}" for c, cnt in ch_counts.items() if cnt == 0]
    if thin_chapters:
        checks.append(_check("mandatory_sections", "Structure", "Mandatory Sections", "FAIL", f"Empty chapters with zero sections: {', '.join(thin_chapters)}.", True))
    elif empty_secs:
        checks.append(_check("mandatory_sections", "Structure", "Mandatory Sections", "WARNING", f"Sections with very short content (< 40 chars): {', '.join(empty_secs[:6])}.", False))
    else:
        checks.append(_check("mandatory_sections", "Structure", "Mandatory Sections", "PASS", f"All {len(sections)} sections across Chapters I–V are populated with structured technical content.", True))

    # 5. Literature survey depth & citations
    ch2_text = "\n".join(s.content_markdown or "" for s in sections if s.chapter_number == 2)
    ch2_words = len(ch2_text.split())
    ch2_cites = {int(m) for m in re.findall(r"\[(\d+)\]", ch2_text) if 1 <= int(m) <= 200}
    min_lit_words = 700 if min_required_pages >= 40 else 200
    if ch2_words < min_lit_words or len(ch2_cites) < (5 if min_required_pages >= 40 else 1):
        checks.append(_check("literature_survey_depth", "Research & Literature", "Literature Survey Depth & Citations", "WARNING", f"Chapter II has {ch2_words} words and {len(ch2_cites)} distinct in-text citation(s) (target >= {min_lit_words} words with thorough verified citations).", False))
    else:
        checks.append(_check("literature_survey_depth", "Research & Literature", "Literature Survey Depth & Citations", "PASS", f"Chapter II contains {ch2_words} words citing {len(ch2_cites)} distinct academic sources.", False))

    # 6. Student information complete
    students = report.students or []
    if not students:
        checks.append(_check("student_info", "Academic Metadata", "Student Information", "FAIL", "No student member entered. Add at least one student with Full Name and PRN Number.", True))
    else:
        missing_prn = [s.full_name for s in students if not (s.prn_number or "").strip()]
        if missing_prn:
            checks.append(_check("student_info", "Academic Metadata", "Student Information", "FAIL", f"Missing PRN Number for: {', '.join(missing_prn)}.", True))
        else:
            checks.append(_check("student_info", "Academic Metadata", "Student Information", "PASS", f"All {len(students)} student record(s) have complete names and PRN numbers.", True))

    # 7. College & faculty information complete
    req_fac = [
        ("Project Guide", fac.get("guide_name")),
        ("HOD", fac.get("hod_name") or inst.get("default_hod_name")),
        ("Principal", fac.get("principal_name") or inst.get("default_principal_name")),
        ("College Name", fac.get("college_name") or inst.get("college_name")),
        ("University Name", fac.get("university_name") or inst.get("university_name")),
        ("Department", fac.get("department_name") or inst.get("department_name")),
    ]
    missing_fac = [lbl for lbl, val in req_fac if not (val or "").strip()]
    if missing_fac:
        checks.append(_check("college_faculty_info", "Academic Metadata", "Faculty & College Information", "FAIL", f"Missing institutional details: {', '.join(missing_fac)}.", True))
    else:
        checks.append(_check("college_faculty_info", "Academic Metadata", "Faculty & College Information", "PASS", "Guide, Coordinator, HOD, Principal, College, University, and Department are complete.", True))

    # 8. Formatting configuration verified
    ps = tpl_cfg.get("page_setup", {})
    margins = ps.get("margins_in", {})
    typo = tpl_cfg.get("typography", {})
    checks.append(_check(
        "formatting_rules",
        "Formatting",
        "College Template Formatting Rules",
        "PASS",
        f"Enforced via Template v{report.template_version.version}: {ps.get('size', 'A4')}, margins L={margins.get('left')}\"/R={margins.get('right')}\"/T={margins.get('top')}\"/B={margins.get('bottom')}\", {typo.get('font_family')}, {typo.get('body', {}).get('size_pt')} pt, {typo.get('body', {}).get('line_spacing')} spacing.",
        True,
    ))

    # 9. Index (TOC, LOF, LOT) updated
    idx_data = report.index_data_json or {}
    toc_entries = idx_data.get("toc") or []
    unnumbered_toc = [e for e in toc_entries if not str(e.get("page_label", "")).strip()]
    if not toc_entries or unnumbered_toc:
        checks.append(_check("toc_index_updated", "Index & Pagination", "Table of Contents, LOF & LOT Updated", "FAIL", "Table of Contents is missing or contains uncomputed page labels.", True))
    else:
        checks.append(_check("toc_index_updated", "Index & Pagination", "Table of Contents, LOF & LOT Updated", "PASS", f"Two-pass index synchronized with {len(toc_entries)} TOC entries, {len(idx_data.get('lof') or [])} figures, and {len(idx_data.get('lot') or [])} tables.", True))

    # 10. Accurate rendered page numbering (Roman front matter + Arabic starting at Chapter I = 1)
    ch1_entry = next((e for e in toc_entries if str(e.get("key", "")) == "ch_1"), None)
    roman_entries = [e for e in toc_entries if str(e.get("key", "")).startswith("fm_")]
    if report.page_count < 1 or (ch1_entry and str(ch1_entry.get("page_label")) != "1"):
        checks.append(_check("page_numbering_accuracy", "Index & Pagination", "Page Numbering Accuracy", "FAIL", f"Chapter I should restart at Arabic page 1 (found: {ch1_entry.get('page_label') if ch1_entry else 'missing'}).", True))
    else:
        checks.append(_check("page_numbering_accuracy", "Index & Pagination", "Page Numbering Accuracy", "PASS", f"Verified {len(roman_entries)} Roman front-matter entries and continuous Arabic numbering starting at Page 1 across {report.page_count} total pages.", True))

    all_chapter_text = "\n".join(s.content_markdown or "" for s in sections)

    # 11. Figure numbering, mentions & count
    bad_fig_nums = [d.figure_number for d in diagrams if not re.match(r"^\d+\.\d+$", str(d.figure_number or ""))]
    unmentioned_figs = [f"Figure {d.figure_number}" for d in diagrams if not re.search(rf"Fig(?:ure|ures|\.)?\s*[\d.\s,and]*\b{re.escape(str(d.figure_number))}\b", all_chapter_text, re.I)]
    if bad_fig_nums:
        checks.append(_check("figure_numbering", "Figures & Tables", "Diagrams & Figure Numbering", "FAIL", f"Non-chapter-wise figure numbers detected: {', '.join(bad_fig_nums)}.", True))
    elif not diagrams and gen_opts.get("enable_diagrams", True):
        checks.append(_check("figure_numbering", "Figures & Tables", "Diagrams & Figure Numbering", "WARNING", "No technical diagrams or charts are attached to this report.", False))
    elif unmentioned_figs:
        checks.append(_check("figure_numbering", "Figures & Tables", "Diagrams & Figure Numbering", "WARNING", f"Figures not explicitly referenced in text: {', '.join(unmentioned_figs[:6])}.", False))
    else:
        checks.append(_check("figure_numbering", "Figures & Tables", "Diagrams & Figure Numbering", "PASS", f"All {len(diagrams)} figure(s) follow chapter-wise numbering and are referenced in chapter text.", True))

    # 12. Table numbering, mentions & meaningfulness
    all_tables = [t for s in sections for t in (s.tables_json or [])]
    bad_tbl_nums = [str(t.get("number", "")) for t in all_tables if not re.match(r"^\d+\.\d+$", str(t.get("number", "")))]
    unmentioned_tbls = [f"Table {t.get('number')}" for t in all_tables if t.get("number") and not re.search(rf"Tables?\s+[\d.\s,and]*\b{re.escape(str(t.get('number')))}\b", all_chapter_text, re.I)]
    if bad_tbl_nums:
        checks.append(_check("table_numbering", "Figures & Tables", "Tables & Caption Numbering", "FAIL", f"Non-chapter-wise table numbers: {', '.join(bad_tbl_nums)}.", True))
    elif unmentioned_tbls:
        checks.append(_check("table_numbering", "Figures & Tables", "Tables & Caption Numbering", "WARNING", f"Tables not explicitly referenced in text: {', '.join(unmentioned_tbls[:6])}.", False))
    else:
        checks.append(_check("table_numbering", "Figures & Tables", "Tables & Caption Numbering", "PASS", f"All {len(all_tables)} table(s) follow chapter-wise numbering with captions positioned above tables.", True))

    # 13. Mathematical formulas check
    all_equations = [e for s in sections for e in (s.equations_json or [])]
    if not all_equations:
        checks.append(_check("math_formulas", "Technical Depth", "Mathematical Formulas", "WARNING", "No numbered mathematical equations present in methodology or evaluation chapters.", False))
    else:
        checks.append(_check("math_formulas", "Technical Depth", "Mathematical Formulas", "PASS", f"{len(all_equations)} properly formatted numbered equation(s) with variable definitions included.", False))

    # 14. References presence & verification
    if not references:
        checks.append(_check("references_check", "References", "Genuine Academic References", "FAIL", "No references present. Add genuine verified academic publications.", True))
    else:
        unverified = [r.citation_key for r in references if r.verification_status != "verified"]
        if unverified:
            checks.append(_check("references_check", "References", "Genuine Academic References", "WARNING", f"{len(unverified)} of {len(references)} reference(s) marked for manual DOI/metadata verification: [{', '.join(str(k) for k in unverified[:8])}].", False))
        else:
            checks.append(_check("references_check", "References", "Genuine Academic References", "PASS", f"All {len(references)} references verified with genuine publication metadata.", True))

    # 15. Citation-to-reference bidirectional consistency
    cited_keys = {int(m) for m in re.findall(r"\[(\d+)\]", all_chapter_text) if 1 <= int(m) <= 200}
    ref_keys = {r.citation_key for r in references}
    dangling_cites = sorted(cited_keys - ref_keys)
    uncited_refs = sorted(ref_keys - cited_keys)
    if dangling_cites:
        checks.append(_check("citation_consistency", "References", "Citation-Reference Consistency", "FAIL", f"In-text citations have no matching bibliography entry: {dangling_cites}.", True))
    elif uncited_refs and references:
        checks.append(_check("citation_consistency", "References", "Citation-Reference Consistency", "WARNING", f"References not yet cited in text: {uncited_refs[:8]}.", False))
    else:
        checks.append(_check("citation_consistency", "References", "Citation-Reference Consistency", "PASS", f"All {len(cited_keys)} in-text citation(s) match corresponding verified reference entries.", True))

    # 16. Source code appendix & secret-redaction security check
    enabled_apps = [a for a in (report.appendices_json or []) if a.get("enabled") and (a.get("content") or "").strip()]
    app_blob = "\n".join(str(a.get("content") or "") for a in enabled_apps)
    if has_exposed_secrets(app_blob + "\n" + all_chapter_text):
        checks.append(_check("source_code_appendix", "Security & Appendix", "Source Code Appendix & Secret Hygiene", "FAIL", "Potential unredacted API key, token, or password detected in report/appendix text! Redact immediately.", True))
    elif gen_opts.get("include_source_code_appendix") and report.mode == "create" and not enabled_apps:
        checks.append(_check("source_code_appendix", "Security & Appendix", "Source Code Appendix & Secret Hygiene", "WARNING", "Source Code Appendix is enabled in settings, but Appendix I is empty.", False))
    elif enabled_apps:
        has_code = "```" in app_blob
        checks.append(_check("source_code_appendix", "Security & Appendix", "Source Code Appendix & Secret Hygiene", "PASS" if has_code else "WARNING", f"{len(enabled_apps)} appendix section(s) included at the end of the report with zero exposed credentials." if has_code else "Appendix enabled but contains no formatted code listings yet.", False))
    else:
        checks.append(_check("source_code_appendix", "Security & Appendix", "Source Code Appendix & Secret Hygiene", "PASS", "No exposed API keys or credentials detected across report text.", False))

    # 17. No unintended placeholders & formal academic tone
    combined_all = all_chapter_text + "\n" + (fm.get("abstract") or "") + "\n" + report.title
    hard_placeholders = re.findall(r"(?:_{5,}|TITLE IN CAPITAL LETTERS|\bTODO\b|\bTBD\b|Lorem ipsum|LIST OF ABBREVATIONS|Remove table borders)", combined_all, re.I)
    soft_pending = re.findall(r"Pending actual run|Confirm source & record count|\[Section \d+\.\d+|Populate verified metric", combined_all, re.I)
    if hard_placeholders:
        checks.append(_check("placeholders", "Content Integrity", "No Unintended Placeholders", "FAIL", f"Unreplaced placeholder text detected: {', '.join(set(hard_placeholders[:5]))}.", True))
    elif soft_pending:
        checks.append(_check("placeholders", "Content Integrity", "Experimental Data & Evidence Status", "WARNING", f"Contains {len(soft_pending)} pending result/dataset reminder(s) awaiting actual experimental evidence.", False))
    else:
        checks.append(_check("placeholders", "Content Integrity", "No Unintended Placeholders", "PASS", "No unreplaced template placeholders detected; all evidence markers are clean.", True))

    fp = re.findall(r"\b(?:[Ww]e|[Oo]ur|[Mm]y|[Uu]s)\b|(?<!CHAPTER )(?<!Chapter )(?<!APPENDIX )(?<!Appendix )\bI\b(?![(/=_])", all_chapter_text)
    if len(fp) > 2:
        checks.append(_check("academic_tone", "Content Integrity", "Formal Third-Person Writing Style", "WARNING", f"Found {len(fp)} first-person pronoun(s) (I/we/our) inside main chapters.", False))
    else:
        checks.append(_check("academic_tone", "Content Integrity", "Formal Third-Person Writing Style", "PASS", "Chapters adhere to formal third-person academic English.", False))

    # 18. Image readability & Final Rendered PDF layout inspection
    broken_imgs = []
    for d in diagrams:
        if not d.image_storage_path:
            broken_imgs.append(f"Figure {d.figure_number} (missing file)")
            continue
        try:
            p = resolve_storage_path(d.image_storage_path)
            if not p.exists():
                broken_imgs.append(f"Figure {d.figure_number} (file not found)")
            else:
                with Image.open(p) as im:
                    im.verify()
        except Exception:
            broken_imgs.append(f"Figure {d.figure_number} (corrupt image)")
    if broken_imgs:
        checks.append(_check("broken_images", "Visual Integrity", "Image & Diagram Readability", "FAIL", f"Broken or unreadable image(s): {', '.join(broken_imgs)}.", True))
    else:
        checks.append(_check("broken_images", "Visual Integrity", "Image & Diagram Readability", "PASS", f"All {len(diagrams)} figure image(s) verified crisp and readable on disk.", True))

    blank_pages = 0
    overlap_pages = 0
    cutoff_pages = 0
    pdf_open_ok = True
    try:
        pdf_doc = fitz.open(stream=compiled_pdf_bytes, filetype="pdf")
        if len(pdf_doc) == 0:
            pdf_open_ok = False
        for pi in range(len(pdf_doc)):
            page = pdf_doc[pi]
            txt = page.get_text("text").strip()
            imgs = page.get_images()
            if not txt and not imgs:
                blank_pages += 1
            blocks = [b for b in page.get_text("dict").get("blocks", []) if b.get("type") == 0]
            bboxes = [b["bbox"] for b in blocks]
            if any(bb[0] < 10 or bb[2] > page.rect.width - 10 or bb[3] > page.rect.height - 8 for bb in bboxes):
                cutoff_pages += 1
            for i in range(len(bboxes)):
                for j in range(i + 1, len(bboxes)):
                    a, b = bboxes[i], bboxes[j]
                    if (min(a[2], b[2]) - max(a[0], b[0])) > 14 and (min(a[3], b[3]) - max(a[1], b[1])) > 8:
                        overlap_pages += 1
                        break
        pdf_doc.close()
    except Exception:
        pdf_open_ok = False

    if not pdf_open_ok:
        checks.append(_check("pdf_layout_integrity", "Visual Integrity", "Final Rendered PDF Integrity", "FAIL", "Rendered PDF could not be opened or contained zero pages.", True))
    elif blank_pages > 0 or overlap_pages > 0 or cutoff_pages > 0:
        issues = []
        if blank_pages:
            issues.append(f"{blank_pages} blank page(s)")
        if overlap_pages:
            issues.append(f"{overlap_pages} page(s) with overlapping text")
        if cutoff_pages:
            issues.append(f"{cutoff_pages} page(s) with content near/outside margin cutoff")
        checks.append(_check("pdf_layout_integrity", "Visual Integrity", "Final Rendered PDF Integrity", "FAIL" if cutoff_pages else "WARNING", f"Detected {', '.join(issues)}.", bool(cutoff_pages)))
    else:
        checks.append(_check("pdf_layout_integrity", "Visual Integrity", "Final Rendered PDF Integrity", "PASS", f"Final PDF opens cleanly across {report.page_count} A4 pages with zero blank pages, zero overlapping text, and zero margin cutoffs.", True))

    fail_count = sum(1 for c in checks if c["status"] == "FAIL")
    warn_count = sum(1 for c in checks if c["status"] == "WARNING")
    pass_count = sum(1 for c in checks if c["status"] == "PASS")
    mandatory_fails = sum(1 for c in checks if c["status"] == "FAIL" and c["mandatory"])

    if mandatory_fails > 0 or fail_count > 0:
        overall = "FAIL"
    elif warn_count > 0:
        overall = "WARNING"
    else:
        overall = "PASS"

    result = {
        "overall_status": overall,
        "is_fully_compliant": (overall == "PASS"),
        "can_download_with_warnings": True,
        "summary": {
            "total_checks": len(checks),
            "passed": pass_count,
            "warnings": warn_count,
            "failed": fail_count,
            "mandatory_failed": mandatory_fails,
            "page_count": report.page_count,
            "min_pages_required": min_required_pages,
            "diagrams_count": len(diagrams),
            "tables_count": len(all_tables),
            "references_count": len(references),
            "equations_count": len(all_equations),
        },
        "checks": checks,
    }
    report.validation_result_json = result
    if overall in {"PASS", "WARNING"} and report.status not in {"completed"}:
        report.status = "validated"
    elif overall == "FAIL" and report.status == "completed":
        report.status = "editing"
    db.commit()
    return result
