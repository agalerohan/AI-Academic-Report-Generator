import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.models import BackgroundJob, SystemErrorLog

_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="reportgen-job")


def create_job(
    db: Session,
    owner_id: str,
    job_type: str,
    report_id: Optional[str] = None,
    initial_step: str = "Queued",
) -> BackgroundJob:
    job = BackgroundJob(
        owner_id=owner_id,
        report_id=report_id,
        job_type=job_type,
        status="queued",
        progress_pct=0,
        current_step=initial_step,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def update_job_progress(
    job_id: str,
    progress_pct: int,
    current_step: str,
    status: str = "running",
    result_json: Optional[dict] = None,
    error_message: Optional[str] = None,
) -> None:
    db = SessionLocal()
    try:
        job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
        if not job:
            return
        job.progress_pct = max(0, min(100, int(progress_pct)))
        job.current_step = current_step
        job.status = status
        if status == "running" and job.started_at is None:
            job.started_at = datetime.now(timezone.utc)
        if result_json is not None:
            job.result_json = result_json
        if error_message is not None:
            job.error_message = error_message
        if status in {"completed", "failed"}:
            job.finished_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


def submit_background_job(
    job_id: str,
    fn: Callable[[str, Callable[[int, str], None]], dict],
    module_name: str = "background_jobs",
) -> None:
    def _runner():
        def progress_cb(pct: int, step: str):
            update_job_progress(job_id, pct, step, status="running")

        update_job_progress(job_id, 5, "Starting task...", status="running")
        try:
            result = fn(job_id, progress_cb)
            update_job_progress(job_id, 100, "Completed", status="completed", result_json=result or {})
        except Exception as exc:
            tb = traceback.format_exc()
            update_job_progress(job_id, 100, "Failed", status="failed", error_message=str(exc))
            db = SessionLocal()
            try:
                job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
                db.add(
                    SystemErrorLog(
                        level="ERROR",
                        module=module_name,
                        endpoint=f"job:{job.job_type if job else job_id}",
                        user_id=job.owner_id if job else None,
                        message=str(exc),
                        traceback_text=tb,
                    )
                )
                db.commit()
            finally:
                db.close()

    _executor.submit(_runner)
