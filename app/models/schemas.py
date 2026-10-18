import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.ocr.extract import verhoeff_checksum_valid

# ---------- Allowed patterns (English / ASCII only) ----------
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'\-]*$")
AADHAAR_RE = re.compile(r"^[2-9][0-9]{11}$")          # Aadhaar never starts with 0 or 1
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
MOBILE_RE = re.compile(r"^[6-9][0-9]{9}$")
TXN_RE = re.compile(r"^[A-Za-z0-9/_\-]{1,30}$")
STAFF_RE = re.compile(r"^[A-Za-z0-9 ._/\-]{1,50}$")
PURITY_RE = re.compile(r"^[A-Za-z0-9 .%]{1,12}$")
WEIGHT_RE = re.compile(r"^[0-9]+(\.[0-9]{1,3})?$")
AMOUNT_RE = re.compile(r"^[0-9]+(\.[0-9]{1,2})?$")

NIL_VALUES = {"NIL", "NA", "N/A", "NONE", "-"}


def _clean(value) -> Optional[str]:
    """Trim whitespace; blank becomes None."""
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _printable_ascii(text: str) -> bool:
    return all(32 <= ord(ch) <= 126 for ch in text)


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
    warnings: list[str] = [] 


class DeclarationRecordCreate(BaseModel):
    """
    Sent when employee finalizes/confirms a transaction record.
    Aadhaar is mandatory (name + aadhaar_number always required).
    PAN is optional — only present if the customer provided a PAN card.
    All text is English/ASCII only. Raw OCR fields are NOT validated:
    they are an audit copy of exactly what the OCR read.
    """
    # Confirmed values — required, since Aadhaar scan is mandatory
    customer_name: str
    aadhaar_number: str

    # Confirmed PAN — optional
    pan_number: Optional[str] = None

    # Raw OCR values, preserved for audit trail (stored as-is)
    raw_ocr_customer_name: str
    raw_ocr_aadhaar_number: str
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

    # ---------- Required fields ----------

    @field_validator("customer_name", mode="before")
    @classmethod
    def check_name(cls, v):
        v = re.sub(r"\s+", " ", str(v or "")).strip()
        if not v:
            raise ValueError("Customer name is required")
        if any(ch.isdigit() for ch in v):
            raise ValueError("Name cannot contain digits")
        if not NAME_RE.match(v):
            raise ValueError("Name must use English letters only (spaces, . ' - are allowed)")
        if len(v) < 2 or len(v) > 100:
            raise ValueError("Name must be between 2 and 100 characters")
        return v

    @field_validator("aadhaar_number", mode="before")
    @classmethod
    def check_aadhaar(cls, v):
        v = re.sub(r"[\s-]", "", str(v or ""))
        if not v:
            raise ValueError("Aadhaar number is required")
        if not (v.isascii() and v.isdigit()):
            raise ValueError("Aadhaar number must contain digits only")
        if len(v) != 12:
            raise ValueError("Aadhaar number must be exactly 12 digits")
        if not AADHAAR_RE.match(v):
            raise ValueError("Aadhaar number cannot start with 0 or 1")
        if not verhoeff_checksum_valid(v):
            raise ValueError("Aadhaar number is not valid (checksum failed) - please re-check the digits")
        return v

    # ---------- Optional fields (blank becomes None) ----------

    @field_validator("pan_number", mode="before")
    @classmethod
    def check_pan(cls, v):
        v = _clean(v)
        if v is None or v.upper() in NIL_VALUES:
            return None
        v = v.upper().replace(" ", "")
        if not PAN_RE.match(v):
            raise ValueError("PAN must be 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F)")
        return v

    @field_validator("mobile", mode="before")
    @classmethod
    def check_mobile(cls, v):
        v = _clean(v)
        if v is None:
            return None
        v = re.sub(r"[\s-]", "", v)
        if v.startswith("+91") and len(v) == 13:
            v = v[3:]
        elif v.startswith("91") and len(v) == 12:
            v = v[2:]
        elif v.startswith("0") and len(v) == 11:
            v = v[1:]
        if not MOBILE_RE.match(v):
            raise ValueError("Mobile must be a 10-digit number starting with 6, 7, 8 or 9")
        return v

    @field_validator("transaction_no", mode="before")
    @classmethod
    def check_transaction_no(cls, v):
        v = _clean(v)
        if v is None:
            return None
        if not TXN_RE.match(v):
            raise ValueError("Transaction number can only have English letters, digits, - _ / (max 30)")
        return v

    @field_validator("article_description", mode="before")
    @classmethod
    def check_description(cls, v):
        v = _clean(v)
        if v is None:
            return None
        if not _printable_ascii(v):
            raise ValueError("Description must use English characters only (no other languages or symbols like the rupee sign)")
        if len(v) > 200:
            raise ValueError("Description can be at most 200 characters")
        return v

    @field_validator("gross_weight", mode="before")
    @classmethod
    def check_weight(cls, v):
        v = _clean(v)
        if v is None:
            return None
        v = v.replace(" ", "")
        if not WEIGHT_RE.match(v) or float(v) <= 0:
            raise ValueError("Weight must be a positive number in grams (e.g. 12.5)")
        return v

    @field_validator("purity", mode="before")
    @classmethod
    def check_purity(cls, v):
        v = _clean(v)
        if v is None:
            return None
        v = v.upper()
        if not PURITY_RE.match(v) or not any(ch.isdigit() for ch in v):
            raise ValueError("Purity must have a number, e.g. 22K or 916 (English characters only)")
        return v

    @field_validator("final_purchase_value", mode="before")
    @classmethod
    def check_value(cls, v):
        v = _clean(v)
        if v is None:
            return None
        v = v.replace(",", "").replace(" ", "")
        if not AMOUNT_RE.match(v) or float(v) <= 0:
            raise ValueError("Purchase value must be a positive number only (no currency symbol)")
        return v

    @field_validator("staff_name_id", mode="before")
    @classmethod
    def check_staff(cls, v):
        v = _clean(v)
        if v is None:
            return None
        if not STAFF_RE.match(v):
            raise ValueError("Staff name/ID can only have English letters, digits, space . _ - / (max 50)")
        return v


class DeclarationRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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