import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Optional

from pydantic import BaseModel, field_validator

from app.ocr.extract import verhoeff_checksum_valid

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
MOBILE_RE = re.compile(r"^[6-9][0-9]{9}$")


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
    """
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
        "purity", "staff_name_id",
    )
    @classmethod
    def _ascii_only(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not all(32 <= ord(ch) <= 126 for ch in v):
            raise ValueError("Only English letters, digits and standard symbols are allowed")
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

    class Config:
        from_attributes = True