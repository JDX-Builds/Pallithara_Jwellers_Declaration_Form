from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.orm_models import DeclarationRecord
from app.services.pdf_service import generate_declaration_pdf

router = APIRouter(prefix="/documents", tags=["forms"])


@router.post("/{record_id}/pdf")
def get_declaration_pdf(
    record_id: int,
    regenerate: bool = False,
    db: Session = Depends(get_db)
):
    """
    Returns the printable PDF for a saved declaration record.
    If it already exists on disk, returns the existing file (reprint).
    Pass ?regenerate=true to force rebuilding it (e.g. after a correction).
    """
    record = db.query(DeclarationRecord).filter(DeclarationRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")

    try:
        pdf_path = generate_declaration_pdf(db, record, force_regenerate=regenerate)
    except RuntimeError:
        raise HTTPException(status_code=500, detail="Could not generate the PDF")

    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"declaration_{record_id}.pdf"
    )