from sqlalchemy.orm import Session

from app.ocr.preprocess import prepare_images
from app.ocr.engine import run_ocr
from app.ocr.extract import extract_fields
from app.models.orm_models import DeclarationRecord
from app.models.schemas import OCRExtractionResult, DeclarationRecordCreate
from app.core.config import settings


def _completeness(extracted: dict, document_type: str) -> tuple[int, int]:
    """Returns (fields_found, fields_expected) for a scan result."""
    if document_type == "aadhaar":
        found = int(extracted["customer_name"] is not None) + int(extracted["aadhaar_number"] is not None)
        return found, 2
    return int(extracted["pan_number"] is not None), 1


def process_scanned_document(image_bytes: bytes, document_type: str) -> OCRExtractionResult:
    """
    Full pipeline: raw image bytes in -> extracted fields out.
    The photo is cropped/straightened first. If that result is missing a field,
    OCR is retried on the original photo (in case the crop cut something off)
    and the more complete result is kept. Images are never saved to disk.
    Raises InvalidImageError (from preprocess) if the bytes are not an image.
    """
    best, best_found = None, -1

    for image in prepare_images(image_bytes):
        ocr_lines = run_ocr(image)
        extracted = extract_fields(ocr_lines, document_type)
        found, expected = _completeness(extracted, document_type)

        if found > best_found:
            best, best_found = extracted, found
        if found == expected:
            break

    return OCRExtractionResult(
        document_type=document_type,
        customer_name=best["customer_name"],
        pan_number=best["pan_number"],
        aadhaar_number=best["aadhaar_number"],
        confidence_scores=best["confidence_scores"],
        warnings=best["warnings"],
    )


def create_declaration_record(db: Session, data: DeclarationRecordCreate) -> DeclarationRecord:
    """
    Saves a finalized, employee-confirmed declaration record to the database.
    """
    was_corrected = (
        data.customer_name != data.raw_ocr_customer_name or
        data.pan_number != data.raw_ocr_pan_number or
        data.aadhaar_number != data.raw_ocr_aadhaar_number
    )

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