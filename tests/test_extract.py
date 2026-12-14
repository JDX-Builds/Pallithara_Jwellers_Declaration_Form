"""
Module: app/ocr/extract.py
Run:    python -m pytest tests/test_extract.py -v
        (or just: python tests/test_extract.py)

No image and no PaddleOCR needed — this module is pure regex/logic,
so we test it with mock OCR output ({"text": ..., "confidence": ...} lines),
same shape as what app/ocr/engine.run_ocr() returns.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.ocr.extract import (
    verhoeff_checksum_valid,
    extract_aadhaar_number,
    extract_pan_number,
    extract_name,
    extract_fields,
)

# A few synthetic 12-digit numbers that pass the Verhoeff checksum, generated
# for testing only (NOT real Aadhaar numbers).
VALID_CHECKSUM_NUM = "100000000004"
INVALID_CHECKSUM_NUM = "123456789012"  # confirmed to fail the checksum


def test_verhoeff_valid():
    assert verhoeff_checksum_valid(VALID_CHECKSUM_NUM) is True


def test_verhoeff_invalid():
    assert verhoeff_checksum_valid(INVALID_CHECKSUM_NUM) is False


def test_extract_aadhaar_number_found_with_spaces():
    lines = [{"text": f"{VALID_CHECKSUM_NUM[:4]} {VALID_CHECKSUM_NUM[4:8]} {VALID_CHECKSUM_NUM[8:]}", "confidence": 0.97}]
    number, conf = extract_aadhaar_number(lines)
    assert number == VALID_CHECKSUM_NUM
    assert conf == 0.97


def test_extract_aadhaar_number_rejects_bad_checksum():
    lines = [{"text": INVALID_CHECKSUM_NUM, "confidence": 0.9}]
    number, conf = extract_aadhaar_number(lines)
    assert number is None
    assert conf == 0.0


def test_extract_aadhaar_number_skips_junk_then_finds_real():
    # simulate OCR picking up an unrelated 12-digit-looking number first
    # (e.g. a phone number split oddly) before the real Aadhaar line
    lines = [
        {"text": "Enrolment No: 1234/56789/01234", "confidence": 0.6},
        {"text": VALID_CHECKSUM_NUM, "confidence": 0.95},
    ]
    number, conf = extract_aadhaar_number(lines)
    assert number == VALID_CHECKSUM_NUM


def test_extract_pan_number_found():
    lines = [{"text": "Permanent Account Number", "confidence": 0.9},
             {"text": "ABCDE1234F", "confidence": 0.93}]
    number, conf = extract_pan_number(lines)
    assert number == "ABCDE1234F"
    assert conf == 0.93


def test_extract_pan_number_lowercase_and_spaced():
    # OCR sometimes lowercases or inserts stray spaces
    lines = [{"text": "abcde 1234 f", "confidence": 0.8}]
    number, conf = extract_pan_number(lines)
    assert number == "ABCDE1234F"


def test_extract_pan_number_none_found():
    lines = [{"text": "no pan on this card", "confidence": 0.5}]
    number, conf = extract_pan_number(lines)
    assert number is None
    assert conf == 0.0


def test_extract_name_skips_header_and_digit_lines():
    lines = [
        {"text": "Government of India", "confidence": 0.99},
        {"text": "Jaise Thomas", "confidence": 0.95},
        {"text": "DOB: 01/01/2000", "confidence": 0.9},
    ]
    name, conf = extract_name(lines, "aadhaar")
    assert name == "Jaise Thomas"
    assert conf == 0.95


def test_extract_name_fixed_no_longer_grabs_gender_label():
    """
    UPDATE: this used to document a bug (MALE was returned instead of the
    real name). The dev added 'male'/'female' to skip_words, which fixes
    the fallback heuristic path. Confirmed fixed as of the DOB-anchoring
    update.
    """
    lines = [
        {"text": "Government of India", "confidence": 0.99},
        {"text": "MALE", "confidence": 0.85},
        {"text": "Jaise Thomas", "confidence": 0.95},
    ]
    name, conf = extract_name(lines, "aadhaar")
    assert name == "Jaise Thomas"


def test_extract_name_dob_anchor_now_applies_skip_words():
    """
    UPDATE: this used to document a real bug — the DOB-anchored path
    would grab a label/header line (e.g. 'MALE') sitting directly above
    the DOB line, because it wasn't checked against the skip-word list.
    The dev fixed this by sharing one NAME_SKIP_WORDS list across both
    the DOB-anchored path and the fallback heuristic. Confirmed fixed.
    """
    lines = [
        {"text": "Government of India", "confidence": 0.99},
        {"text": "MALE", "confidence": 0.85},          # sits directly above DOB
        {"text": "DOB: 01/01/2000", "confidence": 0.9},
        {"text": "Jaise Thomas", "confidence": 0.95},   # the real name
    ]
    name, conf = extract_name(lines, "aadhaar")
    assert name == "Jaise Thomas"
    assert conf == 0.95


def test_extract_name_none_when_nothing_usable():
    lines = [{"text": "Government of India", "confidence": 0.9}]
    name, conf = extract_name(lines, "aadhaar")
    assert name is None
    assert conf == 0.0


def test_extract_fields_aadhaar_full():
    lines = [
        {"text": "Government of India", "confidence": 0.99},
        {"text": "Jaise Thomas", "confidence": 0.95},
        {"text": VALID_CHECKSUM_NUM, "confidence": 0.97},
    ]
    result = extract_fields(lines, "aadhaar")
    assert result["customer_name"] == "Jaise Thomas"
    assert result["aadhaar_number"] == VALID_CHECKSUM_NUM
    assert result["pan_number"] is None
    assert result["confidence_scores"]["customer_name"] == 0.95
    assert result["confidence_scores"]["aadhaar_number"] == 0.97


def test_extract_fields_pan_only():
    lines = [{"text": "ABCDE1234F", "confidence": 0.9}]
    result = extract_fields(lines, "pan")
    assert result["pan_number"] == "ABCDE1234F"
    assert result["customer_name"] is None
    assert result["aadhaar_number"] is None


def test_extract_fields_aadhaar_missing_number():
    lines = [{"text": "Jaise Thomas", "confidence": 0.9}]
    result = extract_fields(lines, "aadhaar")
    assert result["customer_name"] == "Jaise Thomas"
    assert result["aadhaar_number"] is None
    assert result["confidence_scores"]["aadhaar_number"] == 0.0


if __name__ == "__main__":
    # allow `python tests/test_extract.py` without pytest installed
    import inspect
    mod = sys.modules[__name__]
    tests = [f for name, f in inspect.getmembers(mod, inspect.isfunction) if name.startswith("test_")]
    passed, failed = 0, 0
    for t in tests:
        try:
            t()
            print(f"PASS  {t.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"FAIL  {t.__name__}: {e}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed out of {len(tests)}")