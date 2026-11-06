"""
Background OCR tasks.

- Task state lives in the database (table scan_tasks), so every Uvicorn worker
  sees the same tasks and a restart does not lose finished results.
- OCR itself runs in a small thread pool inside the process that received the
  upload. Image bytes are held in memory only while the job runs.
- Nothing sensitive is logged: only task ids and exception class names.
"""
import logging
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.db import SessionLocal
from app.models.orm_models import ScanTask
from app.services.document_service import process_scanned_document

log = logging.getLogger("scan_tasks")

SAFE_ERROR = "Scan failed. Please retry or enter the details manually."
TIMEOUT_ERROR = "Scan took too long. Please retry or enter the details manually."

_executor = ThreadPoolExecutor(max_workers=settings.ocr_workers, thread_name_prefix="ocr")


class ScanQueueFullError(Exception):
    pass


def _now() -> datetime:
    """Naive UTC (SQLite stores naive datetimes)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def purge_expired(db: Session) -> None:
    db.query(ScanTask).filter(ScanTask.expires_at < _now()).delete(synchronize_session=False)
    db.commit()


def _fail_if_timed_out(db: Session, task: ScanTask) -> None:
    if task.status != "processing":
        return
    age = (_now() - task.created_at).total_seconds()
    if age > settings.scan_task_timeout_seconds:
        task.status = "failed"
        task.error = TIMEOUT_ERROR
        db.commit()


def create_scan_task(db: Session, document_type: str, image_bytes: bytes) -> ScanTask:
    purge_expired(db)

    processing = db.query(ScanTask).filter(ScanTask.status == "processing").all()
    for t in processing:
        _fail_if_timed_out(db, t)
    active = sum(1 for t in processing if t.status == "processing")
    if active >= settings.scan_max_active_tasks:
        raise ScanQueueFullError()

    now = _now()
    task = ScanTask(
        task_id=secrets.token_urlsafe(32),
        document_type=document_type,
        status="processing",
        created_at=now,
        expires_at=now + timedelta(minutes=settings.scan_task_ttl_minutes),
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    _executor.submit(_run_task, task.task_id, image_bytes, document_type)
    return task


def _run_task(task_id: str, image_bytes: bytes, document_type: str) -> None:
    db = SessionLocal()
    try:
        try:
            result = process_scanned_document(image_bytes, document_type)
            status, payload, error = "completed", result.model_dump(), None
        except Exception as exc:
            # Log the class only - exception text could contain extracted data.
            log.error("scan task %s failed (%s)", task_id, type(exc).__name__)
            status, payload, error = "failed", None, SAFE_ERROR

        task = db.query(ScanTask).filter(ScanTask.task_id == task_id).first()
        # Only write if still processing (it may have timed out or expired meanwhile)
        if task is not None and task.status == "processing":
            task.status = status
            task.result = payload
            task.error = error
            db.commit()
    except Exception as exc:
        log.error("scan task %s could not save outcome (%s)", task_id, type(exc).__name__)
    finally:
        db.close()
        del image_bytes


def get_scan_task(db: Session, task_id: str) -> Optional[ScanTask]:
    task = db.query(ScanTask).filter(ScanTask.task_id == task_id).first()
    if task is None:
        return None
    if task.expires_at < _now():
        db.delete(task)
        db.commit()
        return None
    _fail_if_timed_out(db, task)
    return task