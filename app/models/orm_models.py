from sqlalchemy import Column, Integer, String, DateTime, JSON, Date, Boolean, Index
from sqlalchemy.sql import func

from app.models.db import Base


class DeclarationRecord(Base):
    __tablename__ = "declaration_records"
    # One transaction number can only ever be issued once (NULLs are allowed for old rows).
    __table_args__ = (
        Index("uq_declaration_records_transaction_no", "transaction_no", unique=True),
    )

    id = Column(Integer, primary_key=True, index=True)

    # --- Manually entered by staff, per transaction ---
    transaction_no = Column(String, nullable=True)
    mobile = Column(String, nullable=True)
    article_description = Column(String, nullable=True)
    gross_weight = Column(String, nullable=True)
    purity = Column(String, nullable=True)
    final_purchase_value = Column(String, nullable=True)
    staff_name_id = Column(String, nullable=True)

    # --- Section 1-4 of the one-page form (all nullable so old rows stay valid) ---
    short_form = Column(String(6), nullable=True)       # branch prefix at the time of saving
    invoice_no = Column(String, nullable=True)          # defaults to transaction_no
    date_of_birth = Column(Date, nullable=True)
    address = Column(String, nullable=True)
    jewellery_type = Column(String, nullable=True)
    net_weight = Column(String, nullable=True)          # decimal text, same style as gross_weight
    testing_result = Column(String, nullable=True)
    gold_rate_per_gram = Column(String, nullable=True)
    applicable_rate_per_gram = Column(String, nullable=True)
    bank_account_holder = Column(String, nullable=True)
    bank_name = Column(String, nullable=True)
    bank_account_number = Column(String, nullable=True)  # sensitive: masked in every API response
    bank_ifsc = Column(String, nullable=True)
    declaration_accepted = Column(Boolean, nullable=True)

    # --- OCR-extracted, final/confirmed values (after employee review) ---
    customer_name = Column(String, nullable=True)
    pan_number = Column(String, nullable=True)         # optional — may be blank if only Aadhaar scanned
    aadhaar_number = Column(String, nullable=True)      # optional — may be blank if only PAN scanned, full number stored

    # --- Raw OCR output, before human correction (audit trail) ---
    raw_ocr_customer_name = Column(String, nullable=True)
    raw_ocr_pan_number = Column(String, nullable=True)
    raw_ocr_aadhaar_number = Column(String, nullable=True)

    # --- OCR confidence scores, e.g. {"customer_name": 0.92, "aadhaar_number": 0.99} ---
    confidence_scores = Column(JSON, nullable=True)

    # --- Auto-filled metadata ---
    outlet_id = Column(Integer, nullable=False)
    outlet_name = Column(String, nullable=False)        # doubles as "Branch" on the form
    transaction_date = Column(DateTime(timezone=True), server_default=func.now())

    was_corrected = Column(Integer, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    @property
    def branch(self) -> str | None:
        """The form calls it "Branch"; it is stored in outlet_name."""
        return self.outlet_name


class BranchSetting(Base):
    """One-time branch setup. Exactly one row (id is always 1)."""
    __tablename__ = "branch_settings"

    id = Column(Integer, primary_key=True)
    branch_name = Column(String(100), nullable=False)
    short_form = Column(String(6), nullable=False, unique=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TransactionCounter(Base):
    """Last transaction number issued per short form. Never decremented."""
    __tablename__ = "transaction_counters"

    short_form = Column(String(6), primary_key=True)
    last_number = Column(Integer, nullable=False)


class ScanTask(Base):
    """
    Background OCR task. Shared via the database so any API worker can answer
    status calls. Uploaded image bytes are NEVER stored - only the OCR result,
    which is deleted once expires_at passes.
    """
    __tablename__ = "scan_tasks"

    task_id = Column(String, primary_key=True)           # opaque, unguessable
    document_type = Column(String, nullable=False)       # "aadhaar" | "pan"
    status = Column(String, nullable=False, index=True)  # processing | completed | failed
    result = Column(JSON, nullable=True)                 # OCRExtractionResult fields (sensitive)
    error = Column(String, nullable=True)                # sanitized, user-readable
    created_at = Column(DateTime, nullable=False)        # naive UTC
    expires_at = Column(DateTime, nullable=False, index=True)