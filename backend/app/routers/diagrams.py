from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.storage import delete_stored_file, resolve_storage_path, save_upload_file
from app.models.models import Report, ReportDiagram, User
from app.routers.reports import _get_owned_report
from app.schemas.schemas import DiagramCreateRequest, DiagramUpdateRequest
from app.services.diagram_service import (
    DIAGRAM_TYPES,
    build_diagram_spec_and_mermaid,
    render_diagram_to_png_and_svg,
)

router = APIRouter(prefix="/diagrams", tags=["Automatic Diagram & Visual Engine"])


def _renumber_chapter_figures(db: Session, report_id: str):
    diags = (
        db.query(ReportDiagram)
        .filter(ReportDiagram.report_id == report_id)
        .order_by(ReportDiagram.chapter_number, ReportDiagram.order_index, ReportDiagram.created_at)
        .all()
    )
    counters: dict[int, int] = {}
    for idx, d in enumerate(diags):
        ch = d.chapter_number
        counters[ch] = counters.get(ch, 0) + 1
        fig_num = f"{ch}.{counters[ch]}"
        d.figure_number = fig_num
        d.order_index = idx
        if not d.caption or d.caption.startswith("Figure "):
            # keep user's title text cleanly while updating number
            clean_title = d.title.strip()
            d.caption = f"Figure {fig_num}: {clean_title}"
    db.commit()


@router.get("/types")
def list_diagram_types():
    return {"types": [{"id": k, "label": v} for k, v in DIAGRAM_TYPES.items()]}


