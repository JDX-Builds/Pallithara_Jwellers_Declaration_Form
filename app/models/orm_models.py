# app/models/orm_models.py

from sqlalchemy import Column, Integer, String, Float, DateTime, JSON
from sqlalchemy.sql import func

from app.models.db import Base


class ExtractedDocument(Base):
    __tablename__ = "extracted_documents"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String, nullable=True)
    dob = Column(String, nullable=True)          
    gender = Column(String, nullable=True)
    aadhaar_number = Column(String, nullable=True)
    address = Column(String, nullable=True)

    raw_ocr_name = Column(String, nullable=True)
    raw_ocr_dob = Column(String, nullable=True)
    raw_ocr_gender = Column(String, nullable=True)
    raw_ocr_aadhaar_number = Column(String, nullable=True)
    raw_ocr_address = Column(String, nullable=True)

    confidence_scores = Column(JSON, nullable=True)

    outlet_id = Column(Integer, nullable=False)
    outlet_name = Column(String, nullable=False)
    was_corrected = Column(Integer, default=0)  

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())