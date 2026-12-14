"""
Module: app/ocr/engine.py
Requires: paddleocr, paddlepaddle  (NOT in requirements.txt — flag this to your dev:
          pip install paddlepaddle paddleocr)

This is a REAL image test — mock text can't be fed through PaddleOCR, so you
need an actual photo of a card. First run will download PaddleOCR's model
weights (needs internet, one-time).

Usage:
    python tests/test_ocr_engine.py /path/to/your_aadhaar_photo.jpg
"""

import sys
import os
import time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def main():
    if len(sys.argv) < 2:
        print("Usage: python tests/test_ocr_engine.py /path/to/image.jpg")
        sys.exit(1)

    path = sys.argv[1]
    if not os.path.isfile(path):
        print(f"[FAIL] File not found: {path}")
        sys.exit(1)

    from app.ocr.preprocess import preprocess_pipeline
    from app.ocr.engine import run_ocr

    with open(path, "rb") as f:
        image_bytes = f.read()

    print("Preprocessing image...")
    processed = preprocess_pipeline(image_bytes)

    print("Loading PaddleOCR engine (first run downloads model weights, be patient)...")
    t0 = time.time()
    lines = run_ocr(processed)
    elapsed = time.time() - t0

    print(f"\nOCR finished in {elapsed:.1f}s. Detected {len(lines)} line(s):\n")
    if not lines:
        print("  [WARN] No text detected at all. Check: image not blank/too dark, "
              "card fills a reasonable portion of the frame, and preprocessing "
              "output looks legible (run test_preprocess.py on this same image first).")
    for i, line in enumerate(lines, 1):
        print(f"  {i:2d}. \"{line['text']}\"   (confidence={line['confidence']:.3f})")

    low_conf = [l for l in lines if l["confidence"] < 0.7]
    if low_conf:
        print(f"\n  [NOTE] {len(low_conf)} line(s) came back with confidence < 0.70 — "
              f"these are the ones most likely to feed bad data into extract.py.")


if __name__ == "__main__":
    main()
