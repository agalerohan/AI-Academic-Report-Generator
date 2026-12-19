import io
import re
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.storage import resolve_storage_path, save_bytes
from app.models.models import ExportRecord, ReportAnalysis, ReportReference, UploadedFile, User
from app.routers.reports import _get_owned_report
from app.services.pagination_engine import compile_indexed_docx_and_pdf
from app.services.pdf_renderer import render_analysis_summary_pdf
from app.services.validation_engine import validate_report

router = APIRouter(prefix="/exports", tags=["Validation, Indexing & DOCX/PDF Export"])


def _safe_slug(title: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", title or "academic_report").strip("_")
    return slug[:60] or "academic_report"


@router.post("/reports/{report_id}/reindex")
def recalculate_report_index(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Recalculate real rendered page numbers for TOC, LOF, LOT, and sections."""
    report = _get_owned_report(db, report_id, user)
    _, _, index_data, total_pages = compile_indexed_docx_and_pdf(db, report)
    return {"page_count": total_pages, "index_data": index_data}


@router.post("/reports/{report_id}/validate")
def run_report_validation(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Run complete 17-point college template validation engine (PASS / WARNING / FAIL)."""
    report = _get_owned_report(db, report_id, user)
    _, pdf_bytes, _, _ = compile_indexed_docx_and_pdf(db, report)
    result = validate_report(db, report, compiled_pdf_bytes=pdf_bytes)
    return result


@router.get("/reports/{report_id}/preview-pdf")
def preview_report_pdf(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Stream live rendered A4 PDF for the in-app page-oriented document preview."""
    report = _get_owned_report(db, report_id, user)
    _, pdf_bytes, _, _ = compile_indexed_docx_and_pdf(db, report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{_safe_slug(report.title)}_preview.pdf"'},
    )


@router.post("/reports/{report_id}/download/docx")
def export_docx(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    docx_bytes, pdf_bytes, _, total_pages = compile_indexed_docx_and_pdf(db, report)
    val = validate_report(db, report, compiled_pdf_bytes=pdf_bytes)
    filename = f"{_safe_slug(report.title)}.docx"
    rel_path, size = save_bytes(docx_bytes, f"reports/{report.id}/exports", filename)

    rec = ExportRecord(
        report_id=report.id,
        owner_id=user.id,
        export_type="docx",
        filename=filename,
        stored_path=rel_path,
        size_bytes=size,
        validation_status=val["overall_status"],
        page_count=total_pages,
    )
    db.add(rec)
    if val["overall_status"] in {"PASS", "WARNING"}:
        report.status = "completed"
    db.commit()

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Validation-Status": val["overall_status"],
            "X-Page-Count": str(total_pages),
        },
    )


@router.post("/reports/{report_id}/download/pdf")
def export_pdf(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    _, pdf_bytes, _, total_pages = compile_indexed_docx_and_pdf(db, report)
    val = validate_report(db, report, compiled_pdf_bytes=pdf_bytes)
    filename = f"{_safe_slug(report.title)}.pdf"
    rel_path, size = save_bytes(pdf_bytes, f"reports/{report.id}/exports", filename)

    rec = ExportRecord(
        report_id=report.id,
        owner_id=user.id,
        export_type="pdf",
        filename=filename,
        stored_path=rel_path,
        size_bytes=size,
        validation_status=val["overall_status"],
        page_count=total_pages,
    )
    db.add(rec)
    if val["overall_status"] in {"PASS", "WARNING"}:
        report.status = "completed"
    db.commit()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Validation-Status": val["overall_status"],
            "X-Page-Count": str(total_pages),
        },
    )


@router.post("/reports/{report_id}/download/analysis-pdf")
def export_analysis_pdf(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    analysis = (
        db.query(ReportAnalysis)
        .filter(ReportAnalysis.report_id == report.id)
        .order_by(ReportAnalysis.created_at.desc())
        .first()
    )
    if not analysis:
        raise HTTPException(status_code=404, detail="No document analysis available for this report")
    pdf_bytes = render_analysis_summary_pdf(report, analysis)
    filename = f"{_safe_slug(report.title)}_Analysis_Summary.pdf"
    rel_path, size = save_bytes(pdf_bytes, f"reports/{report.id}/exports", filename)
    db.add(
        ExportRecord(
            report_id=report.id,
            owner_id=user.id,
            export_type="analysis_pdf",
            filename=filename,
            stored_path=rel_path,
            size_bytes=size,
            validation_status="PASS",
            page_count=1,
        )
    )
    db.commit()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/reports/{report_id}/download/references")
def export_references_list(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    refs = db.query(ReportReference).filter(ReportReference.report_id == report.id).order_by(ReportReference.citation_key).all()
    style = (report.reference_style or "IEEE").upper()
    lines = [f"REFERENCES ({style} STYLE) — {report.title}", "=" * 72, ""]
    for r in refs:
        formatted = r.formatted_apa if style == "APA" else (r.formatted_custom if style == "CSMSS_CUSTOM" else r.formatted_ieee)
        lines.append(formatted)
        lines.append(f"    Status: {r.verification_status} | DOI: {r.doi or 'N/A'}")
        lines.append("")
    data = "\n".join(lines).encode("utf-8")
    filename = f"{_safe_slug(report.title)}_References.txt"
    rel_path, size = save_bytes(data, f"reports/{report.id}/exports", filename)
    db.add(
        ExportRecord(
            report_id=report.id,
            owner_id=user.id,
            export_type="references_bib",
            filename=filename,
            stored_path=rel_path,
            size_bytes=size,
            validation_status="PASS",
            page_count=1,
        )
    )
    db.commit()
    return Response(content=data, media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/reports/{report_id}/download/archive")
def export_complete_archive(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Download complete ZIP archive containing DOCX, PDF, Validation JSON, References, Analysis Summary, and preserved original."""
    import json

    report = _get_owned_report(db, report_id, user)
    docx_bytes, pdf_bytes, _, total_pages = compile_indexed_docx_and_pdf(db, report)
    val = validate_report(db, report, compiled_pdf_bytes=pdf_bytes)
    slug = _safe_slug(report.title)

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{slug}.docx", docx_bytes)
        zf.writestr(f"{slug}.pdf", pdf_bytes)
        zf.writestr("validation_summary.json", json.dumps(val, indent=2))

        refs = db.query(ReportReference).filter(ReportReference.report_id == report.id).order_by(ReportReference.citation_key).all()
        zf.writestr("references.txt", "\n\n".join(r.formatted_ieee for r in refs))

        analysis = db.query(ReportAnalysis).filter(ReportAnalysis.report_id == report.id).order_by(ReportAnalysis.created_at.desc()).first()
        if analysis:
            zf.writestr(f"{slug}_Analysis_Summary.pdf", render_analysis_summary_pdf(report, analysis))
            zf.writestr("corrections_performed.json", json.dumps({
                "correction_level": analysis.correction_level,
                "corrections_applied": analysis.corrections_applied_json,
                "changes": analysis.changes_json,
            }, indent=2))

        orig = db.query(UploadedFile).filter(UploadedFile.report_id == report.id, UploadedFile.is_preserved_original == True).first()
        if orig:
            orig_p = resolve_storage_path(orig.stored_path)
            if orig_p.exists():
                zf.writestr(f"original_preserved/{orig.original_filename}", orig_p.read_bytes())

    zip_bytes = zbuf.getvalue()
    filename = f"{slug}_Report_Archive.zip"
    rel_path, size = save_bytes(zip_bytes, f"reports/{report.id}/exports", filename)
    db.add(
        ExportRecord(
            report_id=report.id,
            owner_id=user.id,
            export_type="archive_zip",
            filename=filename,
            stored_path=rel_path,
            size_bytes=size,
            validation_status=val["overall_status"],
            page_count=total_pages,
        )
    )
    db.commit()
    return Response(content=zip_bytes, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/reports/{report_id}/download/source-code")
def export_sanitized_source_code_zip(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Download supplementary secret-redacted source code ZIP package for project files attached to this report."""
    from app.services.file_inspector import redact_secrets

    report = _get_owned_report(db, report_id, user)
    slug = _safe_slug(report.title)
    files = db.query(UploadedFile).filter(UploadedFile.report_id == report.id).all()

    zbuf = io.BytesIO()
    count = 0
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            summary = f.extracted_summary_json or {}
            for entry in summary.get("code_entries") or []:
                rel_p = str(entry.get("path") or entry.get("filename") or f"module_{count + 1}.txt").lstrip("/")
                code_txt = redact_secrets(str(entry.get("sanitized_code") or ""))
                if code_txt.strip():
                    zf.writestr(rel_p, code_txt)
                    count += 1
        # Also include Appendix I extracted code blocks if present
        for app_item in (report.appendices_json or []):
            if app_item.get("enabled") and app_item.get("content"):
                zf.writestr(f"Appendix_{app_item.get('code', 'I')}_Source_Code.md", redact_secrets(str(app_item["content"])))
                count += 1
        if count == 0:
            zf.writestr("README.txt", f"No source-code files were attached to report: {report.title}\n")

    zip_bytes = zbuf.getvalue()
    filename = f"{slug}_Source_Code_Package.zip"
    rel_path, size = save_bytes(zip_bytes, f"reports/{report.id}/exports", filename)
    db.add(
        ExportRecord(
            report_id=report.id,
            owner_id=user.id,
            export_type="source_code_zip",
            filename=filename,
            stored_path=rel_path,
            size_bytes=size,
            validation_status="PASS",
            page_count=1,
        )
    )
    db.commit()
    return Response(content=zip_bytes, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/records/{export_id}/download")
def redownload_export_record(export_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rec = db.query(ExportRecord).filter(ExportRecord.id == export_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Export record not found")
    if rec.owner_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied")
    abs_p = resolve_storage_path(rec.stored_path)
    if not abs_p.exists():
        raise HTTPException(status_code=404, detail="Exported file no longer exists on disk")
    return FileResponse(str(abs_p), filename=rec.filename)
