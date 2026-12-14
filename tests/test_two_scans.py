"""
Module: POST /documents/scan/start + GET /documents/scan/status/{task_id}
Scenario: the employee uploads the Aadhaar AND the PAN one after the other, without
waiting for the first scan to finish (the new "keep working while OCR runs" workflow).

Checks:
  - both scans start immediately (each call returns a task_id in about a second)
  - both finish, each with the right kind of result
        aadhaar -> customer_name + 12-digit aadhaar_number, no pan_number
        pan     -> 10-character pan_number, no customer_name / aadhaar_number
  - how long each took, and whether the second one finished inside the timeout
    (OCR runs one job at a time, so the PAN scan waits for the Aadhaar scan)

Optional 'mismatch' check: send the AADHAAR image labelled as 'pan'. The system should
finish without crashing; this shows what an employee gets if they pick the wrong type.

Usage:
    python tests/test_two_scans.py D:\\path\\aadhaar.jpeg D:\\path\\pan.jpeg
    python tests/test_two_scans.py D:\\path\\aadhaar.jpeg D:\\path\\pan.jpeg mismatch
"""

import sys
import os
import time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings

client = TestClient(app)
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f"  -- {detail}" if detail else ""))


def start(path, doc_type):
    with open(path, "rb") as f:
        data = f.read()
    t = time.time()
    r = client.post("/documents/scan/start",
                    files={"file": (os.path.basename(path), data, "image/jpeg")},
                    data={"document_type": doc_type})
    return r, time.time() - t


def wait_for_all(tasks, t0, max_wait=300):
    """tasks: {label: task_id}. Polls until all are done; returns {label: (status_body, seconds_since_t0)}"""
    done = {}
    while len(done) < len(tasks) and time.time() - t0 < max_wait:
        for label, tid in tasks.items():
            if label in done:
                continue
            body = client.get(f"/documents/scan/status/{tid}").json()
            if body.get("status") != "processing":
                done[label] = (body, time.time() - t0)
                print(f"  ... {label} finished ({body.get('status')}) after {done[label][1]:.0f}s")
        time.sleep(2)
    return done


def main(aadhaar_path, pan_path, mismatch=False):
    for p in (aadhaar_path, pan_path):
        if not os.path.isfile(p):
            print(f"File not found: {p}")
            sys.exit(1)

    print("Starting the Aadhaar scan, then immediately the PAN scan...")
    t0 = time.time()
    ra, sa = start(aadhaar_path, "aadhaar")
    rp, sp = start(pan_path, "pan")
    check("Aadhaar start -> 202", ra.status_code == 202, f"got {ra.status_code}: {ra.text[:100]}")
    check("PAN start -> 202", rp.status_code == 202, f"got {rp.status_code}: {rp.text[:100]}")
    if ra.status_code != 202 or rp.status_code != 202:
        return
    check("both start calls returned quickly (< 3s each)", sa < 3 and sp < 3, f"{sa:.2f}s and {sp:.2f}s")
    ta, tp = ra.json()["task_id"], rp.json()["task_id"]
    check("the two scans got different task ids", ta != tp)

    first_b = client.get(f"/documents/scan/status/{tp}").json()
    check("PAN scan is 'processing' (queued) right after starting", first_b.get("status") == "processing",
          f"status={first_b.get('status')}")

    print("\nWaiting for both scans (real OCR: roughly 35s each, the first one slower while models load)...")
    done = wait_for_all({"aadhaar": ta, "pan": tp}, t0)
    check("both scans finished", len(done) == 2, f"{len(done)}/2 finished")
    if len(done) < 2:
        return

    (ba, secs_a), (bp, secs_p) = done["aadhaar"], done["pan"]
    check("Aadhaar scan completed", ba.get("status") == "completed", f"error={ba.get('error')}")
    check("PAN scan completed", bp.get("status") == "completed", f"error={bp.get('error')}")

    ra_res, rp_res = ba.get("result") or {}, bp.get("result") or {}
    print("\n  Aadhaar result:", {k: ra_res.get(k) for k in ("customer_name", "aadhaar_number", "pan_number")})
    print("  PAN result    :", {k: rp_res.get(k) for k in ("customer_name", "aadhaar_number", "pan_number")})
    check("Aadhaar result: name + 12-digit number, no PAN",
          bool(ra_res.get("customer_name")) and len(ra_res.get("aadhaar_number") or "") == 12 and not ra_res.get("pan_number"))
    check("PAN result: 10-character PAN, no name / Aadhaar number",
          len(rp_res.get("pan_number") or "") == 10 and not rp_res.get("customer_name") and not rp_res.get("aadhaar_number"))

    print(f"\n  Aadhaar done at {secs_a:.0f}s, PAN done at {secs_p:.0f}s (timeout is {settings.scan_task_timeout_seconds}s from start)")
    check("PAN scan finished after the Aadhaar scan (one OCR job at a time)", secs_p >= secs_a - 1)
    check("PAN scan finished inside the timeout", secs_p < settings.scan_task_timeout_seconds,
          f"{secs_p:.0f}s of {settings.scan_task_timeout_seconds}s")

    if mismatch:
        print("\nMismatch check: sending the AADHAAR image labelled as 'pan' (takes another ~35s)...")
        t1 = time.time()
        rm, _ = start(aadhaar_path, "pan")
        if rm.status_code == 202:
            d = wait_for_all({"mismatch": rm.json()["task_id"]}, t1)
            body = d.get("mismatch", ({}, 0))[0]
            res = body.get("result") or {}
            print(f"  status={body.get('status')}, pan_number={res.get('pan_number')!r}, customer_name={res.get('customer_name')!r}")
            check("wrong document type does not crash the task", body.get("status") in ("completed", "failed"))
            print("  NOTE: if status is 'completed' with pan_number empty, the system accepted the wrong type silently;")
            print("        the UI should tell the employee that no PAN was found.")

    print("\n  Manually verify the extracted values against the real cards.")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python tests/test_two_scans.py <aadhaar_image> <pan_image> [mismatch]")
        sys.exit(1)
    main(sys.argv[1], sys.argv[2], mismatch=(len(sys.argv) > 3 and sys.argv[3] == "mismatch"))
    print(f"\n{sum(results)} passed, {len(results) - sum(results)} failed out of {len(results)}")
