import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_serializer, field_validator

from app.ocr.extract import verhoeff_checksum_valid

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
MOBILE_RE = re.compile(r"^[6-9][0-9]{9}$")
SHORT_FORM_RE = re.compile(r"^[A-Z]{2,6}$")
TXN_NO_RE = re.compile(r"^[A-Z]{2,6}[0-9]+$")


# Longest word (run of characters without a space) the PDF can print inside its
# boxes. Must match MAX_UNBROKEN_RUN in services/pdf_service.py.
MAX_WORD_LENGTH = 30

# Maximum lengths for free-text fields, so every value fits the one-page PDF.
MAX_LENGTHS = {
    "customer_name": 100,
    "article_description": 200,
    "staff_name_id": 50,
    "purity": 10,
    "gross_weight": 12,
    "final_purchase_value": 12,
}


def ensure_ascii(v: str) -> str:
    if not all(32 <= ord(ch) <= 126 for ch in v):
        raise ValueError("Only English letters, digits and standard symbols are allowed")
    return v


def ensure_fits_pdf(v: str, max_length: int) -> str:
    if len(v) > max_length:
        raise ValueError(f"Must be at most {max_length} characters")
    if any(len(word) > MAX_WORD_LENGTH for word in v.split(" ")):
        raise ValueError(f"Each word must be at most {MAX_WORD_LENGTH} characters (add spaces)")
    return v


class BranchSettingsCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch_name: str
    short_form: str

    @field_validator("branch_name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        v = ensure_ascii(v).strip()
        if not 2 <= len(v) <= 100:
            raise ValueError("Branch name must be 2 to 100 characters")
        return ensure_fits_pdf(v, 100)

    @field_validator("short_form")
    @classmethod
    def _check_short_form(cls, v: str) -> str:
        if not SHORT_FORM_RE.fullmatch(v):
            raise ValueError("Short form must be 2 to 6 capital letters (A-Z)")
        return v


class BranchSettingsResponse(BaseModel):
    branch_name: str
    short_form: str

    class Config:
        from_attributes = True


class NextTransactionNo(BaseModel):
    transaction_no: str


class OCRExtractionResult(BaseModel):
    """
    Returned immediately after scanning ONE document — before employee confirms anything.
    Optionality here reflects a single scan: an Aadhaar scan won't have pan_number,
    a PAN scan won't have customer_name/aadhaar_number.
    """
    document_type: str                      # "aadhaar" or "pan"
    customer_name: Optional[str] = None
    pan_number: Optional[str] = None
    aadhaar_number: Optional[str] = None
    confidence_scores: dict = {}

class ScanTaskStart(BaseModel):
    task_id: str
    status: str
    document_type: str


class ScanTaskStatus(BaseModel):
    task_id: str
    status: str                                  # processing | completed | failed
    document_type: str
    result: Optional[OCRExtractionResult] = None  # only when completed
    error: Optional[str] = None                   # only when failed

class DeclarationRecordCreate(BaseModel):
    """
    Sent when employee finalizes/confirms a transaction record.
    Aadhaar is mandatory (name + aadhaar_number always required).
    PAN is optional — only present if the customer provided a PAN card.
    Unknown fields are rejected (422) so a frontend/backend mismatch never loses data silently.
    """
    model_config = ConfigDict(extra="forbid")

    # Confirmed values — required, since Aadhaar scan is mandatory
    customer_name: str
    aadhaar_number: str

    # Confirmed PAN — optional
    pan_number: Optional[str] = None

    # Raw OCR values, preserved for audit trail
    raw_ocr_customer_name: Optional[str] = None
    raw_ocr_aadhaar_number: Optional[str] = None
    raw_ocr_pan_number: Optional[str] = None

    confidence_scores: dict = {}

    # Manually entered by staff
    transaction_no: Optional[str] = None
    mobile: Optional[str] = None
    article_description: Optional[str] = None
    gross_weight: Optional[str] = None
    purity: Optional[str] = None
    final_purchase_value: Optional[str] = None
    staff_name_id: Optional[str] = None

    # Sent by the browser but NEVER trusted: the server overwrites both from branch settings.
    branch: Optional[str] = None
    short_form: Optional[str] = None

    # ---- Input validation (issue 2) ----
    @field_validator("aadhaar_number")
    @classmethod
    def _check_aadhaar(cls, v: str) -> str:
        v = re.sub(r"[\s-]", "", v)
        if not re.fullmatch(r"[2-9][0-9]{11}", v):
            raise ValueError("Aadhaar must be 12 digits and cannot start with 0 or 1")
        if not verhoeff_checksum_valid(v):
            raise ValueError("Aadhaar number failed checksum")
        return v

    @field_validator(
        "customer_name", "transaction_no", "article_description",
        "purity", "staff_name_id", "branch",
    )
    @classmethod
    def _ascii_only(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        return ensure_ascii(v)

    @field_validator("customer_name", "article_description", "purity", "staff_name_id")
    @classmethod
    def _fits_pdf(cls, v: Optional[str], info) -> Optional[str]:
        if v is None:
            return v
        return ensure_fits_pdf(v, MAX_LENGTHS[info.field_name])

    @field_validator("transaction_no")
    @classmethod
    def _check_txn_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not TXN_NO_RE.fullmatch(v):
            raise ValueError("Transaction number must look like KNR1001")
        return v

    @field_validator("pan_number")
    @classmethod
    def _check_pan(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if not PAN_RE.fullmatch(v):
            raise ValueError("PAN must look like ABCDE1234F")
        return v

    @field_validator("mobile")
    @classmethod
    def _check_mobile(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = re.sub(r"[\s-]", "", v)
        if not MOBILE_RE.fullmatch(v):
            raise ValueError("Mobile must be 10 digits starting with 6-9")
        return v

    @field_validator("gross_weight", "final_purchase_value")
    @classmethod
    def _check_positive_number(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if len(v) > MAX_LENGTHS["gross_weight"]:
            raise ValueError(f"Must be at most {MAX_LENGTHS['gross_weight']} characters")
        if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", v):
            raise ValueError("Must be a positive number, e.g. 12.5")
        try:
            if Decimal(v) <= 0:
                raise ValueError("Must be greater than 0")
        except InvalidOperation:
            raise ValueError("Must be a positive number")
        return v


class DeclarationRecordResponse(BaseModel):
    id: int
    customer_name: Optional[str]
    pan_number: Optional[str]
    aadhaar_number: Optional[str]
    transaction_no: Optional[str]
    mobile: Optional[str]
    article_description: Optional[str]
    gross_weight: Optional[str]
    purity: Optional[str]
    final_purchase_value: Optional[str]
    staff_name_id: Optional[str]
    outlet_name: Optional[str]
    transaction_date: Optional[datetime]
    was_corrected: int

    # Copied from the branch setup at save time (old rows have none).
    branch: Optional[str] = None
    short_form: Optional[str] = None

    # Full number stays in the DB; the API only returns the last 4 digits.
    @field_serializer("aadhaar_number")
    def _mask_aadhaar(self, v: Optional[str]) -> Optional[str]:
        if not v or len(v) < 4:
            return v
        return f"XXXX XXXX {v[-4:]}"

    # Stored as UTC without an offset (SQLite drops it). Return it with the
    # offset, e.g. "2026-12-14T09:19:42Z", so the frontend converts it to IST.
    @field_serializer("transaction_date")
    def _utc_date(self, v: Optional[datetime]) -> Optional[str]:
        if v is None:
            return None
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    class Config:
        from_attributes = True