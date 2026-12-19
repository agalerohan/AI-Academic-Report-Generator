import copy
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin
from app.models.models import (
    BackgroundJob,
    ExportRecord,
    Report,
    SystemConfig,
    SystemErrorLog,
    TemplateVersion,
    User,
)
from app.schemas.schemas import AdminUserUpdate, SystemConfigUpdate, UserOut
from app.services.llm_service import LLMService

router = APIRouter(prefix="/admin", tags=["Administrator Panel"])

SECRET_KEYS = {"gemini_api_key", "openai_api_key", "custom_api_key", "s3_secret_access_key"}


def _mask_secrets(data: dict) -> dict:
    out = copy.deepcopy(data or {})
    for k in list(out.keys()):
        if k in SECRET_KEYS and out[k]:
            val = str(out[k])
            out[k] = f"••••{val[-4:]}" if len(val) > 4 else "••••"
    return out


@router.get("/stats")
def admin_stats(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    llm = LLMService(db)
    return {
        "users_total": db.query(User).count(),
        "students_total": db.query(User).filter(User.role == "student").count(),
        "admins_total": db.query(User).filter(User.role == "admin").count(),
        "reports_total": db.query(Report).count(),
        "reports_mode_a": db.query(Report).filter(Report.mode == "create").count(),
        "reports_mode_b": db.query(Report).filter(Report.mode == "improve").count(),
        "exports_total": db.query(ExportRecord).count(),
        "templates_total": db.query(TemplateVersion).count(),
        "jobs_failed": db.query(BackgroundJob).filter(BackgroundJob.status == "failed").count(),
        "errors_total": db.query(SystemErrorLog).count(),
        "active_llm_provider": llm.active_provider(),
    }


@router.get("/configs")
def list_system_configs(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    items = db.query(SystemConfig).all()
    return {c.key: _mask_secrets(c.value_json) for c in items}


@router.put("/configs/{config_key}")
def update_system_config(
    config_key: str,
    payload: SystemConfigUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    allowed = {"institution_defaults", "academic_years", "ai_config", "storage_config"}
    if config_key not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported config key. Allowed: {', '.join(sorted(allowed))}")

    cfg = db.query(SystemConfig).filter(SystemConfig.key == config_key).first()
    incoming = copy.deepcopy(payload.value_json)

    # Preserve existing secrets if frontend submits masked placeholders
    if cfg and isinstance(cfg.value_json, dict):
        for sk in SECRET_KEYS:
            if sk in incoming and str(incoming[sk]).startswith("••••"):
                incoming[sk] = cfg.value_json.get(sk, "")

    if not cfg:
        cfg = SystemConfig(key=config_key, value_json=incoming, updated_by_id=admin.id)
        db.add(cfg)
    else:
        cfg.value_json = incoming
        cfg.updated_by_id = admin.id

    # If institution_defaults updated, also propagate defaults to current default template's institution block
    if config_key == "institution_defaults":
        default_tpl = db.query(TemplateVersion).filter(TemplateVersion.is_default == True).first()
        if default_tpl:
            new_tpl_cfg = copy.deepcopy(default_tpl.config_json)
            new_tpl_cfg["institution"] = {**new_tpl_cfg.get("institution", {}), **incoming}
            default_tpl.config_json = new_tpl_cfg

    db.commit()
    return {"key": config_key, "value_json": _mask_secrets(cfg.value_json)}


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [UserOut.model_validate(u) for u in users]


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, payload: AdminUserUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.role is not None:
        if payload.role not in {"student", "admin"}:
            raise HTTPException(status_code=400, detail="Role must be 'student' or 'admin'")
        u.role = payload.role
    if payload.is_active is not None:
        if u.id == admin.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="Cannot deactivate your own administrator account")
        u.is_active = payload.is_active
    if payload.department is not None:
        u.department = payload.department.strip()
    db.commit()
    db.refresh(u)
    return UserOut.model_validate(u)


@router.get("/errors")
def list_error_logs(limit: int = 50, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    logs = db.query(SystemErrorLog).order_by(SystemErrorLog.created_at.desc()).limit(min(limit, 200)).all()
    return [
        {
            "id": lg.id,
            "level": lg.level,
            "module": lg.module,
            "endpoint": lg.endpoint,
            "user_id": lg.user_id,
            "message": lg.message,
            "traceback_text": lg.traceback_text[:1500],
            "created_at": lg.created_at,
        }
        for lg in logs
    ]


@router.delete("/errors")
def clear_error_logs(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    deleted = db.query(SystemErrorLog).delete()
    db.commit()
    return {"deleted": deleted}
