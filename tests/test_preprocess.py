"""
Module: app/ocr/preprocess.py
Requires: opencv-python, numpy  (pip install opencv-python numpy)

Two ways to run:

1) With NO real image (sanity check the functions don't crash, using a
   generated synthetic "card"):
       python tests/test_preprocess.py

2) With YOUR Aadhaar photo, to visually inspect the cleaned-up output
   before it goes to OCR:
       python tests/test_preprocess.py /path/to/your_aadhaar_photo.jpg

   This writes two files next to the input so you can eyeball them:
       <name>_deskewed.png
       <name>_final_preprocessed.png
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
import cv2

from app.ocr.preprocess import (
    load_image_from_bytes,
    deskew,
    denoise,
    preprocess_pipeline,
)


def make_synthetic_card_bytes(angle_deg=7):
    """Builds a simple white rectangle with black text-like blocks, rotated
    slightly, and returns it encoded as JPEG bytes — stands in for a photo
    of a card when you don't want to use a real Aadhaar image."""
    img = np.full((400, 640, 3), 255, dtype=np.uint8)
    cv2.rectangle(img, (60, 60), (580, 340), (0, 0, 0), 3)
    cv2.putText(img, "SAMPLE CARD", (90, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    cv2.putText(img, "1234 5678 9012", (90, 220), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)

    h, w = img.shape[:2]
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    rotated = cv2.warpAffine(img, matrix, (w, h), borderValue=(255, 255, 255))

    ok, buf = cv2.imencode(".jpg", rotated)
    assert ok
    return buf.tobytes()


def run_with_synthetic_image():
    print("Running with a synthetic generated card (no real image supplied)...")
    image_bytes = make_synthetic_card_bytes()

    img = load_image_from_bytes(image_bytes)
    assert img is not None, "load_image_from_bytes returned None"
    print(f"  [ok] loaded image, shape={img.shape}")

    deskewed = deskew(img)
    assert deskewed.shape == img.shape
    print(f"  [ok] deskew ran, shape={deskewed.shape}")

    denoised = denoise(deskewed)
    assert denoised.shape == deskewed.shape
    print(f"  [ok] denoise ran, shape={denoised.shape}")

    final = preprocess_pipeline(image_bytes)
    assert final is not None
    print(f"  [ok] full preprocess_pipeline ran, shape={final.shape}")
    print("\nSynthetic sanity check PASSED.")


def run_with_real_image(path):
    print(f"Running against real image: {path}")
    with open(path, "rb") as f:
        image_bytes = f.read()

    img = load_image_from_bytes(image_bytes)
    if img is None:
        print("  [FAIL] cv2 could not decode this file — is it a valid image "
              "(jpg/png)? Check the file isn't corrupted or in an unsupported format.")
        return

    print(f"  [ok] loaded, shape={img.shape}")

    deskewed = deskew(img)
    base, ext = os.path.splitext(path)
    cv2.imwrite(f"{base}_deskewed.png", deskewed)
    print(f"  [ok] deskewed -> saved {base}_deskewed.png (open it and check it's straight)")

    final = preprocess_pipeline(image_bytes)
    cv2.imwrite(f"{base}_final_preprocessed.png", final)
    print(f"  [ok] full pipeline -> saved {base}_final_preprocessed.png "
          f"(this is exactly what gets handed to OCR — check text is still legible)")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_with_real_image(sys.argv[1])
    else:
        run_with_synthetic_image()
        print("\nTip: run again with a real photo to visually check deskew/denoise quality:")
        print("     python tests/test_preprocess.py /path/to/aadhaar_photo.jpg")
