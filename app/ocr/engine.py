from paddleocr import PaddleOCR
import numpy as np

# Loaded once when the app starts — reused across every request
_ocr_engine = PaddleOCR(use_angle_cls=True, lang='en')


def run_ocr(image: np.ndarray) -> list[dict]:
    """
    Runs OCR on a preprocessed image.
    Returns a list of {"text": str, "confidence": float} for each detected line.
    """
    result = _ocr_engine.ocr(image, cls=True)

    if not result or not result[0]:
        return []

    lines = []
    for line in result[0]:
        text = line[1][0]
        confidence = line[1][1]
        lines.append({"text": text, "confidence": confidence})

    return lines