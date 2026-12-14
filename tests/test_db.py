"""
Module: app/models/db.py, app/models/orm_models.py,
        app/services/document_service.create_declaration_record()

This does NOT need OCR or an image — it tests that a finalized record
(the kind an employee confirms after reviewing OCR output) actually
saves to SQLite and reads back correctly.

IMPORTANT: app/core/config.py requires a .env file with these vars
(none are in the zip, so create one first):

    outlet_id=1
    outlet_name=Pallithara Jewellers - Main Branch
    admin_email=test@example.com
    smtp_username=test@example.com
    smtp_password=dummy
    database_path=data/test_local.db

Usage:
    python tests/test_db.py
"""

import sys
import os
import types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# ---------------------------------------------------------------------------
# NOTE: app/services/document_service.py (renamed from the earlier
# "dcument_service.py" typo — nice catch by the dev) still does a top-level
# `from app.ocr.engine import run_ocr`. As of the engine.py lazy-load fix,
# this no longer forces PaddleOCR models to download/load at import time —
# only the `paddleocr` package itself needs to be installed for the import
# to succeed. That's a much smaller coupling than before, but this DB-only
# test still shouldn't need PaddleOCR installed at all to run, so we keep
# stubbing it out here for a fully isolated DB test.
# ---------------------------------------------------------------------------
if "paddleocr" not in sys.modules:
    stub = types.ModuleType("paddleocr")

    class _StubPaddleOCR:
        def __init__(self, *a, **k):
            pass

        def ocr(self, *a, **k):
            return [[]]

    stub.PaddleOCR = _StubPaddleOCR
    sys.modules["paddleocr"] = stub


def main():
    try:
        from app.models.db import Base, engine, SessionLocal
        from app.models import orm_models  # noqa: registers the table with Base
        from app.services.document_service import create_declaration_record
        from app.models.schemas import DeclarationRecordCreate
    except Exception as e:
        print(f"[FAIL] Could not import DB modules — likely missing .env / settings. Error:\n  {e}")
        print("\nCreate a .env file in the project root (see docstring in this file) and retry.")
        sys.exit(1)

    print("Creating tables (if not already present)...")
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        data = DeclarationRecordCreate(
            customer_name="Jaise Thomas",
            aadhaar_number="100000000004",
            pan_number=None,
            raw_ocr_customer_name="Jaise Thomas",
            raw_ocr_aadhaar_number="100000000004",
            raw_ocr_pan_number=None,
            confidence_scores={"customer_name": 0.95, "aadhaar_number": 0.97},
            transaction_no="TXN-TEST-001",
            mobile="9999999999",
            article_description="Gold chain, 22K",
            gross_weight="15.2g",
            purity="22K",
            final_purchase_value="95000",
            staff_name_id="STAFF-01",
        )

        print("Inserting a test declaration record...")
        record = create_declaration_record(db, data)
        print(f"  [ok] inserted with id={record.id}, was_corrected={record.was_corrected}")

        print("\nReading it back...")
        from app.models.orm_models import DeclarationRecord
        fetched = db.query(DeclarationRecord).filter(DeclarationRecord.id == record.id).first()
        assert fetched is not None, "record not found after insert"
        assert fetched.customer_name == "Jaise Thomas"
        assert fetched.aadhaar_number == "100000000004"
        assert fetched.outlet_name == record.outlet_name
        print(f"  [ok] read back: customer_name={fetched.customer_name!r}, "
              f"outlet_name={fetched.outlet_name!r}, transaction_date={fetched.transaction_date}")

        print("\nTesting was_corrected flag (simulating employee editing OCR output)...")
        data2 = data.model_copy(update={
            "customer_name": "Jaise T. Thomas",  # employee corrected a typo
            "transaction_no": "TXN-TEST-002",
        })
        record2 = create_declaration_record(db, data2)
        assert record2.was_corrected == 1, "was_corrected should be 1 when confirmed value != raw OCR value"
        print(f"  [ok] was_corrected correctly set to 1 when customer_name was edited by staff")

        print("\nAll DB checks PASSED.")

    finally:
        db.close()


if __name__ == "__main__":
    main()