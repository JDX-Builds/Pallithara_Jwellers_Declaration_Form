import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_serializer, field_validator, model_validator

from app.ocr.extract import verhoeff_checksum_valid

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
MOBILE_RE = re.compile(r"^[6-9][0-9]{9}$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
ACCOUNT_RE = re.compile(r"^[0-9]{9,18}$")
SHORT_FORM_RE = re.compile(r"^[A-Z]{2,6}$")
TXN_NO_RE = re.compile(r"^[A-Z]{2,6}[0-9]+$")


def ensure_ascii(v: str) -> str:
    if not all(32 <= ord(ch) <= 126 for ch in v):
        raise ValueError("Only English letters, digits and standard symbols are allowed")
    return v


def mask_tail(value: Optional[str], visible: int = 4) -> Optional[str]:
    """XXXXXXX8901 style mask: hide everything except the last digits."""
    if not value or len(value) <= visible:
        return value
    return "X" * (len(value) - visible) + value[-visible:]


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
        return v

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

    # Section 1: customer
    invoice_no: Optional[str] = None
    date_of_birth: Optional[date] = None
    address: Optional[str] = None

    # Section 2: ornament
    jewellery_type: Optional[str] = None
    net_weight: str

    # Section 3: testing / valuation
    testing_result: str
    gold_rate_per_gram: str
    applicable_rate_per_gram: str

    # Section 4: bank details
    bank_account_holder: str
    bank_name: str
    bank_account_number: str
    bank_ifsc: str

    # Section 5: ownership declaration
    declaration_accepted: bool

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
        "purity", "staff_name_id", "branch", "invoice_no", "address",
        "jewellery_type", "testing_result", "bank_account_holder", "bank_name",
    )
    @classmethod
    def _ascii_only(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        return ensure_ascii(v)

    @field_validator("testing_result", "bank_account_holder", "bank_name")
    @classmethod
    def _required_text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("This field is required")
        if len(v) > 200:
            raise ValueError("Too long (max 200 characters)")
        return v

    @field_validator("address")
    @classmethod
    def _check_address(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if len(v) > 300:
            raise ValueError("Address is too long (max 300 characters)")
        return v

    @field_validator("transaction_no")
    @classmethod
    def _check_txn_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not TXN_NO_RE.fullmatch(v):
            raise ValueError("Transaction number must look like KNR1001")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def _check_dob(cls, v: Optional[date]) -> Optional[date]:
        if v is not None and not (date(1900, 1, 1) <= v <= date.today()):
            raise ValueError("Date of birth is not a valid past date")
        return v

    @field_validator("net_weight", "gold_rate_per_gram", "applicable_rate_per_gram")
    @classmethod
    def _required_positive_number(cls, v: str) -> str:
        v = v.strip()
        if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", v) or Decimal(v) <= 0:
            raise ValueError("Must be a number greater than 0, e.g. 12.5")
        return v

    @field_validator("bank_account_number")
    @classmethod
    def _check_account_number(cls, v: str) -> str:
        v = re.sub(r"[\s-]", "", v)
        if not ACCOUNT_RE.fullmatch(v):
            raise ValueError("Bank account number must be 9 to 18 digits")
        return v

    @field_validator("bank_ifsc")
    @classmethod
    def _check_ifsc(cls, v: str) -> str:
        v = v.strip().upper()
        if not IFSC_RE.fullmatch(v):
            raise ValueError("IFSC must look like SBIN0001234")
        return v

    @field_validator("declaration_accepted")
    @classmethod
    def _must_accept(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError("The declaration must be accepted")
        return v

    @model_validator(mode="after")
    def _net_not_above_gross(self):
        if not self.gross_weight:
            raise ValueError("gross_weight is required when net_weight is given")
        if Decimal(self.net_weight) > Decimal(self.gross_weight):
            raise ValueError("net_weight cannot be greater than gross_weight")
        return self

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

    # Added with the one-page form. Old rows have none of these, hence Optional.
    branch: Optional[str] = None
    short_form: Optional[str] = None
    invoice_no: Optional[str] = None
    date_of_birth: Optional[date] = None
    address: Optional[str] = None
    jewellery_type: Optional[str] = None
    net_weight: Optional[str] = None
    testing_result: Optional[str] = None
    gold_rate_per_gram: Optional[str] = None
    applicable_rate_per_gram: Optional[str] = None
    bank_account_holder: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_ifsc: Optional[str] = None
    declaration_accepted: Optional[bool] = None

    # Full numbers stay in the DB; the API only returns the last 4 digits.
    @field_serializer("aadhaar_number")
    def _mask_aadhaar(self, v: Optional[str]) -> Optional[str]:
        if not v or len(v) < 4:
            return v
        return f"XXXX XXXX {v[-4:]}"

    @field_serializer("bank_account_number")
    def _mask_account(self, v: Optional[str]) -> Optional[str]:
        return mask_tail(v)

    class Config:
        from_attributes = True