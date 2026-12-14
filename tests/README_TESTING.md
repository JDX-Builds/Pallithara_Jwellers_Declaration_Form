# Module-wise test plan — Pallithara Jewellers Declaration Form

Drop this `tests/` folder into the project root (next to `app/`) and run
from there.

## Setup

```bash
pip install -r requirements.txt
pip install pytest paddlepaddle paddleocr   # NOT in requirements.txt — see findings below
```

Create a `.env` file in the project root (none was included in the zip,
and `app/core/config.py` will crash on import without one):

```
outlet_id=1
outlet_name=Pallithara Jewellers - Main Branch
admin_email=test@example.com
smtp_username=test@example.com
smtp_password=dummy
database_path=data/local.db
```

## Run order (fast → slow, no deps → heavy deps)

| # | File | Needs image? | Needs PaddleOCR? | What it checks |
|---|------|---------------|-------------------|-----------------|
| 1 | `test_extract.py` | No | No | Regex/checksum logic for name, Aadhaar, PAN extraction — pure unit tests with mock OCR text |
| 2 | `test_preprocess.py` | Optional | No | Image decode, deskew, denoise — works standalone or against your real photo |
| 3 | `test_db.py` | No | No (stubbed) | DB writes, read-back, `was_corrected` audit flag |
| 4 | `test_ocr_engine.py` | **Yes** | **Yes** | Raw OCR text + confidence on a real card photo |
| 5 | `test_document_service.py` | **Yes** | **Yes** | Full pipeline: your image → final extracted fields (the main "does it read my Aadhaar" test) |

```bash
python tests/test_extract.py
python tests/test_preprocess.py
python tests/test_preprocess.py path/to/your_aadhaar_photo.jpg
python tests/test_db.py
python tests/test_ocr_engine.py path/to/your_aadhaar_photo.jpg
python tests/test_document_service.py path/to/your_aadhaar_photo.jpg aadhaar
python tests/test_document_service.py path/to/your_pan_photo.jpg pan
```

(1–3 also run fine as pytest: `python -m pytest tests/ -v` for those files.)

## Findings from code review (report these to the backend dev)

- **`app/main.py` is empty.** There's no FastAPI app / desktop entrypoint yet
  — only the individual modules exist. Nothing to test end-to-end as a
  running app until this is built.
- **`paddleocr` / `paddlepaddle` are missing from `requirements.txt`**, even
  though `app/ocr/engine.py` imports `paddleocr` directly. A clean
  `pip install -r requirements.txt` will not be enough to run the app.
- **`.env` is not included** and `app/core/config.py` has no defaults for
  `outlet_id`, `outlet_name`, `admin_email`, `smtp_username`, `smtp_password`
  — any module that (even indirectly) imports `settings` will crash without
  one.
- **DB layer is coupled to the OCR layer.** `app/services/dcument_service.py`
  does a top-level `from app.ocr.engine import run_ocr`, which forces
  PaddleOCR to load just to test `create_declaration_record()`, which has
  nothing to do with OCR. Worth asking the dev to separate these.
- **`extract_name()` is a fragile heuristic.** It returns the first text
  line that's ≥3 chars, has no digits, and doesn't contain a skip-word. It
  will misfire on lines like "MALE"/"FEMALE" or short address fragments
  that appear before the real name (see `test_extract_name_known_weakness_grabs_wrong_line`
  in `test_extract.py`, which documents this rather than silently passing).
- **Aadhaar numbers are stored in full and unmasked** in both
  `aadhaar_number` and `raw_ocr_aadhaar_number` columns, in plaintext SQLite.
  Worth raising as a compliance question — UIDAI guidance generally expects
  masking all but the last 4 digits wherever the full number isn't strictly
  needed.
- **Verhoeff checksum passing ≠ a real, registered Aadhaar number.** It only
  rules out garbled OCR reads / transposed digits — don't treat a
  checksum-valid number as proof of authenticity.
