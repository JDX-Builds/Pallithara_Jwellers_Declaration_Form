import cv2
import numpy as np
from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.schemas import (
    OCRExtractionResult,
    DeclarationRecordCreate,
    DeclarationRecordResponse,
    ScanTaskStart,
    ScanTaskStatus,
)
from app.models.orm_models import DeclarationRecord
from app.services.branch_service import BranchNotConfiguredError
from app.services.document_service import (
    process_scanned_document,
    create_declaration_record,
    DuplicateTransactionError,
    TransactionPrefixError,
)
from app.services.task_service import create_scan_task, get_scan_task, ScanQueueFullError

router = APIRouter(prefix="/documents", tags=["documents"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _is_decodable_image(data: bytes) -> bool:
    """True only if OpenCV can actually decode the bytes as an image."""
    if not data:
        return False
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) is not None


async def _read_and_validate_upload(file: UploadFile, document_type: str) -> bytes:
    """Shared by /scan and /scan/start so both validate uploads identically."""
    if document_type not in ("aadhaar", "pan"):
        raise HTTPException(status_code=400, detail="document_type must be 'aadhaar' or 'pan'")

    image_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(image_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 10 MB)")
    if not _is_decodable_image(image_bytes):
        raise HTTPException(status_code=400, detail="file must be an image")
    return image_bytes


@router.post("/scan", response_model=OCRExtractionResult)
async def scan_document(
    file: UploadFile = File(...),
    document_type: str = Form(...)   # "aadhaar" or "pan"
):
    """
    Synchronous scan (unchanged contract): waits for OCR and returns the result.
    """
    image_bytes = await _read_and_validate_upload(file, document_type)
    return process_scanned_document(image_bytes, document_type)


@router.post("/scan/start", response_model=ScanTaskStart, status_code=202)
async def start_scan(
    file: UploadFile = File(...),
    document_type: str = Form(...),
    db: Session = Depends(get_db),
):
    """
    Starts OCR in the background and returns immediately with a task id.
    No extracted data is returned here - poll /scan/status/{task_id}.
    """
    image_bytes = await _read_and_validate_upload(file, document_type)
    try:
        task = create_scan_task(db, document_type, image_bytes)
    except ScanQueueFullError:
        raise HTTPException(status_code=503, detail="Scanner is busy, please try again in a moment")
    return ScanTaskStart(task_id=task.task_id, status=task.status, document_type=task.document_type)


@router.get(
    "/scan/status/{task_id}",
    response_model=ScanTaskStatus,
    response_model_exclude_none=True,
)
def scan_status(task_id: str, db: Session = Depends(get_db)):
    """Poll a background scan. 404 if the task id is unknown or expired."""
    task = get_scan_task(db, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found or expired")
    return ScanTaskStatus(
        task_id=task.task_id,
        status=task.status,
        document_type=task.document_type,
        result=task.result if task.status == "completed" else None,
        error=task.error if task.status == "failed" else None,
    )


@router.post("/", response_model=DeclarationRecordResponse)
def save_declaration_record(
    data: DeclarationRecordCreate,
    db: Session = Depends(get_db)
):
    """
    Called once the employee has reviewed/confirmed both scans plus
    manually entered transaction details. Saves the final combined record.
    """
    try:
        return create_declaration_record(db, data)
    except BranchNotConfiguredError:
        raise HTTPException(status_code=409, detail="Branch setup is not completed")
    except TransactionPrefixError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Transaction number must start with this branch's short form ({exc})",
        )
    except DuplicateTransactionError:
        raise HTTPException(status_code=409, detail="Transaction number already exists")


@router.get("/{record_id}", response_model=DeclarationRecordResponse)
def get_declaration_record(record_id: int, db: Session = Depends(get_db)):
    """Fetch a single saved record by ID — e.g. to re-print a form later."""
    record = db.query(DeclarationRecord).filter(DeclarationRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
    return record

@router.get("/", response_model=list[DeclarationRecordResponse])
def list_declaration_records(db: Session = Depends(get_db)):
    """All saved records, newest first (feeds the Records / History page)."""
    return (
        db.query(DeclarationRecord)
        .order_by(DeclarationRecord.created_at.desc(), DeclarationRecord.id.desc())
        .all()
    )