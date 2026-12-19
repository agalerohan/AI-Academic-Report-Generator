import io
import re
from pathlib import Path
from typing import Any

import pymupdf as fitz
from PIL import Image

from app.core.storage import resolve_storage_path, save_bytes

_RAPID_OCR = None


def _get_rapid_ocr():
    global _RAPID_OCR
    if _RAPID_OCR is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _RAPID_OCR = RapidOCR()
        except Exception:
            _RAPID_OCR = False
    return _RAPID_OCR if _RAPID_OCR is not False else None


def _ocr_image_bytes(img_bytes: bytes) -> str:
    """Run offline OCR via RapidOCR (ONNX) with pytesseract fallback."""
    ocr = _get_rapid_ocr()
    if ocr is not None:
        try:
            result, _ = ocr(img_bytes)
            if result:
                return "\n".join(str(line[1]) for line in result if len(line) >= 2 and line[1]).strip()
        except Exception:
            pass
    try:
        import pytesseract
        with Image.open(io.BytesIO(img_bytes)) as im:
            return pytesseract.image_to_string(im).strip()
    except Exception:
        return ""


def extract_pdf_document(rel_path: str, extract_images_subdir: str) -> dict[str, Any]:
    """
    Extract full text, page dimensions, inferred margins, fonts, font sizes, headings,
    captions, images (checking DPI & page boundaries), empty pages, overlapping text,
    TOC entries, references, and page-to-content mapping from PDFs.
    Automatically triggers OCR on scanned/image-based pages.
    """
    abs_path = resolve_storage_path(rel_path)
    doc = fitz.open(str(abs_path))

    paragraphs: list[dict[str, Any]] = []
    headings: list[dict[str, Any]] = []
    captions: list[dict[str, Any]] = []
    images: list[dict[str, Any]] = []
    toc_entries: list[dict[str, Any]] = []
    references: list[str] = []
    sections_meta: list[dict[str, Any]] = []
    page_map: list[dict[str, Any]] = []

    ocr_used = False
    empty_pages = 0
    overlapping_blocks = 0
    in_references = False
    in_toc = False

    # Check native PDF outline/TOC
    native_toc = doc.get_toc() or []
    for lvl, title, pg in native_toc:
        toc_entries.append({"level": lvl, "title": title, "page": pg, "raw": f"{title} ... {pg}"})

    p_idx = 0
    for page_num in range(len(doc)):
        page = doc[page_num]
        rect = page.rect
        w_in = round(rect.width / 72.0, 2)
        h_in = round(rect.height / 72.0, 2)

        text_dict = page.get_text("dict")
        blocks = text_dict.get("blocks", [])
        text_blocks = [b for b in blocks if b.get("type") == 0]
        raw_page_text = page.get_text("text").strip()

        # Estimate margins from actual text bounding boxes on text-rich pages
        if text_blocks:
            min_x = min(b["bbox"][0] for b in text_blocks)
            max_x = max(b["bbox"][2] for b in text_blocks)
            min_y = min(b["bbox"][1] for b in text_blocks)
            max_y = max(b["bbox"][3] for b in text_blocks)
            left_m = round(min_x / 72.0, 2)
            right_m = round(max(0.0, rect.width - max_x) / 72.0, 2)
            top_m = round(min_y / 72.0, 2)
            bot_m = round(max(0.0, rect.height - max_y) / 72.0, 2)
            # Detect overlapping text blocks
            bboxes = [b["bbox"] for b in text_blocks]
            for i in range(len(bboxes)):
                for j in range(i + 1, len(bboxes)):
                    a, b = bboxes[i], bboxes[j]
                    ox = min(a[2], b[2]) - max(a[0], b[0])
                    oy = min(a[3], b[3]) - max(a[1], b[1])
                    if ox > 12 and oy > 6:
                        overlapping_blocks += 1
        else:
            left_m, right_m, top_m, bot_m = 1.0, 1.0, 1.0, 1.0

        # Check embedded images on page
        page_imgs = page.get_images(full=True)
        for im_i, im_tuple in enumerate(page_imgs):
            xref = im_tuple[0]
            try:
                base_im = doc.extract_image(xref)
                raw_bytes = base_im["image"]
                ext = base_im.get("ext", "png")
                px_w = base_im.get("width", 0)
                px_h = base_im.get("height", 0)
                im_rects = page.get_image_rects(xref)
                if im_rects:
                    ir = im_rects[0]
                    disp_w_in = round(ir.width / 72.0, 2)
                    disp_h_in = round(ir.height / 72.0, 2)
                    outside_bounds = ir.x0 < 20 or ir.x1 > (rect.width - 20)
                else:
                    disp_w_in, disp_h_in, outside_bounds = 4.5, 3.0, False
                eff_dpi = round(px_w / disp_w_in, 1) if disp_w_in > 0 and px_w else 150.0
                stored_rel, _ = save_bytes(raw_bytes, extract_images_subdir, f"pdf_p{page_num+1}_img{im_i+1}.{ext}")
                images.append({
                    "filename": f"pdf_p{page_num+1}_img{im_i+1}.{ext}",
                    "stored_path": stored_rel,
                    "pixel_width": px_w,
                    "pixel_height": px_h,
                    "width_in": disp_w_in,
                    "height_in": disp_h_in,
                    "effective_dpi": eff_dpi,
                    "outside_bounds": outside_bounds,
                    "est_page": page_num + 1,
                })
            except Exception:
                pass

        # OCR fallback for scanned / image-only pages
        used_ocr_here = False
        if len(raw_page_text) < 25 and (page_imgs or page_num < 30):
            pix = page.get_pixmap(dpi=180)
            ocr_txt = _ocr_image_bytes(pix.tobytes("png"))
            if len(ocr_txt) > len(raw_page_text):
                raw_page_text = ocr_txt
                ocr_used = True
                used_ocr_here = True

        if not raw_page_text and not page_imgs:
            empty_pages += 1

        sections_meta.append({
            "index": page_num,
            "width_in": w_in,
            "height_in": h_in,
            "left_margin_in": left_m,
            "right_margin_in": right_m,
            "top_margin_in": top_m,
            "bottom_margin_in": bot_m,
            "has_footer": bool(re.search(r"(?:^|\n)\s*(?:\d+|[ivxlcdm]+)\s*$", raw_page_text, re.I)),
        })

        page_map.append({"page": page_num + 1, "char_count": len(raw_page_text), "ocr": used_ocr_here})

        # Extract paragraphs with font/size metadata
        if used_ocr_here or not text_blocks:
            for line in [ln.strip() for ln in raw_page_text.splitlines() if ln.strip()]:
                is_h = bool(re.match(r"^(?:CHAPTER\s+[IVX0-9]+|(?:\d+\.)+\d*\s+[A-Z])", line)) or line.upper() in {
                    "ABSTRACT", "ACKNOWLEDGEMENT", "CERTIFICATE", "TABLE OF CONTENTS", "REFERENCES"
                }
                p_obj = {
                    "index": p_idx,
                    "est_page": page_num + 1,
                    "text": line,
                    "style": "Heading" if is_h else "Normal",
                    "font": "OCR_Detected",
                    "size_pt": 14.0 if is_h else 12.0,
                    "bold": is_h,
                    "italic": False,
                    "align": "left",
                    "line_spacing": None,
                    "first_line_indent_cm": 0.0,
                    "is_heading": is_h,
                }
                paragraphs.append(p_obj)
                if is_h:
                    headings.append(p_obj)
                p_idx += 1
        else:
            for blk in text_blocks:
                lines = blk.get("lines", [])
                blk_lines_txt = []
                fonts = []
                sizes = []
                bold_flag = False
                italic_flag = False
                for ln in lines:
                    sp_txt = []
                    for sp in ln.get("spans", []):
                        t = sp.get("text", "")
                        if t.strip():
                            sp_txt.append(t)
                            fonts.append(sp.get("font", "Unknown"))
                            sizes.append(round(float(sp.get("size", 12.0)), 1))
                            flags = int(sp.get("flags", 0))
                            if flags & 16 or "bold" in sp.get("font", "").lower():
                                bold_flag = True
                            if flags & 2 or "italic" in sp.get("font", "").lower():
                                italic_flag = True
                    joined = "".join(sp_txt).strip()
                    if joined:
                        blk_lines_txt.append(joined)
                text = " ".join(blk_lines_txt).strip()
                if not text:
                    continue

                eff_font = fonts[0] if fonts else "Unknown"
                eff_size = sizes[0] if sizes else 12.0
                # Estimate line spacing if multiple lines
                ls = None
                if len(lines) >= 2:
                    y_diffs = [lines[k + 1]["bbox"][1] - lines[k]["bbox"][1] for k in range(len(lines) - 1)]
                    avg_dy = sum(y_diffs) / max(1, len(y_diffs))
                    if eff_size > 0:
                        ls = round(avg_dy / (eff_size * 1.15), 2)

                is_h = (
                    bool(re.match(r"^(?:CHAPTER\s+[IVX0-9]+|(?:\d+\.)+\d*\s+[A-Z])", text))
                    or (bold_flag and eff_size >= 13.0 and len(text) < 110)
                    or text.upper() in {
                        "ABSTRACT", "ACKNOWLEDGEMENT", "ACKNOWLEDGMENT", "CERTIFICATE",
                        "THESIS APPROVAL CERTIFICATE", "TABLE OF CONTENTS", "LIST OF FIGURES",
                        "LIST OF TABLES", "LIST OF ABBREVIATIONS", "REFERENCES", "BIBLIOGRAPHY",
                    }
                )
                p_obj = {
                    "index": p_idx,
                    "est_page": page_num + 1,
                    "text": text,
                    "style": "Heading" if is_h else "Normal",
                    "font": eff_font,
                    "size_pt": eff_size,
                    "bold": bold_flag,
                    "italic": italic_flag,
                    "align": "justify" if (blk["bbox"][2] - blk["bbox"][0]) > (rect.width * 0.62) and len(lines) >= 2 else "left",
                    "line_spacing": ls,
                    "first_line_indent_cm": 0.0,
                    "is_heading": is_h,
                }
                paragraphs.append(p_obj)
                if is_h:
                    headings.append(p_obj)
                    up = text.upper()
                    if "TABLE OF CONTENTS" in up:
                        in_toc = True
                        in_references = False
                    elif up.startswith("REFERENCES") or up == "BIBLIOGRAPHY":
                        in_references = True
                        in_toc = False
                    elif up.startswith("CHAPTER") or up.startswith("APPENDIX"):
                        in_toc = False
                        if up.startswith("APPENDIX"):
                            in_references = False
                if re.match(r"^(?:Figure|Fig\.?)\s+\d+", text, re.I):
                    captions.append({"type": "figure", "text": text, "index": p_idx, "est_page": page_num + 1, "bold": bold_flag, "size_pt": eff_size})
                elif re.match(r"^Table\s+\d+", text, re.I):
                    captions.append({"type": "table", "text": text, "index": p_idx, "est_page": page_num + 1, "bold": bold_flag, "size_pt": eff_size})
                if in_toc and not is_h and re.search(r"\d+\s*$", text):
                    toc_entries.append({"raw": text, "est_page": page_num + 1})
                if in_references and not is_h and len(text) > 18:
                    references.append(text)
                p_idx += 1

    total_pages = len(doc)
    doc.close()

    return {
        "extraction_method": "ocr" if ocr_used else "pymupdf",
        "ocr_used": ocr_used,
        "estimated_pages": max(1, total_pages),
        "sections_meta": sections_meta,
        "page_map": page_map,
        "paragraphs": paragraphs,
        "headings": headings,
        "tables": [],
        "images": images,
        "captions": captions,
        "toc_entries": toc_entries,
        "references": references,
        "empty_pages_detected": empty_pages,
        "overlapping_blocks": overlapping_blocks,
        "full_text": "\n".join(p["text"] for p in paragraphs),
    }
