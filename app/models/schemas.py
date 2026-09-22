from pydantic import BaseModel
from datetime import datetime
from typing import Optional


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