@router.post("/reports/{report_id}", status_code=status.HTTP_201_CREATED)
def generate_diagram(
    report_id: str,
    payload: DiagramCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    report = _get_owned_report(db, report_id, user)
    u = report.understanding_json or {}
    modules = u.get("modules") or []
    techs = u.get("technologies") or []
    algos = [a["name"] if isinstance(a, dict) else str(a) for a in (u.get("algorithms") or [])]
    ds_info = u.get("dataset_info") or {}

    if payload.spec_json:
        spec = payload.spec_json
        mermaid_code = payload.mermaid_code or ""
    else:
        spec, auto_mermaid = build_diagram_spec_and_mermaid(
            diagram_type=payload.diagram_type,
            title=payload.title,
            project_title=report.title,
            modules=modules,
            technologies=techs,
            algorithms=algos,
            dataset_info=ds_info,
            prompt_notes=payload.prompt_notes,
        )
        mermaid_code = payload.mermaid_code or auto_mermaid

    existing_in_ch = db.query(ReportDiagram).filter(ReportDiagram.report_id == report.id, ReportDiagram.chapter_number == payload.chapter_number).count()
    fig_num = f"{payload.chapter_number}.{existing_in_ch + 1}"
    png_path, svg_str = render_diagram_to_png_and_svg(spec, f"reports/{report.id}/diagrams", f"fig_{fig_num.replace('.', '_')}")

    diag = ReportDiagram(
        report_id=report.id,
        chapter_number=payload.chapter_number,
        section_number=payload.section_number,
        figure_number=fig_num,
        diagram_type=payload.diagram_type,
        title=payload.title.strip(),
        caption=payload.caption or f"Figure {fig_num}: {payload.title.strip()}",
        mermaid_code=mermaid_code,
        spec_json=spec,
        svg_content=svg_str,
        image_storage_path=png_path,
        width_in=payload.width_in,
        order_index=db.query(ReportDiagram).filter(ReportDiagram.report_id == report.id).count(),
    )
    db.add(diag)
    db.commit()
    _renumber_chapter_figures(db, report.id)
    db.refresh(diag)
    return {
        "id": diag.id,
        "figure_number": diag.figure_number,
        "title": diag.title,
        "caption": diag.caption,
        "diagram_type": diag.diagram_type,
        "mermaid_code": diag.mermaid_code,
        "svg_content": diag.svg_content,
        "image_url": f"/api/v1/diagrams/{diag.id}/image",
        "width_in": diag.width_in,
    }


@router.post("/reports/{report_id}/upload", status_code=status.HTTP_201_CREATED)
async def upload_custom_figure(
    report_id: str,
    title: str = Form(...),
    chapter_number: int = Form(3),
    section_number: str = Form("3.2"),
    width_in: float = Form(5.0),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    report = _get_owned_report(db, report_id, user)
    safe_name, rel_path, _, _, _ = await save_upload_file(file, f"reports/{report.id}/diagrams", category="diagram")
    existing_in_ch = db.query(ReportDiagram).filter(ReportDiagram.report_id == report.id, ReportDiagram.chapter_number == chapter_number).count()
    fig_num = f"{chapter_number}.{existing_in_ch + 1}"
    capped_w = min(5.5, max(1.8, float(width_in)))

    diag = ReportDiagram(
        report_id=report.id,
        chapter_number=chapter_number,
        section_number=section_number,
        figure_number=fig_num,
        diagram_type="uploaded_image",
        title=title.strip() or safe_name,
        caption=f"Figure {fig_num}: {title.strip() or safe_name}",
        image_storage_path=rel_path,
        width_in=capped_w,
        order_index=db.query(ReportDiagram).filter(ReportDiagram.report_id == report.id).count(),
    )
    db.add(diag)
    db.commit()
    _renumber_chapter_figures(db, report.id)
    db.refresh(diag)
    return {
        "id": diag.id,
        "figure_number": diag.figure_number,
        "title": diag.title,
        "caption": diag.caption,
        "image_url": f"/api/v1/diagrams/{diag.id}/image",
        "width_in": diag.width_in,
    }


@router.put("/{diagram_id}")
def update_diagram(
    diagram_id: str,
    payload: DiagramUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    diag = db.query(ReportDiagram).filter(ReportDiagram.id == diagram_id).first()
    if not diag:
        raise HTTPException(status_code=404, detail="Diagram not found")
    _get_owned_report(db, diag.report_id, user)

    re_render = False
    if payload.title is not None:
        diag.title = payload.title.strip()
        re_render = True
    if payload.caption is not None:
        diag.caption = payload.caption.strip()
    if payload.chapter_number is not None:
        diag.chapter_number = payload.chapter_number
    if payload.section_number is not None:
        diag.section_number = payload.section_number
    if payload.mermaid_code is not None:
        diag.mermaid_code = payload.mermaid_code
    if payload.spec_json is not None:
        diag.spec_json = payload.spec_json
        re_render = True
    if payload.width_in is not None:
        diag.width_in = min(5.5, max(1.5, payload.width_in))

    if re_render and diag.diagram_type != "uploaded_image" and diag.spec_json:
        spec = dict(diag.spec_json)
        spec["title"] = diag.title
        png_path, svg_str = render_diagram_to_png_and_svg(spec, f"reports/{diag.report_id}/diagrams", f"fig_{diag.figure_number.replace('.', '_')}")
        if diag.image_storage_path:
            delete_stored_file(diag.image_storage_path)
        diag.image_storage_path = png_path
        diag.svg_content = svg_str
        diag.spec_json = spec

    db.commit()
    _renumber_chapter_figures(db, diag.report_id)
    db.refresh(diag)
    return {
        "id": diag.id,
        "figure_number": diag.figure_number,
        "title": diag.title,
        "caption": diag.caption,
        "mermaid_code": diag.mermaid_code,
        "svg_content": diag.svg_content,
        "image_url": f"/api/v1/diagrams/{diag.id}/image",
    }


@router.get("/{diagram_id}/image")
def get_diagram_image(diagram_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    diag = db.query(ReportDiagram).filter(ReportDiagram.id == diagram_id).first()
    if not diag or not diag.image_storage_path:
        raise HTTPException(status_code=404, detail="Diagram image not found")
    _get_owned_report(db, diag.report_id, user)
    abs_p = resolve_storage_path(diag.image_storage_path)
    if not abs_p.exists():
        raise HTTPException(status_code=404, detail="Diagram file missing on storage")
    return FileResponse(str(abs_p))


@router.delete("/{diagram_id}")
def delete_diagram(diagram_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    diag = db.query(ReportDiagram).filter(ReportDiagram.id == diagram_id).first()
    if not diag:
        raise HTTPException(status_code=404, detail="Diagram not found")
    rep_id = diag.report_id
    _get_owned_report(db, rep_id, user)
    if diag.image_storage_path:
        delete_stored_file(diag.image_storage_path)
    db.delete(diag)
    db.commit()
    _renumber_chapter_figures(db, rep_id)
    return {"message": "Diagram deleted and figures renumbered"}
