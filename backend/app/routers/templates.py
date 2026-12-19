from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, require_admin
from app.core.storage import save_upload_file
from app.models.models import SystemConfig, TemplateVersion, User
from app.schemas.schemas import TemplateCreate, TemplateOut, TemplateUpdate

router = APIRouter(prefix="/templates", tags=["College Templates"])


@router.get("/active", response_model=TemplateOut)
def get_active_template(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tpl = (
        db.query(TemplateVersion)
        .filter(TemplateVersion.is_default == True, TemplateVersion.status == "approved")
        .first()
    )
    if not tpl:
        tpl = db.query(TemplateVersion).order_by(TemplateVersion.created_at.desc()).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="No approved college template configured")
    return TemplateOut.model_validate(tpl)


@router.get("/institution-defaults")
def get_institution_defaults(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cfg = db.query(SystemConfig).filter(SystemConfig.key == "institution_defaults").first()
    yrs = db.query(SystemConfig).filter(SystemConfig.key == "academic_years").first()
    return {
        "institution": cfg.value_json if cfg else {},
        "academic_years": yrs.value_json if yrs else {"active_year": "2026 – 2027", "available_years": ["2026 – 2027"]},
    }


@router.get("", response_model=list[TemplateOut])
def list_templates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(TemplateVersion)
    if user.role != "admin":
        q = q.filter(TemplateVersion.status == "approved")
    items = q.order_by(TemplateVersion.is_default.desc(), TemplateVersion.created_at.desc()).all()
    return [TemplateOut.model_validate(t) for t in items]


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tpl = db.query(TemplateVersion).filter(TemplateVersion.id == template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template version not found")
    return TemplateOut.model_validate(tpl)


@router.post("", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
def create_template_version(
    payload: TemplateCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    tpl = TemplateVersion(
        template_code=payload.template_code.strip(),
        name=payload.name.strip(),
        version=payload.version.strip(),
        status=payload.status,
        is_default=False,
        config_json=payload.config_json,
        source_files_json=[],
        created_by_id=admin.id,
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return TemplateOut.model_validate(tpl)


@router.put("/{template_id}", response_model=TemplateOut)
def update_template_version(
    template_id: str,
    payload: TemplateUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    tpl = db.query(TemplateVersion).filter(TemplateVersion.id == template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template version not found")
    if payload.name is not None:
        tpl.name = payload.name.strip()
    if payload.version is not None:
        tpl.version = payload.version.strip()
    if payload.config_json is not None:
        tpl.config_json = payload.config_json
    if payload.status is not None:
        tpl.status = payload.status
    db.commit()
    db.refresh(tpl)
    return TemplateOut.model_validate(tpl)


@router.post("/{template_id}/publish", response_model=TemplateOut)
def publish_template_version(
    template_id: str,
    set_as_default: bool = True,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """
    Publish a new approved template version.
    Existing reports keep their pinned template_version_id unless users opt to upgrade!
    """
    tpl = db.query(TemplateVersion).filter(TemplateVersion.id == template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template version not found")
    if set_as_default:
        db.query(TemplateVersion).update({"is_default": False})
        tpl.is_default = True
    tpl.status = "approved"
    tpl.approved_by_id = admin.id
    tpl.published_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(tpl)
    return TemplateOut.model_validate(tpl)


@router.post("/{template_id}/upload-source")
async def upload_template_source_file(
    template_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    tpl = db.query(TemplateVersion).filter(TemplateVersion.id == template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template version not found")
    safe_name, rel_path, mime, size, sha = await save_upload_file(file, f"templates/{tpl.id}", category="template")
    sources = list(tpl.source_files_json or [])
    sources.append({"filename": safe_name, "stored_path": rel_path, "size_bytes": size, "sha256": sha})
    tpl.source_files_json = sources
    db.commit()
    return {"filename": safe_name, "stored_path": rel_path, "size_bytes": size}
