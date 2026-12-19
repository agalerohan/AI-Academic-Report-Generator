import io
import re
import zipfile
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from PIL import Image

from app.core.storage import resolve_storage_path, save_bytes

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}

ALIGN_MAP = {
    WD_ALIGN_PARAGRAPH.LEFT: "left",
    WD_ALIGN_PARAGRAPH.CENTER: "center",
    WD_ALIGN_PARAGRAPH.RIGHT: "right",
    WD_ALIGN_PARAGRAPH.JUSTIFY: "justify",
    WD_ALIGN_PARAGRAPH.JUSTIFY_MED: "justify",
    WD_ALIGN_PARAGRAPH.JUSTIFY_HI: "justify",
    WD_ALIGN_PARAGRAPH.JUSTIFY_LOW: "justify",
}


def extract_docx_document(rel_path: str, extract_images_subdir: str) -> dict[str, Any]:
    """
    Deeply inspect an uploaded DOCX report: page size, margins, styles, fonts, font sizes,
    line spacing, paragraph spacing, alignment, indentation, headings, body text, tables,
    embedded images (with pixel resolution & rendered inch dimensions), captions, headers,
    footers, TOC entries, and references.
    """
    abs_path = resolve_storage_path(rel_path)
    doc = Document(str(abs_path))

    # 1. Section page geometry & margins
    sections_meta = []
    for idx, sec in enumerate(doc.sections):
        sections_meta.append({
            "index": idx,
            "width_in": round(sec.page_width.inches, 2) if sec.page_width else 8.27,
            "height_in": round(sec.page_height.inches, 2) if sec.page_height else 11.69,
            "left_margin_in": round(sec.left_margin.inches, 2) if sec.left_margin else 1.0,
            "right_margin_in": round(sec.right_margin.inches, 2) if sec.right_margin else 1.0,
            "top_margin_in": round(sec.top_margin.inches, 2) if sec.top_margin else 1.0,
            "bottom_margin_in": round(sec.bottom_margin.inches, 2) if sec.bottom_margin else 1.0,
            "has_header": bool(sec.header and any(p.text.strip() for p in sec.header.paragraphs)),
            "has_footer": bool(sec.footer and (any(p.text.strip() for p in sec.footer.paragraphs) or "PAGE" in sec.footer._element.xml)),
            "header_text": " ".join(p.text.strip() for p in sec.header.paragraphs if p.text.strip()) if sec.header else "",
            "footer_text": " ".join(p.text.strip() for p in sec.footer.paragraphs if p.text.strip()) if sec.footer else "",
        })

    # 2. Extract embedded images cleanly from archive & map rId -> metadata
    image_map: dict[str, dict[str, Any]] = {}
    extracted_images: list[dict[str, Any]] = []
    with zipfile.ZipFile(abs_path) as z:
        rels: dict[str, str] = {}
        if "word/_rels/document.xml.rels" in z.namelist():
            rel_root = ET.fromstring(z.read("word/_rels/document.xml.rels"))
            for rel in rel_root:
                rels[rel.attrib.get("Id", "")] = rel.attrib.get("Target", "")
        for rid, target in rels.items():
            full_target = f"word/{target.lstrip('/')}" if not target.startswith("word/") else target
            if full_target in z.namelist() and any(full_target.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")):
                raw = z.read(full_target)
                try:
                    with Image.open(io.BytesIO(raw)) as im:
                        px_w, px_h = im.size
                except Exception:
                    px_w, px_h = 0, 0
                stored_rel, _ = save_bytes(raw, extract_images_subdir, Path(full_target).name)
                info = {
                    "rId": rid,
                    "filename": Path(full_target).name,
                    "stored_path": stored_rel,
                    "pixel_width": px_w,
                    "pixel_height": px_h,
                    "size_bytes": len(raw),
                }
                image_map[rid] = info
                extracted_images.append(info)

    # Default Normal style font/size fallback
    normal_style = doc.styles["Normal"] if "Normal" in doc.styles else None
    default_font = normal_style.font.name if (normal_style and normal_style.font and normal_style.font.name) else "Calibri"
    default_size = normal_style.font.size.pt if (normal_style and normal_style.font and normal_style.font.size) else 11.0

    # 3. Inspect paragraphs with exact formatting attributes
    paragraphs: list[dict[str, Any]] = []
    headings: list[dict[str, Any]] = []
    captions: list[dict[str, Any]] = []
    toc_entries: list[dict[str, Any]] = []
    references: list[str] = []
    images_in_flow: list[dict[str, Any]] = []

    current_est_page = 1
    cum_words_on_page = 0
    in_references = False
    in_toc = False
    consecutive_empty = 0
    empty_pages_detected = 0

    for idx, p in enumerate(doc.paragraphs):
        xml = p._element.xml
        has_page_break = 'w:type="page"' in xml or "<w:pageBreakBefore" in xml
        if has_page_break:
            if cum_words_on_page == 0 and idx > 0:
                empty_pages_detected += 1
            current_est_page += 1
            cum_words_on_page = 0

        text = p.text.strip()
        if not text:
            consecutive_empty += 1
            if consecutive_empty >= 18:
                empty_pages_detected += 1
                consecutive_empty = 0
        else:
            consecutive_empty = 0

        # Check embedded images in paragraph
        blips = re.findall(r'r:embed="([^"]+)"', xml)
        extents = re.findall(r'cx="(\d+)"\s+cy="(\d+)"', xml)
        for bi, rid in enumerate(blips):
            im_info = dict(image_map.get(rid, {"rId": rid, "filename": "embedded.png", "pixel_width": 0, "pixel_height": 0}))
            if bi < len(extents):
                cx, cy = int(extents[bi][0]), int(extents[bi][1])
                im_info["width_in"] = round(cx / 914400.0, 2)
                im_info["height_in"] = round(cy / 914400.0, 2)
                if im_info["width_in"] > 0 and im_info.get("pixel_width"):
                    im_info["effective_dpi"] = round(im_info["pixel_width"] / im_info["width_in"], 1)
            else:
                im_info["width_in"] = 4.5
                im_info["height_in"] = 3.0
                im_info["effective_dpi"] = 150.0
            im_info["paragraph_index"] = idx
            im_info["est_page"] = current_est_page
            images_in_flow.append(im_info)

        if not text:
            continue

        words = len(text.split())
        cum_words_on_page += words
        if cum_words_on_page > 320:
            current_est_page += 1
            cum_words_on_page = words

        style_name = p.style.name if p.style else "Normal"
        pf = p.paragraph_format

        # Resolve effective font family & size from runs or style
        run_fonts = [r.font.name for r in p.runs if r.text.strip() and r.font and r.font.name]
        run_sizes = [round(r.font.size.pt, 1) for r in p.runs if r.text.strip() and r.font and r.font.size]
        run_bold = any(bool(r.bold) for r in p.runs if r.text.strip())
        run_italic = any(bool(r.italic) for r in p.runs if r.text.strip())

        style_font = p.style.font.name if (p.style and p.style.font and p.style.font.name) else default_font
        style_size = round(p.style.font.size.pt, 1) if (p.style and p.style.font and p.style.font.size) else default_size
        eff_font = run_fonts[0] if run_fonts else style_font
        eff_size = run_sizes[0] if run_sizes else style_size

        align = ALIGN_MAP.get(pf.alignment, None)
        if align is None and p.style and p.style.paragraph_format and p.style.paragraph_format.alignment is not None:
            align = ALIGN_MAP.get(p.style.paragraph_format.alignment, "left")
        align = align or "left"

        line_spacing = None
        if pf.line_spacing is not None:
            if isinstance(pf.line_spacing, (int, float)):
                line_spacing = round(float(pf.line_spacing), 2)
            elif hasattr(pf.line_spacing, "pt"):
                line_spacing = round(pf.line_spacing.pt / max(eff_size, 10.0), 2)

        first_indent_cm = round(pf.first_line_indent.cm, 2) if pf.first_line_indent else 0.0

        is_heading = (
            style_name.lower().startswith("heading")
            or bool(re.match(r"^(?:CHAPTER\s+[IVX0-9]+|(?:\d+\.)+\d*\s+[A-Z])", text))
            or text.upper() in {
                "ABSTRACT", "ACKNOWLEDGEMENT", "ACKNOWLEDGMENT", "CERTIFICATE",
                "THESIS APPROVAL CERTIFICATE", "TABLE OF CONTENTS", "LIST OF FIGURES",
                "LIST OF TABLES", "LIST OF TABLE", "LIST OF ABBREVIATIONS", "LIST OF ABBREVATIONS",
                "REFERENCES", "BIBLIOGRAPHY", "APPENDICES",
            }
        )

        p_obj = {
            "index": idx,
            "est_page": current_est_page,
            "text": text,
            "style": style_name,
            "font": eff_font,
            "size_pt": eff_size,
            "bold": run_bold,
            "italic": run_italic,
            "align": align,
            "line_spacing": line_spacing,
            "first_line_indent_cm": first_indent_cm,
            "has_page_break": has_page_break,
            "is_heading": is_heading,
        }
        paragraphs.append(p_obj)

        if is_heading:
            headings.append(p_obj)
            upper = text.upper()
            if "TABLE OF CONTENTS" in upper:
                in_toc = True
                in_references = False
            elif upper in {"REFERENCES", "BIBLIOGRAPHY"} or upper.startswith("REFERENCES"):
                in_references = True
                in_toc = False
            elif upper.startswith("CHAPTER") or upper.startswith("APPENDIX"):
                in_toc = False
                if upper.startswith("APPENDIX"):
                    in_references = False

        if re.match(r"^(?:Figure|Fig\.?)\s+\d+", text, re.I):
            captions.append({"type": "figure", "text": text, "index": idx, "est_page": current_est_page, "bold": run_bold, "size_pt": eff_size})
        elif re.match(r"^Table\s+\d+", text, re.I):
            captions.append({"type": "table", "text": text, "index": idx, "est_page": current_est_page, "bold": run_bold, "size_pt": eff_size})

        if in_toc and not is_heading and re.search(r"\d+\s*$", text):
            toc_entries.append({"raw": text, "est_page": current_est_page})

        if in_references and not is_heading and len(text) > 15:
            references.append(text)

    # 4. Inspect tables (also detect TOC / LOF / LOT tables!)
    tables_meta: list[dict[str, Any]] = []
    for ti, tbl in enumerate(doc.tables):
        rows = []
        for row in tbl.rows[:60]:
            rows.append([c.text.strip().replace("\n", " ") for c in row.cells])
        header_join = " ".join(rows[0]).lower() if rows else ""
        tbl_kind = "data"
        if "title of chapter" in header_join or ("sr." in header_join and "page" in header_join and len(rows) > 4):
            tbl_kind = "toc"
            for r in rows[1:]:
                if any(r):
                    toc_entries.append({"raw": " | ".join(r), "cells": r})
        elif "table no" in header_join and "page" in header_join:
            tbl_kind = "lot"
        elif ("sn" in header_join or "figure" in header_join) and "page" in header_join:
            tbl_kind = "lof"
        tables_meta.append({
            "index": ti,
            "kind": tbl_kind,
            "row_count": len(tbl.rows),
            "col_count": len(tbl.columns),
            "headers": rows[0] if rows else [],
            "rows": rows[1:30] if len(rows) > 1 else [],
        })

    return {
        "extraction_method": "python_docx",
        "ocr_used": False,
        "estimated_pages": max(1, current_est_page),
        "sections_meta": sections_meta,
        "paragraphs": paragraphs,
        "headings": headings,
        "tables": tables_meta,
        "images": images_in_flow or extracted_images,
        "captions": captions,
        "toc_entries": toc_entries,
        "references": references,
        "empty_pages_detected": empty_pages_detected,
        "full_text": "\n".join(p["text"] for p in paragraphs),
    }
