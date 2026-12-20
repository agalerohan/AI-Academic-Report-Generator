import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.models import SystemConfig, TemplateVersion, User

settings = get_settings()


def sync_template_assets() -> None:
    src_dir = Path(settings.TEMPLATE_ASSETS_DIR)
    dst_dir = settings.storage_path / "template_assets"
    dst_dir.mkdir(parents=True, exist_ok=True)
    if src_dir.exists():
        for item in src_dir.iterdir():
            if item.is_file():
                target = dst_dir / item.name
                if not target.exists():
                    shutil.copy2(item, target)


def seed_initial_data(db: Session) -> None:
    sync_template_assets()

       # 1. Seed Default Administrator if missing
    admin_email = settings.DEFAULT_ADMIN_EMAIL.strip().lower()

    admin = (
        db.query(User)
        .filter(User.email.ilike(admin_email))
        .first()
    )

    if not admin:
        admin = User(
            email=admin_email,
            full_name=settings.DEFAULT_ADMIN_NAME,
            password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
            role="admin",
            department="Department of Artificial Intelligence and Data Science",
            academic_year="2026 – 2027",
            is_active=True,
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)

    # 2. Seed Approved Official College Template Version from locked JSON
    spec_path = Path(settings.TEMPLATE_SPEC_PATH)
    if spec_path.exists():
        spec_data = json.loads(spec_path.read_text(encoding="utf-8"))
    else:
        raise RuntimeError(f"Canonical template specification missing at {spec_path}")

    existing_tpl = (
        db.query(TemplateVersion)
        .filter(
            TemplateVersion.template_code == spec_data["template_code"],
            TemplateVersion.version == spec_data["version"],
        )
        .first()
    )
    if not existing_tpl:
        existing_tpl = TemplateVersion(
            template_code=spec_data["template_code"],
            name=spec_data["name"],
            version=spec_data["version"],
            status="approved",
            is_default=True,
            config_json=spec_data,
            source_files_json=[
                "0.formatting guidelines.docx",
                "1.front Pages.docx",
                "2.Chapters.docx",
                "3. references and acknowledge.docx",
                "PPT format.pptx",
                "Project guidelines and timelines.pdf",
            ],
            created_by_id=admin.id,
            approved_by_id=admin.id,
            published_at=datetime.now(timezone.utc),
        )
        db.add(existing_tpl)
        db.commit()

    # 3. Seed System Configurations (Institution Defaults, Academic Years, AI & Storage settings)
    defaults = {
        "institution_defaults": spec_data["institution"],
        "academic_years": {
            "active_year": spec_data["institution"]["default_academic_year"],
            "available_years": ["2024 – 2025", "2025 – 2026", "2026 – 2027", "2027 – 2028"],
        },
        "ai_config": {
            "provider": settings.LLM_PROVIDER,
            "gemini_model": settings.GEMINI_MODEL,
            "openai_model": settings.OPENAI_MODEL,
            "custom_base_url": settings.LLM_BASE_URL,
            "custom_model": settings.LLM_MODEL,
            "use_uploads_for_training": False,
        },
        "storage_config": {
            "backend": settings.STORAGE_BACKEND,
            "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
            "preserve_originals": True,
        },
    }
    for k, val in defaults.items():
        if not db.query(SystemConfig).filter(SystemConfig.key == k).first():
            db.add(SystemConfig(key=k, value_json=val, updated_by_id=admin.id))
    db.commit()
