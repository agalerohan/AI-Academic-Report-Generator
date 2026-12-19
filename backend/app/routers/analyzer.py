from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.jobs import create_job, submit_background_job
from app.core.security import get_current_user
from app.core.storage import resolve_storage_path, save_upload_file
from app.models.models import (
    Report,
    ReportAnalysis,
    ReportStudent,
    SystemConfig,
    TemplateVersion,
    UploadedFile,
    User,
)
from app.routers.reports import _get_owned_report, _serialize_report_detail
from app.schemas.schemas import ChangeDecisionRequest, CorrectionRequest
from app.services.correction_engine import apply_change_decisions, run_automatic_correction
from app.services.document_analyzer import analyze_extracted_document
from app.services.docx_extractor import extract_docx_document
from app.services.pdf_extractor import extract_pdf_document

router = APIRouter(prefix="/analyzer", tags=["Mode B — Existing Report Analysis & Correction"])


def _extract_and_analyze(db: Session, report: Report, file_rec: UploadedFile, progress_cb=None) -> ReportAnalysis:
    def step(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    ext = Path(file_rec.original_filename).suffix.lower()
    img_subdir = f"reports/{report.id}/extracted_images"

    step(25, f"Extracting content, structure, and formatting from {file_rec.original_filename}...")
    if ext == ".docx":
        extracted = extract_docx_document(file_rec.stored_path, img_subdir)
    elif ext == ".pdf":
        extracted = extract_pdf_document(file_rec.stored_path, img_subdir)
    else:
        raise ValueError(f"Unsupported report format: {ext}")

    step(65, "Analyzing compliance against approved college template...")
    tpl_cfg = report.template_version.config_json
    analysis_out = analyze_extracted_document(extracted, tpl_cfg)

    step(90, "Saving compliance scores and structured findings...")
    analysis = ReportAnalysis(
        report_id=report.id,
        source_file_id=file_rec.id,
        extraction_method=extracted.get("extraction_method", "python_docx"),
        ocr_used=bool(extracted.get("ocr_used", False)),
        extracted_structure_json=extracted,
        scores_json=analysis_out["scores"],
        findings_json=analysis_out["findings"],
        correction_level="formatting_and_structure",
        changes_json=[],
        corrections_applied_json=[],
    )
    db.add(analysis)
    report.status = "analyzed"
    report.page_count = int(extracted.get("estimated_pages", 1))
    db.commit()
    db.refresh(analysis)
    step(100, "Document analysis complete")
    return analysis


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_existing_report(
    file: UploadFile = File(...),
    title: str = Form(""),
    report_type: str = Form("btech_mini_project"),
    guide_name: str = Form(""),
    sync: bool = Form(True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Mode B Steps 1–4: Upload an existing DOCX or PDF (including scanned image PDFs via OCR),
    preserve the original untouched, extract full structure/formatting, and compute real
    compliance scores and itemized findings.
    """
    tpl = db.query(TemplateVersion).filter(TemplateVersion.is_default == True, TemplateVersion.status == "approved").first()
    if not tpl:
        tpl = db.query(TemplateVersion).first()
    if not tpl:
        raise HTTPException(status_code=500, detail="No approved college template configured")

    inst_cfg = db.query(SystemConfig).filter(SystemConfig.key == "institution_defaults").first()
    inst = (inst_cfg.value_json if inst_cfg else None) or tpl.config_json.get("institution", {})

    inferred_title = title.strip() or Path(file.filename or "Uploaded Project Report").stem.replace("_", " ").strip()

    report = Report(
        owner_id=user.id,
        template_version_id=tpl.id,
        mode="improve",
        status="analyzing",
        report_type=report_type,
        title=inferred_title,
        academic_year=user.academic_year or inst.get("default_academic_year", "2026 – 2027"),
        class_label=inst.get("default_class_label", "T.Y. (Artificial Intelligence and Data Science)"),
        reference_style="IEEE",
        faculty_info_json={
            "guide_name": guide_name.strip(),
            "coordinator_name": inst.get("default_coordinator_name", "Dr. V. S. Karwande"),
            "hod_name": inst.get("default_hod_name", "Dr. S. R. Zanwar"),
            "principal_name": inst.get("default_principal_name", "Dr. G. B. Dongre"),
            "college_name": inst.get("college_name", ""),
            "college_short_name": inst.get("college_short_name", ""),
            "university_name": inst.get("university_name", ""),
            "department_name": inst.get("department_name", ""),
            "place": inst.get("default_place", "Chhatrapati Sambhajinagar"),
        },
        appendices_json=[
            {"code": a["code"], "title": a["title"], "enabled": False, "content": ""}
            for a in tpl.config_json.get("back_matter", {}).get("appendices", [])
        ],
    )
    db.add(report)
    db.flush()

    db.add(
        ReportStudent(
            report_id=report.id,
            order_index=0,
            salutation="Mr.",
            full_name=user.full_name,
            prn_number=user.prn_number or "",
            roll_number=user.roll_number or "",
            department=user.department or inst.get("department_name", ""),
            academic_year=report.academic_year,
        )
    )

    # Save & preserve original untouched
    safe_name, rel_path, mime, size, sha = await save_upload_file(file, f"reports/{report.id}/original", category="existing_report")
    file_rec = UploadedFile(
        report_id=report.id,
        owner_id=user.id,
        category="existing_report",
        original_filename=safe_name,
        stored_path=rel_path,
        mime_type=mime,
        size_bytes=size,
        sha256_hash=sha,
        is_preserved_original=True,
        extracted_summary_json={"preserved": True},
    )
    db.add(file_rec)
    db.commit()
    db.refresh(report)
    db.refresh(file_rec)

    if sync:
        analysis = _extract_and_analyze(db, report, file_rec)
        return {
            "report_id": report.id,
            "analysis_id": analysis.id,
            "status": "analyzed",
            "report": _serialize_report_detail(db, report),
        }

    job = create_job(db, user.id, "analyze_document", report_id=report.id, initial_step="Queued for document analysis")
    rep_id, fid = report.id, file_rec.id

    def _run_bg(jid: str, progress_cb):
        s = SessionLocal()
        try:
            r_obj = s.query(Report).filter(Report.id == rep_id).first()
            f_obj = s.query(UploadedFile).filter(UploadedFile.id == fid).first()
            an = _extract_and_analyze(s, r_obj, f_obj, progress_cb=progress_cb)
            return {"analysis_id": an.id, "scores": an.scores_json}
        finally:
            s.close()

    submit_background_job(job.id, _run_bg, module_name="document_analyzer")
    return {"report_id": report.id, "job_id": job.id, "status": "analyzing"}


@router.get("/{report_id}/analysis")
def get_report_analysis(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    analysis = (
        db.query(ReportAnalysis)
        .filter(ReportAnalysis.report_id == report.id)
        .order_by(ReportAnalysis.created_at.desc())
        .first()
    )
    if not analysis:
        raise HTTPException(status_code=404, detail="No document analysis found for this report")
    ext = analysis.extracted_structure_json or {}
    return {
        "id": analysis.id,
        "report_id": report.id,
        "extraction_method": analysis.extraction_method,
        "ocr_used": analysis.ocr_used,
        "scores": analysis.scores_json,
        "findings": analysis.findings_json,
        "correction_level": analysis.correction_level,
        "changes": analysis.changes_json,
        "corrections_applied": analysis.corrections_applied_json,
        "stats": {
            "estimated_pages": ext.get("estimated_pages", 1),
            "paragraph_count": len(ext.get("paragraphs") or []),
            "heading_count": len(ext.get("headings") or []),
            "table_count": len(ext.get("tables") or []),
            "image_count": len(ext.get("images") or []),
            "reference_count": len(ext.get("references") or []),
            "word_count": len((ext.get("full_text") or "").split()),
        },
        "original_text_preview": (ext.get("full_text") or "")[:6000],
        "created_at": analysis.created_at,
    }


@router.post("/{report_id}/correct")
def apply_corrections(
    report_id: str,
    payload: CorrectionRequest,
    sync: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mode B Step 5 & Step 6: Run automatic correction at chosen level."""
    report = _get_owned_report(db, report_id, user)
    if payload.correction_level not in {"formatting_only", "formatting_and_structure", "complete"}:
        raise HTTPException(status_code=400, detail="Invalid correction_level. Choose formatting_only, formatting_and_structure, or complete.")
    analysis = (
        db.query(ReportAnalysis)
        .filter(ReportAnalysis.report_id == report.id)
        .order_by(ReportAnalysis.created_at.desc())
        .first()
    )
    if not analysis:
        raise HTTPException(status_code=404, detail="Run document analysis before applying corrections")

    if sync:
        res = run_automatic_correction(
            db,
            report,
            analysis,
            correction_level=payload.correction_level,
            preserve_original_content=payload.preserve_original_content,
        )
        return {"status": "completed", **res, "changes": analysis.changes_json}

    job = create_job(db, user.id, "apply_corrections", report_id=report.id, initial_step="Applying automatic corrections")
    an_id = analysis.id

    def _run_bg(jid: str, progress_cb):
        s = SessionLocal()
        try:
            r_obj = s.query(Report).filter(Report.id == report_id).first()
            a_obj = s.query(ReportAnalysis).filter(ReportAnalysis.id == an_id).first()
            return run_automatic_correction(
                s,
                r_obj,
                a_obj,
                correction_level=payload.correction_level,
                preserve_original_content=payload.preserve_original_content,
                progress_cb=progress_cb,
            )
        finally:
            s.close()

    submit_background_job(job.id, _run_bg, module_name="correction_engine")
    return {"job_id": job.id, "status": job.status}


@router.post("/{report_id}/changes/decide")
def decide_content_changes(
    report_id: str,
    payload: ChangeDecisionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Mode B Step 7: Approve or reject individual AI modifications (retains original text if rejected)."""
    report = _get_owned_report(db, report_id, user)
    analysis = (
        db.query(ReportAnalysis)
        .filter(ReportAnalysis.report_id == report.id)
        .order_by(ReportAnalysis.created_at.desc())
        .first()
    )
    if not analysis:
        raise HTTPException(status_code=404, detail="No analysis found")
    return apply_change_decisions(db, report, analysis, payload.decisions)


@router.get("/{report_id}/original-file")
def download_preserved_original(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Download the untouched original uploaded report."""
    report = _get_owned_report(db, report_id, user)
    orig = (
        db.query(UploadedFile)
        .filter(UploadedFile.report_id == report.id, UploadedFile.is_preserved_original == True)
        .first()
    )
    if not orig:
        raise HTTPException(status_code=404, detail="Preserved original file not found")
    abs_path = resolve_storage_path(orig.stored_path)
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Original file missing on storage")
    return FileResponse(str(abs_path), filename=orig.original_filename, media_type=orig.mime_type)
