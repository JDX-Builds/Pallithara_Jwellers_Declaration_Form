import re


def verhoeff_checksum_valid(aadhaar_number: str) -> bool:
    """Validates an Aadhaar number using the Verhoeff checksum algorithm."""
    d = [
        [0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],
        [3,4,0,1,2,8,9,5,6,7],[4,0,1,2,3,9,5,6,7,8],[5,9,8,7,6,0,4,3,2,1],
        [6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],[8,7,6,5,9,3,2,1,0,4],
        [9,8,7,6,5,4,3,2,1,0]
    ]
    p = [
        [0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],
        [8,9,1,6,0,4,3,5,2,7],[9,4,5,3,1,2,6,8,7,0],[4,2,8,6,5,7,3,9,0,1],
        [2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]
    ]

    digits = [int(x) for x in reversed(str(aadhaar_number))]
    c = 0
    for i, digit in enumerate(digits):
        c = d[c][p[i % 8][digit]]
    return c == 0


def extract_aadhaar_number(ocr_lines: list[dict]) -> tuple[str | None, float]:
    """Finds an Aadhaar number pattern (XXXX XXXX XXXX) in OCR output."""
    pattern = re.compile(r"\d{4}\s?\d{4}\s?\d{4}")

    for line in ocr_lines:
        match = pattern.search(line["text"])
        if match:
            number = match.group().replace(" ", "")
            if verhoeff_checksum_valid(number):
                return number, line["confidence"]
    return None, 0.0


def extract_pan_number(ocr_lines: list[dict]) -> tuple[str | None, float]:
    """Finds a PAN number pattern (5 letters, 4 digits, 1 letter) in OCR output."""
    pattern = re.compile(r"[A-Z]{5}\d{4}[A-Z]{1}")

    for line in ocr_lines:
        cleaned = line["text"].upper().replace(" ", "")
        match = pattern.search(cleaned)
        if match:
            return match.group(), line["confidence"]
    return None, 0.0


# Shared across both extraction paths so name candidates are filtered consistently
NAME_SKIP_WORDS = ["government", "india", "income tax", "unique identification", "authority", "male", "female"]

NAME_MIN_CONFIDENCE = 0.90      # below this, a name is treated as unreadable (returned as None)
NAME_REVIEW_CONFIDENCE = 0.97   # between the two: accepted, but flagged "please double-check"
NAME_CHARS_RE = re.compile(r"^[A-Za-z][A-Za-z .'\-]*$")


def _looks_like_name(text: str, confidence: float) -> bool:
    """
    A name candidate must be read confidently, use only English letters (plus space . ' -),
    and contain a capital letter (Aadhaar prints names in Title Case or ALL CAPS,
    so an all-lowercase string such as 'ecooew' is OCR noise, not a name).
    """
    if confidence < NAME_MIN_CONFIDENCE:
        return False
    if not NAME_CHARS_RE.match(text):
        return False
    if not any(ch.isupper() for ch in text):
        return False
    return True


def extract_name(ocr_lines: list[dict], document_type: str) -> tuple[str | None, float]:
    """
    Anchored extraction: Aadhaar layout reliably places the customer's name
    directly above the DOB line. We locate DOB first (easy to detect via
    date pattern or label), then take the nearest valid line above it.
    Falls back to a full-scan heuristic only if no DOB line is found.
    Returns (None, 0.0) when nothing passes the quality check, so staff are
    asked to type the name instead of being handed a wrong one.
    """
    dob_pattern = re.compile(r"\d{2}[/-]\d{2}[/-]\d{4}")
    dob_label_words = ["dob", "year of birth", "date of birth"]

    dob_index = None
    for i, line in enumerate(ocr_lines):
        text = line["text"].strip().lower()
        if dob_pattern.search(text) or any(word in text for word in dob_label_words):
            dob_index = i
            break

    if dob_index is not None and dob_index > 0:
        for i in range(dob_index - 1, -1, -1):
            text = ocr_lines[i]["text"].strip()
            lowered = text.lower()
            if len(text) < 3:
                continue
            if any(word in lowered for word in NAME_SKIP_WORDS):
                continue
            if not _looks_like_name(text, ocr_lines[i]["confidence"]):
                continue
            return text, ocr_lines[i]["confidence"]

    # Fallback: full-scan heuristic, used only if DOB wasn't found at all
    for line in ocr_lines:
        text = line["text"].strip()
        lowered = text.lower()
        if len(text) < 3:
            continue
        if any(word in lowered for word in NAME_SKIP_WORDS):
            continue
        if not _looks_like_name(text, line["confidence"]):
            continue
        return text, line["confidence"]

    return None, 0.0


def extract_fields(ocr_lines: list[dict], document_type: str) -> dict:
    """
    Master extraction function.
    document_type = 'aadhaar' -> mandatory, extracts customer_name + aadhaar_number
    document_type = 'pan'     -> optional, extracts pan_number only
                                  (name always comes from Aadhaar, not re-extracted here)
    'warnings' lists anything the staff member needs to fix or double-check.
    """
    result = {
        "customer_name": None,
        "pan_number": None,
        "aadhaar_number": None,
        "confidence_scores": {},
        "warnings": [],
    }

    if document_type == "aadhaar":
        name, name_conf = extract_name(ocr_lines, document_type)
        result["customer_name"] = name
        result["confidence_scores"]["customer_name"] = name_conf
        if name is None:
            result["warnings"].append("Name could not be read reliably - please type it in from the card.")
        elif name_conf < NAME_REVIEW_CONFIDENCE:
            result["warnings"].append("Name was read with low confidence - please double-check it.")

        number, conf = extract_aadhaar_number(ocr_lines)
        result["aadhaar_number"] = number
        result["confidence_scores"]["aadhaar_number"] = conf
        if number is None:
            result["warnings"].append(
                "Aadhaar number not found - retake the photo (card flat, well lit, filling the frame) or type it in."
            )

    elif document_type == "pan":
        number, conf = extract_pan_number(ocr_lines)
        result["pan_number"] = number
        result["confidence_scores"]["pan_number"] = conf
        if number is None:
            result["warnings"].append("PAN number not found - retake the photo or leave PAN blank.")

    return result