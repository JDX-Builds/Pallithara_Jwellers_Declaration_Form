from paddleocr import PaddleOCR
import numpy as np

_ocr_engine = None


def _get_engine():
    """Lazy-loads the OCR engine on first use, not at import time."""
    global _ocr_engine
    if _ocr_engine is None:
        _ocr_engine = PaddleOCR(use_textline_orientation=True, lang='en')
    return _ocr_engine


def run_ocr(image: np.ndarray) -> list[dict]:
    """
    Runs OCR on a preprocessed image.
    Returns a list of {"text": str, "confidence": float} for each detected line.
    """
    engine = _get_engine()
    result = engine.ocr(image)

    if not result:
        return []

    page = result[0]
    lines = []

    # PaddleOCR 3.x returns a dict with rec_texts / rec_scores
    if isinstance(page, dict) and "rec_texts" in page:
        texts = page.get("rec_texts", [])
        scores = page.get("rec_scores", [])
        for text, score in zip(texts, scores):
            lines.append({"text": text, "confidence": score})
    else:
        # Fallback: old 2.x list format, in case the library version changes again
        for line in page:
            text = line[1][0]
            confidence = line[1][1]
            lines.append({"text": text, "confidence": confidence})

    return lines