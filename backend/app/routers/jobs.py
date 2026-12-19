from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import BackgroundJob, User

router = APIRouter(prefix="/jobs", tags=["Background Processing Jobs"])


@router.get("")
def list_my_jobs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    jobs = (
        db.query(BackgroundJob)
        .filter(BackgroundJob.owner_id == user.id)
        .order_by(BackgroundJob.created_at.desc())
        .limit(30)
        .all()
    )
    return [
        {
            "id": j.id,
            "report_id": j.report_id,
            "job_type": j.job_type,
            "status": j.status,
            "progress_pct": j.progress_pct,
            "current_step": j.current_step,
            "result_json": j.result_json,
            "error_message": j.error_message,
            "created_at": j.created_at,
            "started_at": j.started_at,
            "finished_at": j.finished_at,
        }
        for j in jobs
    ]


@router.get("/{job_id}")
def get_job_status(job_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.owner_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied")
    return {
        "id": job.id,
        "report_id": job.report_id,
        "job_type": job.job_type,
        "status": job.status,
        "progress_pct": job.progress_pct,
        "current_step": job.current_step,
        "result_json": job.result_json,
        "error_message": job.error_message,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }
