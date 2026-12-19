import traceback
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sqlalchemy import inspect as sa_inspect, text

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import enforce_rate_limit
from app.models.models import SystemErrorLog
from app.routers import admin, analyzer, auth, diagrams, exports, jobs, reports, research, templates
from app.services.template_seed import seed_initial_data

settings = get_settings()


def _ensure_incremental_columns() -> None:
    """Safely add newly introduced columns to existing dev SQLite/Postgres databases."""
    try:
        insp = sa_inspect(engine)
        if "reports" in insp.get_table_names():
            cols = {c["name"] for c in insp.get_columns("reports")}
            if "generation_options_json" not in cols:
                with engine.begin() as conn:
                    conn.execute(text("ALTER TABLE reports ADD COLUMN generation_options_json JSON DEFAULT '{}' NOT NULL"))
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_incremental_columns()
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="AI-Powered Academic Project Report Generator and Format Correction Platform",
    lifespan=lifespan,
    dependencies=[Depends(enforce_rate_limit)],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Validation-Status", "X-Page-Count"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    tb = traceback.format_exc()
    db = SessionLocal()
    try:
        db.add(
            SystemErrorLog(
                level="ERROR",
                module="fastapi",
                endpoint=f"{request.method} {request.url.path}",
                message=str(exc),
                traceback_text=tb,
            )
        )
        db.commit()
    except Exception:
        pass
    finally:
        db.close()
    return JSONResponse(status_code=500, content={"detail": "Internal server error. The error has been logged for administrator review."})


@app.get("/api/health", tags=["Health"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}


prefix = settings.API_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(templates.router, prefix=prefix)
app.include_router(reports.router, prefix=prefix)
app.include_router(analyzer.router, prefix=prefix)
app.include_router(research.router, prefix=prefix)
app.include_router(diagrams.router, prefix=prefix)
app.include_router(exports.router, prefix=prefix)
app.include_router(jobs.router, prefix=prefix)
app.include_router(admin.router, prefix=prefix)
