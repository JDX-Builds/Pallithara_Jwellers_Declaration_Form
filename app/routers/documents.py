from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.schemas import OCRExtractionResult, DeclarationRecordCreate, DeclarationRecordResponse
from app.models.orm_models import DeclarationRecord
from app.services.document_service import process_scanned_document, create_declaration_record

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/scan", response_model=OCRExtractionResult)
async def scan_document(
    file: UploadFile = File(...),
    document_type: str = Form(...)   # "aadhaar" or "pan"
):
    """
    Called once per document upload — Aadhaar and PAN are scanned separately.
    Returns extracted fields for the employee to review before final save.
    """
    if document_type not in ("aadhaar", "pan"):
        raise HTTPException(status_code=400, detail="document_type must be 'aadhaar' or 'pan'")

    image_bytes = await file.read()
    result = process_scanned_document(image_bytes, document_type)
    return result


@router.post("/", response_model=DeclarationRecordResponse)
def save_declaration_record(
    data: DeclarationRecordCreate,
    db: Session = Depends(get_db)
):
    """
    Called once the employee has reviewed/confirmed both scans plus
    manually entered transaction details. Saves the final combined record.
    """
    record = create_declaration_record(db, data)
    return record


@router.get("/{record_id}", response_model=DeclarationRecordResponse)
def get_declaration_record(record_id: int, db: Session = Depends(get_db)):
    """Fetch a single saved record by ID — e.g. to re-print a form later."""
    record = db.query(DeclarationRecord).filter(DeclarationRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
    return record