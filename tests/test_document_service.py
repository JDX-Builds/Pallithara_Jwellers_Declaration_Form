"""
Module: app/services/document_service.py  (process_scanned_document)
This is the FULL pipeline: image bytes -> preprocess -> OCR -> field extraction.
This is the script that answers "add my Aadhaar image and see what gets extracted."

Requires: everything in requirements.txt PLUS paddleocr + paddlepaddle
          (pip install paddlepaddle paddleocr — missing from requirements.txt)

Usage:
    python tests/test_document_service.py /path/to/aadhaar_photo.jpg aadhaar
    python tests/test_document_service.py /path/to/pan_photo.jpg pan
"""

import sys
import os
import time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def main():
    if len(sys.argv) < 3:
        print("Usage: python tests/test_document_service.py <image_path> <aadhaar|pan>")
        sys.exit(1)

    path = sys.argv[1]
    document_type = sys.argv[2].lower().strip()

    if document_type not in ("aadhaar", "pan"):
        print(f"[FAIL] document_type must be 'aadhaar' or 'pan', got '{document_type}'")
        sys.exit(1)

    if not os.path.isfile(path):
        print(f"[FAIL] File not found: {path}")
        sys.exit(1)

    from app.services.document_service import process_scanned_document

    with open(path, "rb") as f:
        image_bytes = f.read()

    print(f"Processing {path} as '{document_type}'...")
    t0 = time.time()
    result = process_scanned_document(image_bytes, document_type)
    elapsed = time.time() - t0
    print(f"Done in {elapsed:.1f}s.\n")

    print("--- OCRExtractionResult ---")
    print(f"  document_type     : {result.document_type}")
    print(f"  customer_name      : {result.customer_name!r}")
    print(f"  aadhaar_number     : {result.aadhaar_number!r}")
    print(f"  pan_number         : {result.pan_number!r}")
    print(f"  confidence_scores  : {result.confidence_scores}")

    # --- Basic pass/fail checks against what THIS document type should produce ---
    print("\n--- Checks ---")
    if document_type == "aadhaar":
        ok_name = result.customer_name is not None
        ok_number = result.aadhaar_number is not None and len(result.aadhaar_number) == 12
        print(f"  [{'OK' if ok_name else 'FAIL'}] name was extracted")
        print(f"  [{'OK' if ok_number else 'FAIL'}] aadhaar_number extracted and is 12 digits")
        if result.pan_number:
            print("  [WARN] pan_number is set on an aadhaar scan — unexpected, check extract_fields()")
    else:  # pan
        ok_pan = result.pan_number is not None and len(result.pan_number) == 10
        print(f"  [{'OK' if ok_pan else 'FAIL'}] pan_number extracted and is 10 chars")
        if result.customer_name:
            print("  [WARN] customer_name is set on a pan scan — extract_fields() shouldn't do this")

    low_conf_fields = [k for k, v in result.confidence_scores.items() if v < 0.7]
    if low_conf_fields:
        print(f"  [NOTE] low-confidence fields (<0.70): {low_conf_fields} "
              f"— consider whether the UI should force manual review below this threshold")

    print("\nManually verify the values above against the actual card before trusting this result.")


if __name__ == "__main__":
    main()