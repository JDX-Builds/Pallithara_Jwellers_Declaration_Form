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


def extract_name(ocr_lines: list[dict], document_type: str) -> tuple[str | None, float]:
    """
    Heuristic name extraction — Aadhaar typically shows name near the top,
    as one of the first clean text lines that isn't a label like 'Government of India'.
    This is intentionally simple to start; we'll refine against real samples.
    """
    skip_words = ["government", "india", "income tax", "unique identification", "authority"]

    for line in ocr_lines:
        text = line["text"].strip()
        lowered = text.lower()
        if len(text) < 3:
            continue
        if any(word in lowered for word in skip_words):
            continue
        if any(char.isdigit() for char in text):
            continue
        return text, line["confidence"]

    return None, 0.0


def extract_fields(ocr_lines: list[dict], document_type: str) -> dict:
    """
    Master extraction function.
    document_type = 'aadhaar' -> mandatory, extracts customer_name + aadhaar_number
    document_type = 'pan'     -> optional, extracts pan_number only
                                  (name always comes from Aadhaar, not re-extracted here)
    """
    result = {
        "customer_name": None,
        "pan_number": None,
        "aadhaar_number": None,
        "confidence_scores": {}
    }

    if document_type == "aadhaar":
        name, name_conf = extract_name(ocr_lines, document_type)
        result["customer_name"] = name
        result["confidence_scores"]["customer_name"] = name_conf

        number, conf = extract_aadhaar_number(ocr_lines)
        result["aadhaar_number"] = number
        result["confidence_scores"]["aadhaar_number"] = conf

    elif document_type == "pan":
        number, conf = extract_pan_number(ocr_lines)
        result["pan_number"] = number
        result["confidence_scores"]["pan_number"] = conf

    return result