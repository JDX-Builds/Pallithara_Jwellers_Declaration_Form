import re

from sqlalchemy.orm import Session

from app.ocr.preprocess import prepare_images
from app.ocr.engine import run_ocr
from app.ocr.extract import extract_fields
from app.models.orm_models import DeclarationRecord
from app.models.schemas import OCRExtractionResult, DeclarationRecordCreate
from app.core.config import settings

TRUSTED_CONFIDENCE = 0.97   # a complete read at or above this is accepted without a second opinion
                            # (same level below which staff see a 'double-check' warning)

# Fields expected from each document type, and how they are named in staff-facing messages
EXPECTED_FIELDS = {
    "aadhaar": ("customer_name", "aadhaar_number"),
    "pan": ("pan_number",),
}
FIELD_LABELS = {"customer_name": "name", "aadhaar_number": "Aadhaar number", "pan_number": "PAN number"}


def _summarise(extracted: dict, document_type: str) -> tuple[int, int, float]:
    """Returns (fields_found, fields_expected, lowest_confidence_among_found_fields)."""
    fields = EXPECTED_FIELDS[document_type]
    found = [f for f in fields if extracted[f] is not None]
    lowest = min((extracted["confidence_scores"][f] for f in found), default=0.0)
    return len(found), len(fields), lowest


def _disagreements(results: list[dict], document_type: str) -> list[str]:
    """If two reads of the same photo gave different values for a field, staff must check it."""
    notes = []
    for field in EXPECTED_FIELDS[document_type]:
        values = {re.sub(r"\s+", "", str(r[field])).lower() for r in results if r[field] is not None}
        if len(values) > 1:
            notes.append(
                f"Two readings of this photo disagree on the {FIELD_LABELS[field]} - "
                f"please check it carefully against the card."
            )
    return notes


def process_scanned_document(image_bytes: bytes, document_type: str) -> OCRExtractionResult:
    """
    Full pipeline: raw image bytes in -> extracted fields out.

    1. Read the photo as taken (the proven path). If every field was found and read
       confidently, that is the answer - one OCR pass, same speed as before.
    2. Otherwise read again on the card cut out and flattened (helps uncropped/tilted
       photos) and keep the better result (more fields found, then higher confidence).
    3. If both reads happened and disagree on a field, add a warning.
    Images are never saved to disk.
    Raises InvalidImageError (from preprocess) if the bytes are not an image.
    """
    best, best_key = None, None
    results = []

    for image in prepare_images(image_bytes):
        extracted = extract_fields(run_ocr(image), document_type)
        results.append(extracted)

        found, expected, lowest = _summarise(extracted, document_type)
        key = (found, lowest)
        if best is None or key > best_key:
            best, best_key = extracted, key

        if found == expected and lowest >= TRUSTED_CONFIDENCE:
            break   # complete and confident: no need for a second opinion

    warnings = list(best["warnings"])
    if len(results) > 1:
        warnings += _disagreements(results, document_type)

    return OCRExtractionResult(
        document_type=document_type,
        customer_name=best["customer_name"],
        pan_number=best["pan_number"],
        aadhaar_number=best["aadhaar_number"],
        confidence_scores=best["confidence_scores"],
        warnings=warnings,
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