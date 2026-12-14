"""
Module: app/main.py, app/routers/documents.py
This is NEW as of this round — the first time the backend is wired up as
an actual runnable API, rather than individual modules called directly.

Tests all 3 endpoints using FastAPI's TestClient, which runs the app
in-process (no need to separately start a server first).

Requires: fastapi, httpx (both already in requirements.txt)

Two ways to run:

1) Structural checks only (root endpoint, validation errors, 404s) —
   no image, no OCR, fast:
       python tests/test_api.py

2) Full check including the real /documents/scan endpoint against your
   Aadhaar photo:
       python tests/test_api.py D:\\path\\to\\aadhaar_photo.jpg
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_root_endpoint():
    resp = client.get("/")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("status") == "running"
    print(f"  [ok] GET / -> 200, {body}")


def test_scan_invalid_document_type():
    resp = client.post(
        "/documents/scan",
        files={"file": ("test.jpg", b"not a real image", "image/jpeg")},
        data={"document_type": "passport"},  # not aadhaar/pan
    )
    assert resp.status_code == 400, f"expected 400, got {resp.status_code}: {resp.text}"
    print(f"  [ok] POST /documents/scan with bad document_type -> 400 as expected")


def test_get_nonexistent_record():
    resp = client.get("/documents/999999")
    assert resp.status_code == 404, f"expected 404, got {resp.status_code}: {resp.text}"
    print(f"  [ok] GET /documents/999999 (doesn't exist) -> 404 as expected")


def test_save_and_fetch_record():
    payload = {
        "customer_name": "Jaise Thomas",
        "aadhaar_number": "200000000009",
        "pan_number": None,
        "raw_ocr_customer_name": "Jaise Thomas",
        "raw_ocr_aadhaar_number": "200000000009",
        "raw_ocr_pan_number": None,
        "confidence_scores": {"customer_name": 0.99, "aadhaar_number": 0.99},
        "transaction_no": "TXN-API-TEST-001",
        "mobile": "9999999999",
        "article_description": "Gold chain, 22K",
        "gross_weight": "15.2",
        "purity": "22K",
        "final_purchase_value": "95000",
        "staff_name_id": "STAFF-01",
    }
    resp = client.post("/documents/", json=payload)
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["customer_name"] == "Jaise Thomas"
    assert body["was_corrected"] == 0  # confirmed values match raw OCR values
    record_id = body["id"]
    print(f"  [ok] POST /documents/ -> 200, created record id={record_id}")

    resp2 = client.get(f"/documents/{record_id}")
    assert resp2.status_code == 200, resp2.text
    body2 = resp2.json()
    assert body2["id"] == record_id
    assert body2["customer_name"] == "Jaise Thomas"
    print(f"  [ok] GET /documents/{record_id} -> 200, fetched record matches what was saved")


def test_save_record_missing_required_field():
    # aadhaar_number is required by DeclarationRecordCreate — omit it
    payload = {
        "customer_name": "Jaise Thomas",
        "raw_ocr_customer_name": "Jaise Thomas",
        "raw_ocr_aadhaar_number": "200000000009",
    }
    resp = client.post("/documents/", json=payload)
    assert resp.status_code == 422, f"expected 422 (validation error), got {resp.status_code}: {resp.text}"
    print(f"  [ok] POST /documents/ missing required aadhaar_number -> 422 as expected")


def test_save_rejects_invalid_values():
    """Server-side validation (schemas.py): bad values must be refused with 422, not saved."""
    base = {
        "customer_name": "Jaise Thomas", "aadhaar_number": "200000000009", "pan_number": None,
        "raw_ocr_customer_name": "Jaise Thomas", "raw_ocr_aadhaar_number": "200000000009", "raw_ocr_pan_number": None,
        "confidence_scores": {}, "transaction_no": "TXN-VAL-001", "mobile": "9999999999",
        "article_description": "Gold chain", "gross_weight": "15.2", "purity": "22K",
        "final_purchase_value": "95000", "staff_name_id": "STAFF-01",
    }
    bad_cases = {
        "Aadhaar failing checksum": {"aadhaar_number": "234567890123"},
        "Aadhaar starting with 1": {"aadhaar_number": "123456789012"},
        "mobile starting with 5": {"mobile": "5999999999"},
        "mobile too short": {"mobile": "99999"},
        "weight with unit text": {"gross_weight": "15.2g"},
        "zero weight": {"gross_weight": "0"},
        "negative value": {"final_purchase_value": "-100"},
        "malformed PAN": {"pan_number": "ABC123"},
    }
    for label, change in bad_cases.items():
        resp = client.post("/documents/", json={**base, **change})
        assert resp.status_code == 422, f"{label}: expected 422, got {resp.status_code}: {resp.text[:150]}"
        print(f"  [ok] rejected: {label} -> 422")


def test_list_records():
    resp = client.get("/documents/")
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text[:150]}"
    ids = [r["id"] for r in resp.json()]
    assert ids == sorted(ids, reverse=True), "records should be newest first"
    print(f"  [ok] GET /documents/ -> 200, {len(ids)} record(s), newest first")


def test_scan_real_image(image_path, document_type):
    print(f"\nRunning real scan against {image_path} as '{document_type}' (this calls actual OCR, ~30-40s)...")
    with open(image_path, "rb") as f:
        resp = client.post(
            "/documents/scan",
            files={"file": (os.path.basename(image_path), f, "image/jpeg")},
            data={"document_type": document_type},
        )
    assert resp.status_code == 200, f"expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    print(f"  [ok] POST /documents/scan -> 200")
    print(f"       document_type    : {body.get('document_type')}")
    print(f"       customer_name    : {body.get('customer_name')}")
    print(f"       aadhaar_number   : {body.get('aadhaar_number')}")
    print(f"       pan_number       : {body.get('pan_number')}")
    print(f"       confidence_scores: {body.get('confidence_scores')}")
    print("\n  Manually verify these values against the actual card.")


if __name__ == "__main__":
    print("Running structural API tests (no image needed)...\n")
    tests = [
        test_root_endpoint,
        test_scan_invalid_document_type,
        test_get_nonexistent_record,
        test_save_and_fetch_record,
        test_save_record_missing_required_field,
        test_save_rejects_invalid_values,
        test_list_records,
    ]
    passed, failed = 0, 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            print(f"  [FAIL] {t.__name__}: {e}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed out of {len(tests)}")

    if len(sys.argv) >= 3:
        image_path, document_type = sys.argv[1], sys.argv[2]
        test_scan_real_image(image_path, document_type)
    elif len(sys.argv) == 2:
        test_scan_real_image(sys.argv[1], "aadhaar")
    else:
        print("\nTip: run again with an image to test the real /documents/scan endpoint:")
        print("     python tests/test_api.py D:\\path\\to\\aadhaar_photo.jpg aadhaar")
