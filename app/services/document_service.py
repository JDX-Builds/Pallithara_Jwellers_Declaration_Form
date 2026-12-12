from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ocr.preprocess import preprocess_pipeline
from app.ocr.engine import run_ocr
from app.ocr.extract import extract_fields
from app.models.orm_models import DeclarationRecord
from app.models.schemas import OCRExtractionResult, DeclarationRecordCreate
from app.core.config import settings
from app.services.branch_service import (
    BranchNotConfiguredError,
    get_branch_settings,
    issue_transaction_no,
)


class DuplicateTransactionError(Exception):
    """The unique index on transaction_no rejected the insert."""


class TransactionPrefixError(Exception):
    """The client sent a transaction number that does not belong to this branch."""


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

    # Branch and short form always come from the server's own setup, never the browser.
    branch = get_branch_settings(db)
    if branch is None:
        raise BranchNotConfiguredError()

    if data.transaction_no and not data.transaction_no.startswith(branch.short_form):
        raise TransactionPrefixError(branch.short_form)

    # The server owns the number: whatever the browser previewed is replaced.
    transaction_no = issue_transaction_no(db, branch.short_form)

    record = DeclarationRecord(
        customer_name=data.customer_name,
        pan_number=data.pan_number,
        aadhaar_number=data.aadhaar_number,
        raw_ocr_customer_name=data.raw_ocr_customer_name,
        raw_ocr_pan_number=data.raw_ocr_pan_number,
        raw_ocr_aadhaar_number=data.raw_ocr_aadhaar_number,
        confidence_scores=data.confidence_scores,
        transaction_no=transaction_no,
        invoice_no=data.invoice_no or transaction_no,
        short_form=branch.short_form,
        mobile=data.mobile,
        date_of_birth=data.date_of_birth,
        address=data.address,
        article_description=data.article_description,
        jewellery_type=data.jewellery_type,
        gross_weight=data.gross_weight,
        net_weight=data.net_weight,
        purity=data.purity,
        testing_result=data.testing_result,
        gold_rate_per_gram=data.gold_rate_per_gram,
        applicable_rate_per_gram=data.applicable_rate_per_gram,
        final_purchase_value=data.final_purchase_value,
        bank_account_holder=data.bank_account_holder,
        bank_name=data.bank_name,
        bank_account_number=data.bank_account_number,
        bank_ifsc=data.bank_ifsc,
        declaration_accepted=data.declaration_accepted,
        staff_name_id=data.staff_name_id,
        outlet_id=settings.outlet_id,
        outlet_name=branch.branch_name,
        was_corrected=1 if was_corrected else 0,
    )

    db.add(record)
    try:
        db.commit()          # saves the record AND the consumed number together
    except IntegrityError:
        db.rollback()
        raise DuplicateTransactionError()
    db.refresh(record)
    return record