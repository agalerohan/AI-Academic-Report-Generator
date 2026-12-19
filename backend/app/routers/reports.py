import copy
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.jobs import create_job, submit_background_job
from app.core.security import get_current_user
from app.core.storage import delete_stored_file, save_upload_file
from app.models.models import (
    BackgroundJob,
    ExportRecord,
    Report,
    ReportAnalysis,
    ReportDiagram,
    ReportReference,
    ReportRevision,
    ReportSection,
    ReportStudent,
    SystemConfig,
    TemplateVersion,
    UploadedFile,
    User,
)
from app.schemas.schemas import (
    RegenerateSectionRequest,
    ReportCreate,
    ReportUpdate,
    SectionCreate,
    SectionUpdate,
    UnderstandingConfirm,
)
from app.services.file_inspector import inspect_uploaded_file
from app.services.report_generator import (
    create_revision_snapshot,
    generate_complete_report,
    generate_project_understanding,
    regenerate_single_section,
)

router = APIRouter(prefix="/reports", tags=["Reports & Mode A"])


def _get_owned_report(db: Session, report_id: str, user: User) -> Report:
    report = db.query(Report).filter(Report.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.owner_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied: you do not own this report")
    return report


def _serialize_report_summary(r: Report) -> dict[str, Any]:
    val = r.validation_result_json or {}
    return {
        "id": r.id,
        "title": r.title,
        "mode": r.mode,
        "status": r.status,
        "report_type": r.report_type,
        "domain": r.domain,
        "academic_year": r.academic_year,
        "page_count": r.page_count,
        "current_version_num": r.current_version_num,
        "validation_status": val.get("overall_status"),
        "template_version": r.template_version.version if r.template_version else "1.0.0",
        "student_count": len(r.students or []),
        "created_at": r.created_at,
        "updated_at": r.updated_at,
    }


def _serialize_report_detail(db: Session, r: Report) -> dict[str, Any]:
    latest_analysis = (
        db.query(ReportAnalysis)
        .filter(ReportAnalysis.report_id == r.id)
        .order_by(ReportAnalysis.created_at.desc())
        .first()
    )
    return {
        "id": r.id,
        "owner_id": r.owner_id,
        "template_version_id": r.template_version_id,
        "template_version": {
            "id": r.template_version.id,
            "name": r.template_version.name,
            "version": r.template_version.version,
            "config_json": r.template_version.config_json,
        } if r.template_version else None,
        "mode": r.mode,
        "status": r.status,
        "report_type": r.report_type,
        "title": r.title,
        "short_description": r.short_description,
        "domain": r.domain,
        "problem_statement": r.problem_statement,
        "objectives_json": r.objectives_json or [],
        "proposed_solution": r.proposed_solution,
        "academic_year": r.academic_year,
        "class_label": r.class_label,
        "reference_style": r.reference_style,
        "faculty_info_json": r.faculty_info_json or {},
        "generation_options_json": r.generation_options_json or {},
        "understanding_json": r.understanding_json or {},
        "understanding_confirmed": r.understanding_confirmed,
        "front_matter_json": r.front_matter_json or {},
        "appendices_json": r.appendices_json or [],
        "index_data_json": r.index_data_json or {},
        "validation_result_json": r.validation_result_json or {},
        "page_count": r.page_count,
        "current_version_num": r.current_version_num,
        "created_at": r.created_at,
        "updated_at": r.updated_at,
        "students": [
            {
                "id": st.id,
                "order_index": st.order_index,
                "salutation": st.salutation,
                "full_name": st.full_name,
                "prn_number": st.prn_number,
                "roll_number": st.roll_number,
                "department": st.department,
                "academic_year": st.academic_year,
                "division": st.division,
            }
            for st in (r.students or [])
        ],
        "sections": [
            {
                "id": s.id,
                "chapter_number": s.chapter_number,
                "chapter_roman": s.chapter_roman,
                "chapter_title": s.chapter_title,
                "section_number": s.section_number,
                "section_title": s.section_title,
                "level": s.level,
                "order_index": s.order_index,
                "content_markdown": s.content_markdown,
                "tables_json": s.tables_json or [],
                "equations_json": s.equations_json or [],
                "page_break_before": s.page_break_before,
                "rendered_page": s.rendered_page,
                "ai_generated": s.ai_generated,
                "updated_at": s.updated_at,
            }
            for s in (r.sections or [])
        ],
        "diagrams": [
            {
                "id": d.id,
                "chapter_number": d.chapter_number,
                "section_number": d.section_number,
                "figure_number": d.figure_number,
                "diagram_type": d.diagram_type,
                "title": d.title,
                "caption": d.caption,
                "mermaid_code": d.mermaid_code,
                "spec_json": d.spec_json or {},
                "svg_content": d.svg_content,
                "image_url": f"/api/v1/diagrams/{d.id}/image" if d.image_storage_path else "",
                "width_in": d.width_in,
                "rendered_page": d.rendered_page,
                "order_index": d.order_index,
            }
            for d in (r.diagrams or [])
        ],
        "references": [
            {
                "id": ref.id,
                "citation_key": ref.citation_key,
                "authors": ref.authors,
                "title": ref.title,
                "venue": ref.venue,
                "publisher": ref.publisher,
                "year": ref.year,
                "volume": ref.volume,
                "issue": ref.issue,
                "pages": ref.pages,
                "doi": ref.doi,
                "url": ref.url,
                "source_db": ref.source_db,
                "verification_status": ref.verification_status,
                "verification_notes": ref.verification_notes,
                "formatted_ieee": ref.formatted_ieee,
                "formatted_apa": ref.formatted_apa,
                "formatted_custom": ref.formatted_custom,
            }
            for ref in (r.references or [])
        ],
        "uploaded_files": [
            {
                "id": f.id,
                "category": f.category,
                "original_filename": f.original_filename,
                "mime_type": f.mime_type,
                "size_bytes": f.size_bytes,
                "is_preserved_original": f.is_preserved_original,
                "extracted_summary_json": f.extracted_summary_json or {},
                "created_at": f.created_at,
            }
            for f in (r.uploaded_files or [])
        ],
        "latest_analysis": {
            "id": latest_analysis.id,
            "extraction_method": latest_analysis.extraction_method,
            "ocr_used": latest_analysis.ocr_used,
            "scores_json": latest_analysis.scores_json,
            "findings_json": latest_analysis.findings_json,
            "correction_level": latest_analysis.correction_level,
            "changes_json": latest_analysis.changes_json,
            "corrections_applied_json": latest_analysis.corrections_applied_json,
            "created_at": latest_analysis.created_at,
        } if latest_analysis else None,
        "exports": [
            {
                "id": e.id,
                "export_type": e.export_type,
                "filename": e.filename,
                "size_bytes": e.size_bytes,
                "validation_status": e.validation_status,
                "page_count": e.page_count,
                "created_at": e.created_at,
            }
            for e in (r.exports or [])[:20]
        ],
    }


@router.get("/dashboard/overview")
def dashboard_overview(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    reports = (
        db.query(Report)
        .filter(Report.owner_id == user.id)
        .order_by(Report.updated_at.desc())
        .all()
    )
    summaries = [_serialize_report_summary(r) for r in reports]
    drafts = [s for s in summaries if s["status"] in {"draft", "understanding_ready", "analyzing", "analyzed", "editing"}]
    completed = [s for s in summaries if s["status"] in {"validated", "completed"}]

    jobs = (
        db.query(BackgroundJob)
        .filter(BackgroundJob.owner_id == user.id)
        .order_by(BackgroundJob.created_at.desc())
        .limit(20)
        .all()
    )
    exports = (
        db.query(ExportRecord)
        .filter(ExportRecord.owner_id == user.id)
        .order_by(ExportRecord.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "counts": {
            "total_reports": len(summaries),
            "draft_reports": len(drafts),
            "completed_reports": len(completed),
            "total_downloads": len(exports),
        },
        "recent_projects": summaries[:8],
        "my_reports": summaries,
        "draft_reports": drafts,
        "completed_reports": completed,
        "processing_history": [
            {
                "id": j.id,
                "report_id": j.report_id,
                "job_type": j.job_type,
                "status": j.status,
                "progress_pct": j.progress_pct,
                "current_step": j.current_step,
                "error_message": j.error_message,
                "created_at": j.created_at,
                "finished_at": j.finished_at,
            }
            for j in jobs
        ],
        "download_history": [
            {
                "id": e.id,
                "report_id": e.report_id,
                "export_type": e.export_type,
                "filename": e.filename,
                "size_bytes": e.size_bytes,
                "validation_status": e.validation_status,
                "page_count": e.page_count,
                "created_at": e.created_at,
            }
            for e in exports
        ],
    }


@router.get("")
def list_my_reports(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    reports = db.query(Report).filter(Report.owner_id == user.id).order_by(Report.updated_at.desc()).all()
    return [_serialize_report_summary(r) for r in reports]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_report(payload: ReportCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tpl = None
    if payload.template_version_id:
        tpl = db.query(TemplateVersion).filter(TemplateVersion.id == payload.template_version_id).first()
    if not tpl:
        tpl = db.query(TemplateVersion).filter(TemplateVersion.is_default == True, TemplateVersion.status == "approved").first()
    if not tpl:
        tpl = db.query(TemplateVersion).first()
    if not tpl:
        raise HTTPException(status_code=500, detail="No approved college template found")

    inst_cfg = db.query(SystemConfig).filter(SystemConfig.key == "institution_defaults").first()
    inst = (inst_cfg.value_json if inst_cfg else None) or tpl.config_json.get("institution", {})

    fac_in = payload.faculty_info.model_dump() if payload.faculty_info else {}
    faculty_merged = {
        "guide_name": fac_in.get("guide_name") or "",
        "coordinator_name": fac_in.get("coordinator_name") or inst.get("default_coordinator_name", "Dr. V. S. Karwande"),
        "hod_name": fac_in.get("hod_name") or inst.get("default_hod_name", "Dr. S. R. Zanwar"),
        "principal_name": fac_in.get("principal_name") or inst.get("default_principal_name", "Dr. G. B. Dongre"),
        "college_name": fac_in.get("college_name") or inst.get("college_name", "CSMSS Chh. Shahu College of Engineering, Kanchanwadi, Chhatrapati Sambhajinagar"),
        "college_short_name": fac_in.get("college_short_name") or inst.get("college_short_name", "CSMSS's Chh. Shahu College of Engineering, Chhatrapati Sambhajinagar"),
        "university_name": fac_in.get("university_name") or inst.get("university_name", "Dr. Babasaheb Ambedkar Technological University, Lonere"),
        "department_name": fac_in.get("department_name") or inst.get("department_name", "Department of Artificial Intelligence and Data Science"),
        "place": fac_in.get("place") or inst.get("default_place", "Chhatrapati Sambhajinagar"),
    }

    default_gen_opts = {
        "report_length": "detailed",
        "min_pages": 40 if payload.report_type in {"btech_mini_project", "btech_major_project", "mtech_dissertation"} else 15,
        "target_pages": 50,
        "technical_detail": "detailed",
        "enable_diagrams": True,
        "enable_research": True,
        "verify_citations": True,
        "include_source_code_appendix": True,
        "selected_source_files": [],
        "include_separate_title_page": True,
    }
    if payload.generation_options:
        default_gen_opts.update(payload.generation_options.model_dump())

    report = Report(
        owner_id=user.id,
        template_version_id=tpl.id,
        mode="create",
        status="draft",
        report_type=payload.report_type,
        title=payload.title.strip(),
        short_description=payload.short_description.strip(),
        domain=payload.domain.strip(),
        problem_statement=payload.problem_statement.strip(),
        objectives_json=[o.strip() for o in payload.objectives_json if o.strip()],
        proposed_solution=payload.proposed_solution.strip(),
        academic_year=payload.academic_year.strip() or inst.get("default_academic_year", "2026 – 2027"),
        class_label=payload.class_label.strip() or inst.get("default_class_label", "T.Y. (Artificial Intelligence and Data Science)"),
        reference_style=payload.reference_style.upper(),
        faculty_info_json=faculty_merged,
        generation_options_json=default_gen_opts,
        appendices_json=[
            {"code": a["code"], "title": a["title"], "enabled": False, "content": ""}
            for a in tpl.config_json.get("back_matter", {}).get("appendices", [])
        ],
    )
    db.add(report)
    db.flush()

    students_in = payload.students or []
    if not students_in and user.full_name:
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
    else:
        for idx, st in enumerate(students_in):
            db.add(
                ReportStudent(
                    report_id=report.id,
                    order_index=idx,
                    salutation=st.salutation or "Mr.",
                    full_name=st.full_name.strip(),
                    prn_number=st.prn_number.strip(),
                    roll_number=st.roll_number.strip(),
                    department=st.department.strip() or inst.get("department_name", ""),
                    academic_year=st.academic_year.strip() or report.academic_year,
                    division=st.division.strip(),
                )
            )
    db.commit()
    db.refresh(report)
    return _serialize_report_detail(db, report)


@router.get("/{report_id}")
def get_report(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    return _serialize_report_detail(db, report)


@router.put("/{report_id}")
def update_report(report_id: str, payload: ReportUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    for f in (
        "title", "short_description", "domain", "problem_statement", "objectives_json",
        "proposed_solution", "report_type", "academic_year", "class_label", "reference_style",
        "faculty_info_json", "generation_options_json", "front_matter_json", "appendices_json",
    ):
        val = getattr(payload, f)
        if val is not None:
            setattr(report, f, val)

    if payload.students is not None:
        db.query(ReportStudent).filter(ReportStudent.report_id == report.id).delete()
        for idx, st in enumerate(payload.students):
            db.add(
                ReportStudent(
                    report_id=report.id,
                    order_index=idx,
                    salutation=st.salutation or "Mr.",
                    full_name=st.full_name.strip(),
                    prn_number=st.prn_number.strip(),
                    roll_number=st.roll_number.strip(),
                    department=st.department.strip(),
                    academic_year=st.academic_year.strip() or report.academic_year,
                    division=st.division.strip(),
                )
            )
    db.commit()
    db.refresh(report)
    return _serialize_report_detail(db, report)


@router.delete("/{report_id}")
def delete_report(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    for f in report.uploaded_files:
        delete_stored_file(f.stored_path)
    for d in report.diagrams:
        if d.image_storage_path:
            delete_stored_file(d.image_storage_path)
    for e in report.exports:
        delete_stored_file(e.stored_path)
    db.delete(report)
    db.commit()
    return {"message": "Report deleted successfully"}


@router.post("/{report_id}/upgrade-template")
def upgrade_report_template(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Explicit opt-in upgrade to latest approved college template version (Section 13)."""
    report = _get_owned_report(db, report_id, user)
    latest = db.query(TemplateVersion).filter(TemplateVersion.is_default == True, TemplateVersion.status == "approved").first()
    if not latest:
        raise HTTPException(status_code=404, detail="No approved default template found")
    report.template_version_id = latest.id
    db.commit()
    return {"message": f"Report updated to template version {latest.version}", "template_version_id": latest.id}


# --- Supporting Files (Mode A Step 4) ---

@router.post("/{report_id}/files")
async def upload_supporting_file(
    report_id: str,
    category: str = Form("other"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    report = _get_owned_report(db, report_id, user)
    safe_name, rel_path, mime, size, sha = await save_upload_file(file, f"reports/{report.id}/supporting", category=category)
    summary = inspect_uploaded_file(rel_path, safe_name, category)

    rec = UploadedFile(
        report_id=report.id,
        owner_id=user.id,
        category=category,
        original_filename=safe_name,
        stored_path=rel_path,
        mime_type=mime,
        size_bytes=size,
        sha256_hash=sha,
        is_preserved_original=False,
        extracted_summary_json=summary,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "category": rec.category,
        "original_filename": rec.original_filename,
        "size_bytes": rec.size_bytes,
        "extracted_summary_json": rec.extracted_summary_json,
    }


@router.delete("/{report_id}/files/{file_id}")
def delete_supporting_file(report_id: str, file_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    f = db.query(UploadedFile).filter(UploadedFile.id == file_id, UploadedFile.report_id == report.id).first()
    if not f:
        raise HTTPException(status_code=404, detail="File not found")
    if f.is_preserved_original:
        raise HTTPException(status_code=400, detail="Preserved original Mode B report file cannot be deleted directly")
    delete_stored_file(f.stored_path)
    db.delete(f)
    db.commit()
    return {"message": "File removed"}


# --- Mode A Step 5: Structured Project Understanding ---

@router.post("/{report_id}/understanding")
def create_or_refresh_understanding(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    understanding = generate_project_understanding(db, report)
    report.understanding_json = understanding
    report.understanding_confirmed = False
    report.status = "understanding_ready"
    db.commit()
    return {"understanding_json": understanding, "confirmed": False}


@router.put("/{report_id}/understanding")
def confirm_understanding(
    report_id: str,
    payload: UnderstandingConfirm,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    report = _get_owned_report(db, report_id, user)
    report.understanding_json = payload.understanding_json
    report.understanding_confirmed = payload.confirmed
    report.status = "understanding_ready"
    db.commit()
    return {"understanding_json": report.understanding_json, "confirmed": report.understanding_confirmed}


# --- Mode A Step 6: Complete Report Generation ---

@router.post("/{report_id}/generate")
def trigger_report_generation(
    report_id: str,
    sync: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    report = _get_owned_report(db, report_id, user)
    if sync:
        res = generate_complete_report(db, report)
        return {"status": "completed", "result": res, "report": _serialize_report_detail(db, report)}

    job = create_job(db, user.id, "generate_report", report_id=report.id, initial_step="Queued for AI chapter generation")

    def _run_gen(jid: str, progress_cb):
        s = SessionLocal()
        try:
            rep = s.query(Report).filter(Report.id == report_id).first()
            return generate_complete_report(s, rep, progress_cb=progress_cb)
        finally:
            s.close()

    submit_background_job(job.id, _run_gen, module_name="report_generator")
    return {"job_id": job.id, "status": job.status}


# --- Mode A Step 7 & Document Editor: Sections & Revisions ---

@router.post("/{report_id}/sections", status_code=status.HTTP_201_CREATED)
def add_report_section(report_id: str, payload: SectionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    existing = db.query(ReportSection).filter(ReportSection.report_id == report.id, ReportSection.chapter_number == payload.chapter_number).order_by(ReportSection.order_index.desc()).first()
    ch_roman = existing.chapter_roman if existing else str(payload.chapter_number)
    ch_title = existing.chapter_title if existing else f"CHAPTER {payload.chapter_number}"
    next_order = (existing.order_index + 1) if existing else (db.query(ReportSection).filter(ReportSection.report_id == report.id).count())

    sec = ReportSection(
        report_id=report.id,
        chapter_number=payload.chapter_number,
        chapter_roman=ch_roman,
        chapter_title=ch_title,
        section_number=payload.section_number.strip(),
        section_title=payload.section_title.strip(),
        level=payload.level,
        order_index=next_order,
        content_markdown=payload.content_markdown,
        tables_json=payload.tables_json,
        equations_json=payload.equations_json,
        page_break_before=payload.page_break_before,
        ai_generated=False,
    )
    db.add(sec)
    db.commit()
    db.refresh(sec)
    create_revision_snapshot(db, report, f"Added section {sec.section_number} {sec.section_title}", user.id)
    return {"id": sec.id, "section_number": sec.section_number, "section_title": sec.section_title}


@router.put("/{report_id}/sections/{section_id}")
def edit_report_section(
    report_id: str,
    section_id: str,
    payload: SectionUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    report = _get_owned_report(db, report_id, user)
    sec = db.query(ReportSection).filter(ReportSection.id == section_id, ReportSection.report_id == report.id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")
    for f in ("section_title", "content_markdown", "tables_json", "equations_json", "page_break_before"):
        val = getattr(payload, f)
        if val is not None:
            setattr(sec, f, val)
    db.commit()
    db.refresh(sec)
    create_revision_snapshot(db, report, f"Edited Section {sec.section_number} {sec.section_title}", user.id)
    return {"id": sec.id, "updated_at": sec.updated_at}


@router.delete("/{report_id}/sections/{section_id}")
def delete_report_section(report_id: str, section_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    sec = db.query(ReportSection).filter(ReportSection.id == section_id, ReportSection.report_id == report.id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")
    title = f"{sec.section_number} {sec.section_title}"
    db.delete(sec)
    db.commit()
    create_revision_snapshot(db, report, f"Deleted section {title}", user.id)
    return {"message": f"Deleted {title}"}


@router.post("/{report_id}/sections/{section_id}/regenerate")
def regenerate_section(
    report_id: str,
    section_id: str,
    payload: RegenerateSectionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Regenerate a single section without affecting any other chapter/section."""
    report = _get_owned_report(db, report_id, user)
    sec = db.query(ReportSection).filter(ReportSection.id == section_id, ReportSection.report_id == report.id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")
    updated = regenerate_single_section(db, report, sec, instructions=payload.instructions, preserve_tables=payload.preserve_tables)
    return {
        "id": updated.id,
        "section_number": updated.section_number,
        "section_title": updated.section_title,
        "content_markdown": updated.content_markdown,
        "tables_json": updated.tables_json,
        "equations_json": updated.equations_json,
    }


@router.post("/{report_id}/chapters/{chapter_number}/regenerate")
def regenerate_chapter(
    report_id: str,
    chapter_number: int,
    payload: RegenerateSectionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Regenerate an entire single chapter without affecting remaining chapters."""
    report = _get_owned_report(db, report_id, user)
    secs = (
        db.query(ReportSection)
        .filter(ReportSection.report_id == report.id, ReportSection.chapter_number == chapter_number)
        .order_by(ReportSection.order_index)
        .all()
    )
    if not secs:
        raise HTTPException(status_code=404, detail="Chapter not found")
    for sec in secs:
        regenerate_single_section(db, report, sec, instructions=payload.instructions, preserve_tables=payload.preserve_tables)
    return {"message": f"Chapter {chapter_number} regenerated ({len(secs)} sections)"}


@router.get("/{report_id}/revisions")
def list_revisions(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    revs = db.query(ReportRevision).filter(ReportRevision.report_id == report.id).order_by(ReportRevision.version_num.desc()).limit(30).all()
    return [
        {"id": rv.id, "version_num": rv.version_num, "summary": rv.summary, "created_at": rv.created_at}
        for rv in revs
    ]


@router.post("/{report_id}/revisions/{revision_id}/restore")
def restore_revision(report_id: str, revision_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    report = _get_owned_report(db, report_id, user)
    rev = db.query(ReportRevision).filter(ReportRevision.id == revision_id, ReportRevision.report_id == report.id).first()
    if not rev:
        raise HTTPException(status_code=404, detail="Revision not found")
    snap = rev.snapshot_json or {}
    report.title = snap.get("title", report.title)
    report.front_matter_json = copy.deepcopy(snap.get("front_matter_json", report.front_matter_json))
    report.appendices_json = copy.deepcopy(snap.get("appendices_json", report.appendices_json))

    db.query(ReportSection).filter(ReportSection.report_id == report.id).delete()
    for s in snap.get("sections", []):
        db.add(
            ReportSection(
                report_id=report.id,
                chapter_number=s["chapter_number"],
                chapter_roman=s["chapter_roman"],
                chapter_title=s["chapter_title"],
                section_number=s["section_number"],
                section_title=s["section_title"],
                level=s.get("level", 2),
                order_index=s.get("order_index", 0),
                content_markdown=s.get("content_markdown", ""),
                tables_json=s.get("tables_json", []),
                equations_json=s.get("equations_json", []),
                page_break_before=s.get("page_break_before", False),
            )
        )
    db.commit()
    create_revision_snapshot(db, report, f"Restored revision v{rev.version_num}", user.id)
    return {"message": f"Restored revision v{rev.version_num}"}


@router.get("/{report_id}/source-files")
def list_report_source_files(report_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """List secret-redacted source code files discovered from uploaded ZIPs/scripts for Appendix I selection."""
    report = _get_owned_report(db, report_id, user)
    items = []
    seen = set()
    for uf in (report.uploaded_files or []):
        summary = uf.extracted_summary_json or {}
        for ce in summary.get("code_entries") or []:
            path = str(ce.get("path") or ce.get("filename") or "")
            if not path or path in seen:
                continue
            seen.add(path)
            items.append({
                "path": path,
                "filename": ce.get("filename") or path,
                "language": ce.get("language") or "Code",
                "lines": ce.get("lines") or 0,
                "purpose": ce.get("purpose") or "",
                "functions": ce.get("functions") or [],
                "classes": ce.get("classes") or [],
            })
    return {"files": items, "selected": (report.generation_options_json or {}).get("selected_source_files", [])}
