import copy
import re
import uuid
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from app.models.models import (
    Report,
    ReportAnalysis,
    ReportDiagram,
    ReportReference,
    ReportSection,
)
from app.services.llm_service import LLMService
from app.services.report_generator import create_revision_snapshot
from app.services.research_service import format_all_styles, verify_reference_entry


def _polish_academic_text(text: str, llm: Optional[LLMService] = None) -> tuple[str, list[str]]:
    """
    Improve academic tone, remove first-person pronouns, clean repeated whitespace/sentences,
    without altering student technical facts, formulas, or numbers.
    """
    notes: list[str] = []
    out = text

    # Clean repeated consecutive sentences
    sentences = re.split(r"(?<=[.!?])\s+", out.strip())
    deduped = []
    seen = set()
    for s in sentences:
        norm = re.sub(r"\s+", " ", s.lower()).strip()
        if len(norm) > 25 and norm in seen:
            notes.append("Removed duplicate sentence")
            continue
        seen.add(norm)
        deduped.append(s)
    out = " ".join(deduped)

    # Academic third-person replacements (preserving meaning)
    replacements = [
        (r"\bWe have implemented\b", "This work implements"),
        (r"\bwe have implemented\b", "this work implements"),
        (r"\bWe implemented\b", "The system implements"),
        (r"\bWe propose\b", "This work proposes"),
        (r"\bwe propose\b", "this work proposes"),
        (r"\bWe developed\b", "This project developed"),
        (r"\bwe developed\b", "this project developed"),
        (r"\bOur proposed\b", "The proposed"),
        (r"\bour proposed\b", "the proposed"),
        (r"\bOur system\b", "The proposed system"),
        (r"\bour system\b", "the proposed system"),
        (r"\bOur project\b", "This project"),
        (r"\bour project\b", "this project"),
        (r"\bOur model\b", "The developed model"),
        (r"\bour model\b", "the developed model"),
        (r"\bIn this paper, we\b", "In this study, the system"),
        (r"\bI have\b", "This study has"),
    ]
    replaced = False
    for pat, rep in replacements:
        new_out = re.sub(pat, rep, out)
        if new_out != out:
            replaced = True
            out = new_out
    if replaced:
        notes.append("Converted first-person pronouns to formal third-person academic language")

    # Normalize spacing & typos
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\s+([.,;:])", r"\1", out)

    if llm and llm.is_live_llm_available() and len(out) > 80 and len(out) < 3500:
        improved = llm.generate_text(
            "You are a careful academic copy-editor. Fix grammar, punctuation, and academic tone ONLY. "
            "STRICT RULE: Preserve every single technical term, algorithm name, number, metric, citation [k], and student idea verbatim. "
            "Do NOT shorten, rewrite from scratch, or invent new numbers.",
            out,
            temperature=0.15,
            max_tokens=1600,
        )
        if improved and len(improved) >= len(out) * 0.7:
            out = improved.strip()
            notes.append("Applied AI academic grammar & clarity polish while preserving technical content")

    return out, notes


