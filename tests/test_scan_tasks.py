"""
Module: POST /documents/scan/start, GET /documents/scan/status/{task_id},
        app/services/task_service.py   (updation branch)

The point of this feature: the user uploads the Aadhaar, OCR runs in the
background, and the user can keep filling in other details meanwhile.
So this test checks three things:
  1. /scan/start returns IMMEDIATELY (not after ~35s of OCR)
  2. other endpoints still respond while OCR is running
  3. polling /scan/status eventually returns the correct extracted fields

Usage:
    python tests/test_scan_tasks.py                          (error-case checks only, no image)
    python tests/test_scan_tasks.py D:\\path\\aadhaar.jpeg     (full check with real OCR)
"""

import sys
import os
import time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  -- {detail}" if detail else ""))


def error_cases():
    print("Error-case checks (no OCR needed)...")
    fake = ("x.jpg", b"not an image", "image/jpeg")
    r = client.post("/documents/scan/start", files={"file": fake}, data={"document_type": "passport"})
    check("start with invalid document_type -> 400", r.status_code == 400, f"got {r.status_code}")
    r = client.post("/documents/scan/start", data={"document_type": "aadhaar"})
    check("start with no file -> 422", r.status_code == 422, f"got {r.status_code}")
    r = client.get("/documents/scan/status/this-id-does-not-exist")
    check("status with unknown task id -> 404", r.status_code == 404, f"got {r.status_code}")


def full_flow(image_path, document_type="aadhaar", max_wait=150):
    print(f"\nFull background-scan flow with {image_path} ({document_type})...")
    with open(image_path, "rb") as f:
        img = f.read()
    name = os.path.basename(image_path)

    t0 = time.time()
    r = client.post("/documents/scan/start",
                    files={"file": (name, img, "image/jpeg")},
                    data={"document_type": document_type})
    start_secs = time.time() - t0
    check("start returns 202", r.status_code == 202, f"got {r.status_code}: {r.text[:120]}")
    if r.status_code != 202:
        return
    body = r.json()
    task_id = body.get("task_id")
    check("start returns a task_id and status 'processing'",
          bool(task_id) and body.get("status") == "processing", str(body))
    check("start returned quickly (< 3s, i.e. did NOT wait for OCR)",
          start_secs < 3, f"{start_secs:.2f}s")
    check("start response contains no extracted data",
          "customer_name" not in body and "aadhaar_number" not in body)

    # While OCR runs, other parts of the app must stay usable (the whole point).
    t1 = time.time()
    r2 = client.get("/")
    root_secs = time.time() - t1
    check("GET / responds while OCR is running", r2.status_code == 200, f"{root_secs:.2f}s")
    first = client.get(f"/documents/scan/status/{task_id}").json()
    check("status is 'processing' right after start", first.get("status") == "processing",
          f"status={first.get('status')}")

    # Poll until done
    print(f"  ...polling every 3s (real OCR takes ~35s on CPU)...")
    final = first
    while time.time() - t0 < max_wait:
        final = client.get(f"/documents/scan/status/{task_id}").json()
        if final.get("status") != "processing":
            break
        time.sleep(3)
    total = time.time() - t0
    check("task finished (not stuck in 'processing')", final.get("status") in ("completed", "failed"),
          f"status={final.get('status')} after {total:.0f}s")
    check("task status is 'completed'", final.get("status") == "completed",
          f"error={final.get('error')}")

    if final.get("status") == "completed":
        res = final.get("result", {})
        print("\n  Extracted result:")
        print(f"     customer_name  : {res.get('customer_name')}")
        print(f"     aadhaar_number : {res.get('aadhaar_number')}")
        print(f"     pan_number     : {res.get('pan_number')}")
        print(f"     confidence     : {res.get('confidence_scores')}")
        check("result has a name and (for aadhaar) a 12-digit number",
              bool(res.get("customer_name")) and (document_type != "aadhaar" or len(res.get("aadhaar_number") or "") == 12))
        print("\n  Manually verify the values above against the real card.")

    # A second poll of the same finished task should still work (until it expires)
    again = client.get(f"/documents/scan/status/{task_id}")
    check("finished task can be polled again (until expiry)", again.status_code == 200, f"got {again.status_code}")


if __name__ == "__main__":
    error_cases()
    if len(sys.argv) >= 2:
        full_flow(sys.argv[1], sys.argv[2] if len(sys.argv) >= 3 else "aadhaar")
    else:
        print("\nTip: run with an image for the full check:  python tests/test_scan_tasks.py D:\\palli\\aadhaar_test.jpeg")
    print(f"\n{sum(results)} passed, {len(results) - sum(results)} failed out of {len(results)}")
