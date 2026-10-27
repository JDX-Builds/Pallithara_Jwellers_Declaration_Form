from sqlalchemy.orm import Session

from app.ocr.preprocess import preprocess_pipeline
from app.ocr.engine import run_ocr
from app.ocr.extract import extract_fields
from app.models.orm_models import DeclarationRecord
from app.models.schemas import OCRExtractionResult, DeclarationRecordCreate
from app.core.config import settings


def process_scanned_document(image_bytes: bytes, document_type: str) -> OCRExtractionResult:
    """
    Full pipeline: raw image bytes in -> extracted fields out.
    Image is never saved to disk — processed entirely in memory.
    """
    processed_image = preprocess_pipeline(image_bytes)
    ocr_lines = run_ocr(processed_image)
    extracted = extract_fields(ocr_lines, document_type)

    return OCRExtractionResult(
        document_type=document_type,
        customer_name=extracted["customer_name"],
        pan_number=extracted["pan_number"],
        aadhaar_number=extracted["aadhaar_number"],
        confidence_scores=extracted["confidence_scores"]
    )


def create_declaration_record(db: Session, data: DeclarationRecordCreate) -> DeclarationRecord:
    """
    Saves a finalized, employee-confirmed declaration record to the database.
    """
    # Only compare against raw OCR values when they are actually available.
    # Missing OCR metadata must not be treated as a correction or fabricated.
    was_corrected = any((
        raw_value is not None and confirmed_value != raw_value
        for confirmed_value, raw_value in (
            (data.customer_name, data.raw_ocr_customer_name),
            (data.pan_number, data.raw_ocr_pan_number),
            (data.aadhaar_number, data.raw_ocr_aadhaar_number),
        )
    ))

    record = DeclarationRecord(
        customer_name=data.customer_name,
        pan_number=data.pan_number,
        aadhaar_number=data.aadhaar_number,
        raw_ocr_customer_name=data.raw_ocr_customer_name,
        raw_ocr_pan_number=data.raw_ocr_pan_number,
        raw_ocr_aadhaar_number=data.raw_ocr_aadhaar_number,
        confidence_scores=data.confidence_scores,
        transaction_no=data.transaction_no,
        mobile=data.mobile,
        article_description=data.article_description,
        gross_weight=data.gross_weight,
        purity=data.purity,
        final_purchase_value=data.final_purchase_value,
        staff_name_id=data.staff_name_id,
        outlet_id=settings.outlet_id,
        outlet_name=settings.outlet_name,
        was_corrected=1 if was_corrected else 0,
    )

    db.add(record)
    db.commit()
    db.refresh(record)
    return record