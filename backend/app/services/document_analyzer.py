import re
import uuid
from typing import Any

from app.services.research_service import verify_reference_entry


def _finding(
    category: str,
    severity: str,
    description: str,
    location: str,
    required_correction: str,
    auto_fixable: bool,
    rule_id: str = "",
) -> dict[str, Any]:
    return {
        "id": uuid.uuid4().hex[:10],
        "rule_id": rule_id,
        "category": category,
        "severity": severity,  # fail | warning | info
        "description": description,
        "location": location,
        "required_correction": required_correction,
        "auto_fixable": auto_fixable,
    }


def analyze_extracted_document(
    extracted: dict[str, Any],
    template_cfg: dict[str, Any],
    verify_dois_online: bool = False,
) -> dict[str, Any]:
    """
    Mode B Step 3 & Step 4:
    Deterministically compare an extracted student report (DOCX/PDF/OCR) against the
    approved college TemplateVersion config across Structure, Formatting, Index/Pagination,
    Content, References, and Visuals. Returns real calculated compliance scores & findings.
    """
    findings: list[dict[str, Any]] = []
    full_text = extracted.get("full_text") or ""
    full_upper = full_text.upper()
    paragraphs = extracted.get("paragraphs") or []
    headings = extracted.get("headings") or []
    sections_meta = extracted.get("sections_meta") or []
    images = extracted.get("images") or []
    tables = extracted.get("tables") or []
    captions = extracted.get("captions") or []
    toc_entries = extracted.get("toc_entries") or []
    references = extracted.get("references") or []

    # =========================================================================
    # A. STRUCTURE ANALYSIS
    # =========================================================================
    struct_checks_total = 0
    struct_checks_passed = 0

    required_front = [
        ("Cover / Title Page", ["UNIVERSITY", "SUBMITTED IN PARTIAL FULFILLMENT", "UNDER THE GUIDANCE"], "Front Matter"),
        ("Thesis Approval Certificate", ["THESIS APPROVAL CERTIFICATE"], "Front Matter"),
        ("Project Certificate", ["CERTIFICATE"], "Front Matter"),
        ("Acknowledgement", ["ACKNOWLEDGEMENT", "ACKNOWLEDGMENT"], "Front Matter"),
        ("Abstract", ["ABSTRACT"], "Front Matter"),
        ("Keywords", ["KEYWORDS", "KEY WORDS"], "Abstract Page"),
        ("Table of Contents", ["TABLE OF CONTENTS"], "Front Matter"),
        ("List of Abbreviations", ["LIST OF ABBREVIATIONS", "LIST OF ABBREVATIONS"], "Front Matter"),
        ("List of Figures", ["LIST OF FIGURES"], "Front Matter"),
        ("List of Tables", ["LIST OF TABLES", "LIST OF TABLE"], "Front Matter"),
    ]
    for label, markers, loc in required_front:
        struct_checks_total += 1
        if any(m in full_upper for m in markers):
            struct_checks_passed += 1
        else:
            findings.append(
                _finding(
                    "structure",
                    "fail",
                    f"{label} is missing from the document.",
                    loc,
                    f"Insert the official college-formatted {label} in the prescribed front-matter position.",
                    True,
                    f"missing_{label.lower().replace(' ', '_')}",
                )
            )

    # Check every required chapter and section from database TemplateVersion
    for ch in template_cfg.get("chapters", []):
        ch_num = ch["number"]
        ch_rom = ch["roman"]
        ch_title = ch["title"]
        struct_checks_total += 1
        ch_pat = re.compile(rf"CHAPTER\s+(?:{ch_rom}|{ch_num})\b|{re.escape(ch_title)}", re.I)
        if ch_pat.search(full_text):
            struct_checks_passed += 1
        else:
            findings.append(
                _finding(
                    "structure",
                    "fail",
                    f"Chapter {ch_rom} ({ch_title}) heading is missing.",
                    f"Chapter {ch_rom}",
                    f"Add 'CHAPTER {ch_rom} – {ch_title}' starting on a new page.",
                    True,
                    f"missing_chapter_{ch_num}",
                )
            )
        for sec in ch.get("sections", []):
            sec_num = sec["number"]
            sec_title = sec["title"]
            struct_checks_total += 1
            sec_pat = re.compile(rf"\b{re.escape(sec_num)}\b|{re.escape(sec_title)}", re.I)
            if sec_pat.search(full_text):
                struct_checks_passed += 1
            else:
                findings.append(
                    _finding(
                        "structure",
                        "warning",
                        f"Chapter {ch_rom} is missing section {sec_num} ({sec_title}).",
                        f"Chapter {ch_rom}",
                        f"Insert section '{sec_num} {sec_title}' following the official chapter structure.",
                        True,
                        f"missing_section_{sec_num}",
                    )
                )

    # References section
    struct_checks_total += 1
    if "REFERENCES" in full_upper or "BIBLIOGRAPHY" in full_upper:
        struct_checks_passed += 1
    else:
        findings.append(
            _finding(
                "structure",
                "fail",
                "References / Bibliography section is missing.",
                "Back Matter",
                "Add a properly formatted References section after Chapter V.",
                True,
                "missing_references",
            )
        )

    structure_score = round((struct_checks_passed / max(1, struct_checks_total)) * 100)

    # =========================================================================
    # B. FORMATTING ANALYSIS
    # =========================================================================
    fmt_checks_total = 0
    fmt_checks_passed = 0
    page_cfg = template_cfg.get("page_setup", {})
    exp_margins = page_cfg.get("margins_in", {"left": 1.5, "right": 1.0, "top": 1.0, "bottom": 1.0})
    tol = template_cfg.get("validation_rules", {}).get("margin_tolerance_in", 0.08)
    typo = template_cfg.get("typography", {})
    exp_font = typo.get("font_family", "Times New Roman")
    exp_body_size = typo.get("body", {}).get("size_pt", 12.0)
    exp_ls = typo.get("body", {}).get("line_spacing", 1.5)
    exp_indent = typo.get("body", {}).get("first_line_indent_cm", 0.5)

    # Page size & Margins (from first representative section/page)
    if sections_meta:
        s0 = sections_meta[min(1, len(sections_meta) - 1)]
        # Page size A4 check
        fmt_checks_total += 1
        if abs(s0.get("width_in", 8.27) - 8.27) <= 0.2 and abs(s0.get("height_in", 11.69) - 11.69) <= 0.25:
            fmt_checks_passed += 1
        else:
            findings.append(
                _finding(
                    "formatting",
                    "fail",
                    f"Page size is {s0.get('width_in')}\" × {s0.get('height_in')}\" instead of prescribed A4 (8.27\" × 11.69\").",
                    "Document Page Setup",
                    "Convert all sections to A4 portrait (210 mm × 297 mm).",
                    True,
                    "wrong_page_size",
                )
            )

        for side in ("left", "right", "top", "bottom"):
            fmt_checks_total += 1
            actual = s0.get(f"{side}_margin_in", 1.0)
            target = exp_margins.get(side, 1.0)
            if abs(actual - target) <= tol:
                fmt_checks_passed += 1
            else:
                findings.append(
                    _finding(
                        "formatting",
                        "fail",
                        f"{side.title()} margin is {actual}\" instead of prescribed {target}\".",
                        "Document Page Setup",
                        f"Set {side} margin to {target} inch across all sections.",
                        True,
                        f"wrong_{side}_margin",
                    )
                )

    body_paras = [p for p in paragraphs if not p.get("is_heading") and len(p.get("text", "").split()) >= 12]
    if body_paras:
        # Font check
        fmt_checks_total += 1
        wrong_font = [p for p in body_paras if exp_font.lower() not in (p.get("font") or "").lower() and "times" not in (p.get("font") or "").lower() and p.get("font") != "OCR_Detected"]
        if len(wrong_font) <= max(1, len(body_paras) * 0.1):
            fmt_checks_passed += 1
        else:
            sample_fonts = sorted({p.get("font", "Unknown") for p in wrong_font})[:3]
            findings.append(
                _finding(
                    "formatting",
                    "fail",
                    f"{len(wrong_font)} of {len(body_paras)} body paragraphs use non-prescribed font(s): {', '.join(sample_fonts)}.",
                    f"Pages {wrong_font[0].get('est_page', 1)}–{wrong_font[-1].get('est_page', 1)}",
                    f"Standardize all body text and headings to {exp_font}.",
                    True,
                    "wrong_font",
                )
            )

        # Font size check
        fmt_checks_total += 1
        wrong_size = [p for p in body_paras if abs(float(p.get("size_pt", 12.0)) - exp_body_size) > 0.6]
        if len(wrong_size) <= max(1, len(body_paras) * 0.1):
            fmt_checks_passed += 1
        else:
            findings.append(
                _finding(
                    "formatting",
                    "fail",
                    f"{len(wrong_size)} body paragraphs differ from the prescribed {exp_body_size} pt body font size.",
                    f"Page {wrong_size[0].get('est_page', 1)} and others",
                    f"Set all body paragraph text to {exp_body_size} pt {exp_font}.",
                    True,
                    "wrong_font_size",
                )
            )

        # Alignment check (Justified)
        fmt_checks_total += 1
        unjustified = [p for p in body_paras if p.get("align") != "justify"]
        if len(unjustified) <= max(1, len(body_paras) * 0.15):
            fmt_checks_passed += 1
        else:
            findings.append(
                _finding(
                    "formatting",
                    "warning",
                    f"{len(unjustified)} of {len(body_paras)} body paragraphs are not justified.",
                    f"Pages {unjustified[0].get('est_page', 1)}–{unjustified[-1].get('est_page', 1)}",
                    "Apply Justified alignment to all body text paragraphs.",
                    True,
                    "unjustified_body",
                )
            )

        # Line spacing check (1.5)
        fmt_checks_total += 1
        spaced_paras = [p for p in body_paras if p.get("line_spacing") is not None]
        wrong_ls = [p for p in spaced_paras if abs(float(p["line_spacing"]) - exp_ls) > 0.18]
        if not spaced_paras or len(wrong_ls) <= len(spaced_paras) * 0.2:
            if spaced_paras:
                fmt_checks_passed += 1
            else:
                findings.append(
                    _finding(
                        "formatting",
                        "warning",
                        f"Body paragraphs rely on default single/1.15 line spacing instead of explicit {exp_ls} line spacing.",
                        "Main Body Chapters",
                        f"Apply explicit {exp_ls} line spacing to all body paragraphs.",
                        True,
                        "default_line_spacing",
                    )
                )
        else:
            findings.append(
                _finding(
                    "formatting",
                    "fail",
                    f"{len(wrong_ls)} paragraphs do not match the prescribed {exp_ls} line spacing.",
                    f"Page {wrong_ls[0].get('est_page', 1)} onward",
                    f"Set paragraph line spacing uniformly to {exp_ls}.",
                    True,
                    "wrong_line_spacing",
                )
            )

        # First-line indent check (0.5 cm)
        fmt_checks_total += 1
        if extracted.get("extraction_method") == "python_docx":
            wrong_ind = [p for p in body_paras if abs(float(p.get("first_line_indent_cm", 0.0)) - exp_indent) > 0.25]
            if len(wrong_ind) <= len(body_paras) * 0.25:
                fmt_checks_passed += 1
            else:
                findings.append(
                    _finding(
                        "formatting",
                        "warning",
                        f"{len(wrong_ind)} body paragraphs lack the prescribed {exp_indent} cm first-line indentation.",
                        "Main Body Chapters",
                        f"Set first-line paragraph indentation to {exp_indent} cm for narrative body text.",
                        True,
                        "wrong_indent",
                    )
                )
        else:
            fmt_checks_passed += 1

    # Heading style checks
    chapter_headings = [h for h in headings if re.match(r"^CHAPTER\s+[IVX0-9]+", h.get("text", ""), re.I)]
    fmt_checks_total += 1
    bad_ch_h = [h for h in chapter_headings if (not h.get("bold") or abs(float(h.get("size_pt", 14.0)) - 14.0) > 0.8)]
    if chapter_headings and not bad_ch_h:
        fmt_checks_passed += 1
    elif bad_ch_h:
        findings.append(
            _finding(
                "formatting",
                "warning",
                f"{len(bad_ch_h)} chapter heading(s) deviate from 14 pt Bold Centered style.",
                bad_ch_h[0].get("text", "Chapter Heading")[:60],
                "Format all chapter titles as 14 pt Times New Roman Bold Centered, each starting on a new page.",
                True,
                "wrong_chapter_heading_style",
            )
        )

    formatting_score = round((fmt_checks_passed / max(1, fmt_checks_total)) * 100)

    # =========================================================================
    # C. INDEX & PAGINATION ANALYSIS
    # =========================================================================
    idx_total = 4
    idx_passed = 0
    if toc_entries or "TABLE OF CONTENTS" in full_upper:
        if toc_entries:
            idx_passed += 1
        else:
            findings.append(
                _finding(
                    "index_pagination",
                    "fail",
                    "Table of Contents heading exists but index entries are empty or missing.",
                    "Table of Contents",
                    "Rebuild the Table of Contents automatically from rendered chapter/section page positions.",
                    True,
                    "empty_toc",
                )
            )
    else:
        findings.append(
            _finding(
                "index_pagination",
                "fail",
                "Table of Contents is missing.",
                "Front Matter",
                "Generate a borderless Table of Contents with verified Roman & Arabic page numbers.",
                True,
                "missing_toc",
            )
        )

    # Check if TOC numbers look outdated or missing
    toc_has_pages = any(re.search(r"\b(?:\d+|[ivx]+)\s*$", e.get("raw", ""), re.I) for e in toc_entries)
    if toc_entries and toc_has_pages:
        # Check for common template artifact (e.g. Chapter 3 resetting to page 1 or blank pages)
        blank_toc_rows = [e for e in toc_entries if not re.search(r"(?:\d+|[ivx]+)\s*$", e.get("raw", ""), re.I)]
        if blank_toc_rows:
            findings.append(
                _finding(
                    "index_pagination",
                    "warning",
                    f"{len(blank_toc_rows)} Table of Contents entries have missing or outdated page numbers.",
                    "Table of Contents",
                    "Recalculate all TOC page numbers using the two-pass pagination engine.",
                    True,
                    "outdated_toc_pages",
                )
            )
        else:
            idx_passed += 1
    else:
        findings.append(
            _finding(
                "index_pagination",
                "warning",
                "Table of Contents page numbers cannot be verified or are outdated.",
                "Table of Contents",
                "Recalculate exact rendered page numbers automatically.",
                True,
                "unverified_toc_pages",
            )
        )

    # List of Figures & List of Tables sync
    if "LIST OF FIGURES" in full_upper:
        idx_passed += 1
    else:
        findings.append(
            _finding(
                "index_pagination",
                "warning",
                "List of Figures is missing from front matter.",
                "Front Matter",
                "Auto-generate List of Figures mapped to chapter-wise figure captions.",
                True,
                "missing_lof",
            )
        )

    if "LIST OF TABLES" in full_upper or "LIST OF TABLE" in full_upper:
        if "LIST OF TABLE\n" in full_upper or any(h.get("text", "").strip().upper() == "LIST OF TABLE" for h in headings):
            findings.append(
                _finding(
                    "index_pagination",
                    "warning",
                    "Heading uses singular 'LIST OF TABLE' instead of 'LIST OF TABLES'.",
                    "Front Matter",
                    "Normalize heading to 'LIST OF TABLES'.",
                    True,
                    "typo_list_of_tables",
                )
            )
        else:
            idx_passed += 1
    else:
        findings.append(
            _finding(
                "index_pagination",
                "warning",
                "List of Tables is missing from front matter.",
                "Front Matter",
                "Auto-generate List of Tables mapped to chapter-wise table captions.",
                True,
                "missing_lot",
            )
        )

    index_score = round((idx_passed / max(1, idx_total)) * 100)

    # =========================================================================
    # D. CONTENT & REFERENCES ANALYSIS
    # =========================================================================
    content_total = 4
    content_passed = 0

    # 1. First-person pronouns in main body (excluding Acknowledgement; handles sentence-start We/Our/My without matching CHAPTER I)
    ack_idx = full_upper.find("CHAPTER")
    chapter_text = full_text[ack_idx:] if ack_idx >= 0 else full_text
    fp_hits = re.findall(r"\b(?:[Ww]e|[Oo]ur|[Mm]y|[Uu]s)\b|(?<!CHAPTER )(?<!APPENDIX )\bI\b", chapter_text)
    if len(fp_hits) <= 2:
        content_passed += 1
    else:
        findings.append(
            _finding(
                "content",
                "warning",
                f"Detected {len(fp_hits)} first-person pronoun occurrences (I/we/our) inside main chapters.",
                "Main Chapters",
                "Rewrite first-person statements into formal third-person academic style per college guidelines.",
                True,
                "first_person_pronouns",
            )
        )

    # 2. Duplicate paragraphs check
    seen_p: dict[str, int] = {}
    dup_count = 0
    for p in body_paras:
        norm = re.sub(r"\s+", " ", p["text"].lower()).strip()
        if len(norm) > 60:
            if norm in seen_p:
                dup_count += 1
            else:
                seen_p[norm] = p["est_page"]
    if dup_count == 0:
        content_passed += 1
    else:
        findings.append(
            _finding(
                "content",
                "warning",
                f"Detected {dup_count} repeated paragraph(s) across the report.",
                "Main Body",
                "Remove redundant duplicate paragraphs while retaining original technical explanations.",
                True,
                "duplicate_paragraphs",
            )
        )

    # 3. Placeholder / template artifact detection
    placeholder_hits = re.findall(r"(?:_{5,}|TITLE IN CAPITAL LETTERS|\bTODO\b|\bTBD\b|Lorem ipsum|LIST OF ABBREVATIONS|Remove table borders)", full_text, re.I)
    if not placeholder_hits:
        content_passed += 1
    else:
        findings.append(
            _finding(
                "content",
                "fail",
                f"Found {len(placeholder_hits)} unreplaced template placeholder(s) or artifact(s) (e.g., '{placeholder_hits[0]}').",
                "Document Body / Front Matter",
                "Replace all placeholder strings and template instruction notes with actual project details.",
                True,
                "leftover_placeholders",
            )
        )

    # 4. Content depth / word count
    word_count = len(full_text.split())
    if word_count >= 1500:
        content_passed += 1
    else:
        findings.append(
            _finding(
                "content",
                "warning",
                f"Total extracted word count ({word_count} words) is low for a 30–50 page college project report.",
                "Overall Document",
                "Expand technical explanations, literature survey depth, methodology, and result analysis where supported by project details.",
                False,
                "low_word_count",
            )
        )

    content_score = round((content_passed / max(1, content_total)) * 100)

    # References Analysis
    ref_total = 3
    ref_passed = 0
    if references:
        ref_passed += 1
        missing_doi = [r for r in references if not re.search(r"10\.\d{4,9}/|\bdoi\.org\b|https?://", r, re.I)]
        if len(missing_doi) == 0:
            ref_passed += 1
        else:
            findings.append(
                _finding(
                    "references",
                    "warning",
                    f"{len(missing_doi)} of {len(references)} references are missing DOI or publication URL information.",
                    "References Section",
                    "Verify and enrich references with authentic DOI URLs via Crossref/OpenAlex or mark for manual verification.",
                    True,
                    "missing_doi",
                )
            )
        # Check in-text citations match reference count
        cited_nums = {int(n) for n in re.findall(r"\[(\d+)\]", chapter_text) if int(n) < 200}
        if cited_nums:
            uncited = [i for i in range(1, len(references) + 1) if i not in cited_nums]
            if len(uncited) <= 2:
                ref_passed += 1
            else:
                findings.append(
                    _finding(
                        "references",
                        "warning",
                        f"{len(uncited)} listed references are not cited in-text inside the chapters.",
                        "Main Chapters & References",
                        "Ensure every bibliography entry has at least one corresponding in-text citation [k].",
                        False,
                        "uncited_references",
                    )
                )
        else:
            findings.append(
                _finding(
                    "references",
                    "warning",
                    "No IEEE bracketed in-text citations ([1], [2], ...) were detected in the chapter body.",
                    "Main Chapters",
                    "Insert corresponding bracketed in-text citations matching the References list.",
                    False,
                    "missing_intext_citations",
                )
            )
    else:
        findings.append(
            _finding(
                "references",
                "fail",
                "No structured references were extracted from the References section.",
                "References Section",
                "Add genuine verified academic references formatted in IEEE style.",
                False,
                "no_references_extracted",
            )
        )

    references_score = round((ref_passed / max(1, ref_total)) * 100)

    # =========================================================================
    # E. VISUAL, FIGURES & TABLES ANALYSIS
    # =========================================================================
    vis_total = 4
    vis_passed = 0
    max_w = template_cfg.get("validation_rules", {}).get("max_image_width_in", 5.5)

    oversized_imgs = [im for im in images if float(im.get("width_in", 0)) > max_w or im.get("outside_bounds")]
    if not oversized_imgs:
        vis_passed += 1
    else:
        findings.append(
            _finding(
                "figures_tables",
                "fail",
                f"{len(oversized_imgs)} image(s) exceed the printable page width ({max_w}\") or extend outside page margins.",
                f"Page {oversized_imgs[0].get('est_page', 1)}",
                f"Resize oversized figures proportionally to <= {max_w} inches and center within page margins.",
                True,
                "oversized_images",
            )
        )

    blurry_imgs = [im for im in images if 0 < float(im.get("effective_dpi", 150)) < 90]
    if not blurry_imgs:
        vis_passed += 1
    else:
        findings.append(
            _finding(
                "figures_tables",
                "warning",
                f"{len(blurry_imgs)} image(s) have low effective resolution (< 90 DPI) and may appear blurry in print.",
                f"Page {blurry_imgs[0].get('est_page', 1)}",
                "Replace low-resolution screenshots/diagrams with high-resolution (200+ DPI) or vector-rendered figures.",
                False,
                "blurry_images",
            )
        )

    # Caption format check (Figure X.Y & Table X.Y)
    fig_caps = [c for c in captions if c["type"] == "figure"]
    bad_fig_caps = [c for c in fig_caps if not re.match(r"^Figure\s+\d+\.\d+\s*[:\-]", c["text"])]
    if not bad_fig_caps and (not images or fig_caps):
        vis_passed += 1
    else:
        if images and not fig_caps:
            findings.append(
                _finding(
                    "figures_tables",
                    "fail",
                    f"Detected {len(images)} image(s) but no chapter-wise Figure captions (e.g., 'Figure 3.1: ...').",
                    "Document Figures",
                    "Add chapter-wise numbered captions below every figure in 12 pt Times New Roman Normal.",
                    True,
                    "missing_figure_captions",
                )
            )
        elif bad_fig_caps:
            findings.append(
                _finding(
                    "figures_tables",
                    "warning",
                    f"{len(bad_fig_caps)} figure caption(s) do not follow the prescribed 'Figure X.Y: Title' format.",
                    f"Page {bad_fig_caps[0].get('est_page', 1)}",
                    "Standardize all figure captions below images as 'Figure <ch>.<seq>: <Title>' (12 pt Normal).",
                    True,
                    "wrong_figure_caption_format",
                )
            )

    # Empty pages & overlapping text check
    empty_pages = int(extracted.get("empty_pages_detected", 0))
    overlaps = int(extracted.get("overlapping_blocks", 0))
    if empty_pages == 0 and overlaps == 0:
        vis_passed += 1
    else:
        if empty_pages > 0:
            findings.append(
                _finding(
                    "figures_tables",
                    "warning",
                    f"Detected {empty_pages} unwanted blank page(s) or excessive empty whitespace.",
                    "Document Layout",
                    "Remove stray page breaks and excess blank paragraphs during reformatting.",
                    True,
                    "empty_pages",
                )
            )
        if overlaps > 0:
            findings.append(
                _finding(
                    "figures_tables",
                    "fail",
                    f"Detected {overlaps} potentially overlapping text region(s) in layout.",
                    "PDF Layout",
                    "Reflow document content cleanly into structured A4 paragraphs and tables.",
                    True,
                    "overlapping_text",
                )
            )

    figures_tables_score = round((vis_passed / max(1, vis_total)) * 100)

    overall_score = round(
        structure_score * 0.25
        + formatting_score * 0.25
        + index_score * 0.15
        + references_score * 0.15
        + figures_tables_score * 0.10
        + content_score * 0.10
    )

    return {
        "scores": {
            "structure": structure_score,
            "formatting": formatting_score,
            "index_pagination": index_score,
            "references": references_score,
            "figures_tables": figures_tables_score,
            "content": content_score,
            "overall": overall_score,
        },
        "stats": {
            "estimated_pages": extracted.get("estimated_pages", 1),
            "word_count": word_count,
            "paragraph_count": len(paragraphs),
            "heading_count": len(headings),
            "table_count": len(tables),
            "image_count": len(images),
            "reference_count": len(references),
            "ocr_used": bool(extracted.get("ocr_used", False)),
            "auto_fixable_count": sum(1 for f in findings if f["auto_fixable"]),
            "fail_count": sum(1 for f in findings if f["severity"] == "fail"),
            "warning_count": sum(1 for f in findings if f["severity"] == "warning"),
        },
        "findings": findings,
    }