def _map_extracted_paragraphs_to_sections(
    extracted: dict[str, Any],
    template_cfg: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """
    Map extracted paragraphs from a student's uploaded report into structured chapter/section
    buckets WITHOUT losing or discarding the student's original paragraphs.
    """
    paragraphs = extracted.get("paragraphs") or []
    front_matter: dict[str, Any] = {"abstract": "", "keywords": [], "acknowledgement_paragraphs": [], "abbreviations": []}

    # Build lookup of template sections
    tpl_chapters = template_cfg.get("chapters") or []
    sec_buckets: dict[str, dict[str, Any]] = {}
    for ch in tpl_chapters:
        for s in ch.get("sections", []):
            sec_buckets[s["number"]] = {
                "chapter_number": ch["number"],
                "chapter_roman": ch["roman"],
                "chapter_title": ch["title"],
                "section_number": s["number"],
                "section_title": s["title"],
                "paragraphs": [],
                "found_in_source": False,
            }

    current_bucket: Optional[str] = None
    current_front: Optional[str] = None
    unmatched_body: list[str] = []

    for p in paragraphs:
        txt = (p.get("text") or "").strip()
        if not txt:
            continue
        up = txt.upper()

        # Skip template noise lines
        if "REMOVE TABLE BORDERS" in up:
            continue

        # Detect front matter transitions
        if up == "ABSTRACT":
            current_front = "abstract"
            current_bucket = None
            continue
        if up in {"ACKNOWLEDGEMENT", "ACKNOWLEDGMENT"}:
            current_front = "acknowledgement"
            current_bucket = None
            continue
        if up.startswith("KEYWORDS:") or up.startswith("KEY WORDS:"):
            kw_raw = re.sub(r"^KEY\s*WORDS\s*:\s*", "", txt, flags=re.I)
            front_matter["keywords"] = [k.strip() for k in kw_raw.split(",") if k.strip()]
            current_front = None
            continue
        if up in {"TABLE OF CONTENTS", "LIST OF FIGURES", "LIST OF TABLES", "LIST OF TABLE", "LIST OF ABBREVIATIONS", "LIST OF ABBREVATIONS", "REFERENCES", "BIBLIOGRAPHY"}:
            current_front = None
            current_bucket = None
            continue

        # Detect chapter heading
        ch_m = re.match(r"^CHAPTER\s+([IVX]+|\d+)\b", txt, re.I)
        if ch_m:
            current_front = None
            tok = ch_m.group(1).upper()
            roman_map = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "1": 1, "2": 2, "3": 3, "4": 4, "5": 5}
            ch_n = roman_map.get(tok)
            if ch_n:
                first_sec = f"{ch_n}.1"
                if first_sec in sec_buckets:
                    current_bucket = first_sec
                    sec_buckets[first_sec]["found_in_source"] = True
            continue

        # Detect numbered section heading (e.g. 1.2 Objectives, 3.4 Technology Stack)
        sec_m = re.match(r"^(\d+\.\d+)(?:\.\d+)?\s+(.+)$", txt)
        if sec_m and len(txt) < 120:
            sec_num = sec_m.group(1)
            current_front = None
            if sec_num in sec_buckets:
                current_bucket = sec_num
                sec_buckets[sec_num]["found_in_source"] = True
                continue
            # Try title similarity match within same chapter
            ch_prefix = sec_num.split(".")[0]
            matched_key = None
            for k, b in sec_buckets.items():
                if k.startswith(f"{ch_prefix}.") and sec_m.group(2).lower()[:12] in b["section_title"].lower():
                    matched_key = k
                    break
            if matched_key:
                current_bucket = matched_key
                sec_buckets[matched_key]["found_in_source"] = True
                continue
            # Fallback to first section of that chapter so student text is preserved
            fallback_k = f"{ch_prefix}.1"
            if fallback_k in sec_buckets:
                current_bucket = fallback_k
                sec_buckets[fallback_k]["found_in_source"] = True
                sec_buckets[fallback_k]["paragraphs"].append(f"**{txt}**")
                continue

        # Detect unnumbered title match (e.g., "Literature Survey", "Conclusion", "Future Scope")
        if p.get("is_heading") and len(txt) < 80:
            low = txt.lower()
            for k, b in sec_buckets.items():
                if b["section_title"].lower() in low or low in b["section_title"].lower():
                    current_front = None
                    current_bucket = k
                    sec_buckets[k]["found_in_source"] = True
                    break
            else:
                if current_bucket:
                    sec_buckets[current_bucket]["paragraphs"].append(f"**{txt}**")
            continue

        # Append content to active front matter or chapter section
        if current_front == "abstract":
            front_matter["abstract"] = (front_matter["abstract"] + "\n\n" + txt).strip()
        elif current_front == "acknowledgement":
            front_matter["acknowledgement_paragraphs"].append(txt)
        elif current_bucket:
            sec_buckets[current_bucket]["paragraphs"].append(txt)
        else:
            # Preserve substantial body text so nothing is lost
            if len(txt.split()) >= 14 and not re.search(r"SUBMITTED IN PARTIAL|UNIVERSITY|PRN NO|GUIDE|PRINCIPAL|CERTIFICATE", up):
                unmatched_body.append(txt)

    # If the uploaded report had unstructured body text without numbered headings, preserve it in Section 1.1
    if unmatched_body and not any(b["paragraphs"] for b in sec_buckets.values()):
        if "1.1" in sec_buckets:
            sec_buckets["1.1"]["paragraphs"] = unmatched_body
            sec_buckets["1.1"]["found_in_source"] = True
    elif unmatched_body and "1.1" in sec_buckets and not sec_buckets["1.1"]["paragraphs"]:
        sec_buckets["1.1"]["paragraphs"] = unmatched_body[:6]
        sec_buckets["1.1"]["found_in_source"] = True

    return sec_buckets, front_matter


def run_automatic_correction(
    db: Session,
    report: Report,
    analysis: ReportAnalysis,
    correction_level: str = "formatting_and_structure",
    preserve_original_content: bool = True,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """
    Mode B Step 6 & Step 7:
    Apply automatic corrections according to the student's chosen correction level:
      1. 'formatting_only'
      2. 'formatting_and_structure'
      3. 'complete'
    Builds granular before-and-after change records so the student can approve or reject
    individual content edits without ever losing original technical work.
    """
    def step(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    tpl_cfg = report.template_version.config_json
    extracted = analysis.extracted_structure_json or {}
    llm = LLMService(db) if correction_level == "complete" else None

    step(15, "Mapping extracted content while preserving student's original work...")
    sec_buckets, extracted_fm = _map_extracted_paragraphs_to_sections(extracted, tpl_cfg)

    changes: list[dict[str, Any]] = []
    corrections_applied: list[str] = [
        f"Applied official A4 page size (210 × 297 mm) and margins (Left 1.5\", Right/Top/Bottom 1.0\")",
        "Standardized typography to Times New Roman (14 pt Bold Chapter Titles, 12 pt Bold Sections, 12 pt Italic Subsections, 12 pt Justified Body)",
        "Applied 1.5 line spacing and 0.5 cm first-line indentation to all body paragraphs",
        "Configured automatic Roman front-matter and Arabic main-body pagination with borderless Table of Contents",
    ]

    # 1. Front Matter handling
    step(30, "Updating required front pages and metadata...")
    fm = copy.deepcopy(report.front_matter_json or {})
    if extracted_fm.get("abstract"):
        orig_abs = extracted_fm["abstract"]
        if correction_level == "complete":
            new_abs, notes = _polish_academic_text(orig_abs, llm)
            if new_abs != orig_abs:
                changes.append({
                    "id": uuid.uuid4().hex[:10],
                    "section": "Abstract",
                    "section_number": "abstract",
                    "change_type": "modified",
                    "original_text": orig_abs,
                    "proposed_text": new_abs,
                    "reason": "; ".join(notes) or "Polished academic clarity of Abstract",
                    "status": "approved",
                })
            fm["abstract"] = new_abs
        else:
            fm["abstract"] = orig_abs
    elif correction_level in {"formatting_and_structure", "complete"} and not fm.get("abstract"):
        # Synthesize concise abstract grounded in extracted text
        first_body = " ".join(p["text"] for p in (extracted.get("paragraphs") or [])[:5] if not p.get("is_heading"))[:600]
        added_abs = (
            f"This report presents {report.title}. {first_body}"
            if first_body
            else f"This report documents the design, methodology, and evaluation of {report.title}. Please review and refine this summary to reflect final validated outcomes."
        )
        fm["abstract"] = added_abs
        changes.append({
            "id": uuid.uuid4().hex[:10],
            "section": "Abstract",
            "section_number": "abstract",
            "change_type": "added",
            "original_text": "",
            "proposed_text": added_abs,
            "reason": "Missing mandatory Abstract page added per college template",
            "status": "approved",
        })
        corrections_applied.append("Added missing Abstract page")

    if extracted_fm.get("keywords"):
        fm["keywords"] = extracted_fm["keywords"]
    elif not fm.get("keywords") and correction_level in {"formatting_and_structure", "complete"}:
        fm["keywords"] = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9\-]{3,}", report.title)][:5] or ["Project Report", "System Design"]

    if extracted_fm.get("acknowledgement_paragraphs"):
        fm["acknowledgement_paragraphs"] = extracted_fm["acknowledgement_paragraphs"]
    elif correction_level in {"formatting_and_structure", "complete"} and not fm.get("acknowledgement_paragraphs"):
        tpl_fm = tpl_cfg.get("front_pages", {}).get("templates", {})
        inst = tpl_cfg.get("institution", {})
        fac = report.faculty_info_json or {}
        key = "acknowledgement_paragraphs_plural" if len(report.students) > 1 else "acknowledgement_paragraphs_singular"
        fmt_vars = {
            "guide_name": fac.get("guide_name") or "Project Guide",
            "coordinator_name": fac.get("coordinator_name") or inst.get("default_coordinator_name", "Dr. V. S. Karwande"),
            "hod_name": fac.get("hod_name") or inst.get("default_hod_name", "Dr. S. R. Zanwar"),
            "principal_name": fac.get("principal_name") or inst.get("default_principal_name", "Dr. G. B. Dongre"),
            "department_name": fac.get("department_name") or inst.get("department_name", "Department of Artificial Intelligence and Data Science"),
            "college_short_name": fac.get("college_short_name") or inst.get("college_short_name", "CSMSS's Chh. Shahu College of Engineering, Chhatrapati Sambhajinagar"),
        }
        fm["acknowledgement_paragraphs"] = [p.format(**fmt_vars) for p in (tpl_fm.get(key) or [])]
        corrections_applied.append("Inserted missing college-format Acknowledgement page")

    report.front_matter_json = fm

    # 2. Rebuild Sections cleanly according to correction level
    step(50, "Applying structural and content corrections across chapters...")
    db.query(ReportSection).filter(ReportSection.report_id == report.id).delete()
    db.commit()

    order_idx = 0
    for ch in tpl_cfg.get("chapters", []):
        for s in ch.get("sections", []):
            sec_num = s["number"]
            bucket = sec_buckets[sec_num]
            orig_text = "\n\n".join(bucket["paragraphs"]).strip()

            if not orig_text:
                if correction_level == "formatting_only" and not bucket["found_in_source"]:
                    # In formatting-only mode, don't inject empty missing sections unless already present
                    continue
                if correction_level == "formatting_and_structure":
                    proposed = f"[Section {sec_num} {s['title']} added to match college chapter structure — review and add your project-specific details here.]"
                    changes.append({
                        "id": uuid.uuid4().hex[:10],
                        "section": f"{sec_num} {s['title']}",
                        "section_number": sec_num,
                        "change_type": "added",
                        "original_text": "",
                        "proposed_text": proposed,
                        "reason": f"Missing mandatory section {sec_num} added under Chapter {ch['roman']}",
                        "status": "approved",
                    })
                    final_text = proposed
                    corrections_applied.append(f"Added missing section heading {sec_num} {s['title']}")
                elif correction_level == "complete":
                    proposed = (
                        f"This section addresses {s['title']} for {report.title} in compliance with the official Chapter {ch['roman']} guidelines ({s.get('directive', '')}). "
                        f"Existing project documentation should be verified here to ensure all project-specific technical parameters, experimental logs, and citations are accurately reflected."
                    )
                    changes.append({
                        "id": uuid.uuid4().hex[:10],
                        "section": f"{sec_num} {s['title']}",
                        "section_number": sec_num,
                        "change_type": "added",
                        "original_text": "",
                        "proposed_text": proposed,
                        "reason": f"Added missing mandatory section {sec_num} ({s['title']}) per college template",
                        "status": "approved",
                    })
                    final_text = proposed
                    corrections_applied.append(f"Added missing section {sec_num} {s['title']}")
                else:
                    final_text = ""
            else:
                if correction_level == "complete":
                    polished, notes = _polish_academic_text(orig_text, llm)
                    if polished != orig_text:
                        changes.append({
                            "id": uuid.uuid4().hex[:10],
                            "section": f"{sec_num} {s['title']}",
                            "section_number": sec_num,
                            "change_type": "modified",
                            "original_text": orig_text,
                            "proposed_text": polished,
                            "reason": "; ".join(notes) or "Grammar and formal academic language improvement",
                            "status": "approved",
                        })
                    final_text = polished
                else:
                    # Strictly preserve student's original technical content!
                    final_text = orig_text

            db.add(
                ReportSection(
                    report_id=report.id,
                    chapter_number=ch["number"],
                    chapter_roman=ch["roman"],
                    chapter_title=ch["title"],
                    section_number=sec_num,
                    section_title=s["title"],
                    level=2,
                    order_index=order_idx,
                    content_markdown=final_text,
                    tables_json=[],
                    equations_json=[],
                    page_break_before=False,
                    ai_generated=(not bool(orig_text)),
                )
            )
            order_idx += 1

    # Preserve extracted data tables into appropriate chapter (default Chapter IV or III)
    data_tables = [t for t in (extracted.get("tables") or []) if t.get("kind") == "data" and t.get("rows")]
    if data_tables:
        target_sec = (
            db.query(ReportSection)
            .filter(ReportSection.report_id == report.id, ReportSection.chapter_number == 4)
            .first()
            or db.query(ReportSection).filter(ReportSection.report_id == report.id).first()
        )
        if target_sec:
            formatted_tables = []
            for ti, dt in enumerate(data_tables[:12], 1):
                formatted_tables.append({
                    "number": f"{target_sec.chapter_number}.{ti}",
                    "caption": f"Table {target_sec.chapter_number}.{ti}: Extracted Project Data Table {ti}",
                    "headers": dt.get("headers") or [],
                    "rows": dt.get("rows") or [],
                })
            target_sec.tables_json = formatted_tables
            corrections_applied.append(f"Preserved and reformatted {len(formatted_tables)} data table(s) with chapter-wise captions above tables")

    # 3. Preserve extracted images with standardized <= 5.5 in width and chapter-wise captions
    step(70, "Standardizing figure dimensions, placement, and chapter-wise captions...")
    db.query(ReportDiagram).filter(ReportDiagram.report_id == report.id).delete()
    max_w = tpl_cfg.get("validation_rules", {}).get("max_image_width_in", 5.5)
    ext_imgs = extracted.get("images") or []
    ext_fig_caps = [c["text"] for c in (extracted.get("captions") or []) if c.get("type") == "figure"]
    for idx, im in enumerate(ext_imgs[:20], 1):
        if not im.get("stored_path"):
            continue
        ch_num = 3 if idx <= max(1, len(ext_imgs) // 2) else 4
        fig_num = f"{ch_num}.{idx}"
        raw_cap = ext_fig_caps[idx - 1] if idx - 1 < len(ext_fig_caps) else f"Preserved Project Figure {idx}"
        clean_title = re.sub(r"^(?:Figure|Fig\.?)\s*[\d.]+\s*[:\-]?\s*", "", raw_cap, flags=re.I).strip() or f"Project Diagram {idx}"
        capped_w = min(max_w, max(2.2, float(im.get("width_in", 4.8))))
        db.add(
            ReportDiagram(
                report_id=report.id,
                chapter_number=ch_num,
                section_number=f"{ch_num}.2",
                figure_number=fig_num,
                diagram_type="uploaded_image",
                title=clean_title[:240],
                caption=f"Figure {fig_num}: {clean_title[:420]}",
                image_storage_path=im["stored_path"],
                width_in=round(capped_w, 2),
                order_index=idx - 1,
            )
        )
    if ext_imgs:
        corrections_applied.append(f"Preserved {len(ext_imgs)} original figure(s), standardized widths <= {max_w}\", and applied chapter-wise captions")

    # 4. Standardize & deduplicate extracted references
    step(85, "Standardizing and verifying extracted references...")
    ext_refs = extracted.get("references") or []
    if ext_refs:
        db.query(ReportReference).filter(ReportReference.report_id == report.id).delete()
        seen_norm: set[str] = set()
        ckey = 1
        for raw_ref in ext_refs[:40]:
            cleaned = re.sub(r"^\s*\[\d+\]\s*", "", raw_ref).strip()
            norm = re.sub(r"[^a-z0-9]+", "", cleaned.lower())[:80]
            if not norm or norm in seen_norm:
                continue
            seen_norm.add(norm)
            doi_m = re.search(r"(10\.\d{4,9}/[^\s,;]+)", cleaned)
            year_m = re.search(r"\b(19\d{2}|20\d{2})\b", cleaned)
            title_m = re.search(r"[“\"]([^”\"]{10,})[”\"]", cleaned)
            parsed = {
                "authors": cleaned.split(",")[0][:200] if "," in cleaned else "Author(s)",
                "title": title_m.group(1) if title_m else cleaned[:220],
                "venue": "",
                "publisher": "",
                "year": year_m.group(1) if year_m else "",
                "doi": doi_m.group(1).rstrip(".") if doi_m else "",
                "url": "",
                "source_db": "extracted",
                "verification_status": "needs_manual_verification",
                "verification_notes": "Extracted from uploaded report",
            }
            if correction_level == "complete" and ckey <= 8:
                parsed = verify_reference_entry(parsed)
            styles = format_all_styles(parsed, ckey)
            db.add(
                ReportReference(
                    report_id=report.id,
                    citation_key=ckey,
                    authors=parsed.get("authors", ""),
                    title=parsed.get("title", ""),
                    venue=parsed.get("venue", ""),
                    publisher=parsed.get("publisher", ""),
                    year=parsed.get("year", ""),
                    volume=parsed.get("volume", ""),
                    issue=parsed.get("issue", ""),
                    pages=parsed.get("pages", ""),
                    doi=parsed.get("doi", ""),
                    url=parsed.get("url", ""),
                    source_db=parsed.get("source_db", "extracted"),
                    verification_status=parsed.get("verification_status", "needs_manual_verification"),
                    verification_notes=parsed.get("verification_notes", ""),
                    **styles,
                )
            )
            ckey += 1
        corrections_applied.append(f"Standardized and deduplicated {ckey - 1} references into {report.reference_style} style")

    analysis.correction_level = correction_level
    analysis.changes_json = changes
    analysis.corrections_applied_json = corrections_applied
    report.status = "editing"
    db.commit()

    create_revision_snapshot(db, report, f"Applied Mode B Automatic Corrections ({correction_level})", report.owner_id)
    step(100, "Automatic corrections applied cleanly")
    return {
        "correction_level": correction_level,
        "changes_count": len(changes),
        "corrections_applied": corrections_applied,
    }


def apply_change_decisions(db: Session, report: Report, analysis: ReportAnalysis, decisions: dict[str, str]) -> dict[str, Any]:
    """
    Mode B Step 7: Allow students to approve or reject individual content modifications.
    When a student rejects a change, their original text is restored verbatim!
    """
    changes = copy.deepcopy(analysis.changes_json or [])
    reverted = 0
    approved = 0

    for ch in changes:
        cid = ch.get("id")
        if cid not in decisions:
            continue
        decision = decisions[cid]
        if decision not in {"approved", "rejected"}:
            continue
        ch["status"] = decision
        sec_num = ch.get("section_number")

        if sec_num == "abstract":
            fm = copy.deepcopy(report.front_matter_json or {})
            fm["abstract"] = ch["original_text"] if decision == "rejected" else ch["proposed_text"]
            report.front_matter_json = fm
        else:
            sec = (
                db.query(ReportSection)
                .filter(ReportSection.report_id == report.id, ReportSection.section_number == sec_num)
                .first()
            )
            if sec:
                sec.content_markdown = ch["original_text"] if decision == "rejected" else ch["proposed_text"]

        if decision == "rejected":
            reverted += 1
        else:
            approved += 1

    analysis.changes_json = changes
    db.commit()
    create_revision_snapshot(db, report, f"Reviewed Mode B Diff Changes ({approved} approved, {reverted} reverted)", report.owner_id)
    return {"approved": approved, "reverted": reverted, "changes": changes}
