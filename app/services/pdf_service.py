import logging
import os
import uuid
from datetime import timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy.orm import Session
from xhtml2pdf import pisa

from app.models.orm_models import DeclarationRecord

BASE_DIR = Path(__file__).resolve().parent.parent          # points to app/
TEMPLATES_DIR = BASE_DIR / "templates"
FONTS_DIR = BASE_DIR / "static" / "fonts"
GENERATED_FORMS_DIR = BASE_DIR.parent / "data" / "generated_forms"

IST = ZoneInfo("Asia/Kolkata")

# Longest run of characters without a space that the PDF prints unbroken.
# Longer runs (old records saved before the length limits) get a break inserted
# so the text wraps inside the page instead of running off the right edge.
MAX_UNBROKEN_RUN = 30

log = logging.getLogger("pdf")

# xhtml2pdf logs a fragment of the rendered HTML with every warning/error, and that
# fragment contains customer data (name, mobile, PAN, transaction no.). Silence the
# library completely and log our own message with the record id and counts only.
logging.getLogger("xhtml2pdf").setLevel(logging.CRITICAL + 1)


def _break_long_runs(value) -> str:
    """Insert a space into any run longer than MAX_UNBROKEN_RUN so it can wrap."""
    text = "" if value is None else str(value)
    out = []
    for word in text.split(" "):
        while len(word) > MAX_UNBROKEN_RUN:
            out.append(word[:MAX_UNBROKEN_RUN])
            word = word[MAX_UNBROKEN_RUN:]
        out.append(word)
    return " ".join(out)


_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
)
_env.filters["wrap"] = _break_long_runs


def mask_aadhaar(aadhaar_number: str | None) -> str:
    """Returns only the last 4 digits of the Aadhaar number, masked format."""
    if not aadhaar_number or len(aadhaar_number) < 4:
        return "____"
    return f"XXXX XXXX {aadhaar_number[-4:]}"


def format_ist_date(dt) -> str:
    """Database timestamps are UTC; convert to IST before printing the date."""
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).strftime("%d/%m/%Y")


def _safe_unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        log.warning("could not delete old PDF file %s", path.name)


def clear_generated_forms() -> int:
    """
    Deletes every cached declaration PDF. Called when a brand-new database is
    created, because the old files belong to records that no longer exist.
    """
    if not GENERATED_FORMS_DIR.is_dir():
        return 0
    removed = 0
    for path in GENERATED_FORMS_DIR.glob("declaration_*.pdf"):
        _safe_unlink(path)
        removed += 1
    for path in GENERATED_FORMS_DIR.glob("*.pdf.tmp"):
        _safe_unlink(path)
    return removed


def _cached_pdf_path(record: DeclarationRecord) -> Path | None:
    """
    The cached file is trusted ONLY if this record itself points to it.
    Record ids restart at 1 after a database reset, so a file named after the id
    alone could belong to a different customer.
    """
    name = record.pdf_filename
    if not name or Path(name).name != name:     # plain file name only
        return None
    path = GENERATED_FORMS_DIR / name
    return path if path.is_file() else None


def _render_html(record: DeclarationRecord) -> str:
    template = _env.get_template("aadhaar_form.html")
    return template.render(
        font_regular=(FONTS_DIR / "DejaVuSerif.ttf").as_posix(),
        font_bold=(FONTS_DIR / "DejaVuSerif-Bold.ttf").as_posix(),
        transaction_no=record.transaction_no or "",
        transaction_date=format_ist_date(record.transaction_date),
        outlet_name=record.outlet_name or "",
        customer_name=record.customer_name or "",
        mobile=record.mobile or "",
        pan_number=record.pan_number or "N/A",
        aadhaar_last4=mask_aadhaar(record.aadhaar_number),
        article_description=record.article_description or "",
        gross_weight=record.gross_weight or "",
        purity=record.purity or "",
        final_purchase_value=record.final_purchase_value or "",
        staff_name_id=record.staff_name_id or "",
    )


def generate_declaration_pdf(
    db: Session, record: DeclarationRecord, force_regenerate: bool = False
) -> str:
    """
    Returns the path of the declaration PDF for a record.

    Reprint: if this record already has a generated file, that file is returned.
    Otherwise (first print, regenerate=true, or the file is gone) a new PDF is
    rendered under a new unique name, the record is updated to point to it, and
    the record's previous file is deleted.
    """
    os.makedirs(GENERATED_FORMS_DIR, exist_ok=True)

    if not force_regenerate:
        cached = _cached_pdf_path(record)
        if cached is not None:
            return str(cached)

    html_content = _render_html(record)

    new_name = f"declaration_{record.id}_{uuid.uuid4().hex}.pdf"
    final_path = GENERATED_FORMS_DIR / new_name
    tmp_path = GENERATED_FORMS_DIR / f"{new_name}.tmp"

    # Render to a temp file first so a failed render never leaves a broken PDF
    # that a later reprint would serve.
    try:
        with open(tmp_path, "wb") as output_file:
            pisa_status = pisa.CreatePDF(html_content, dest=output_file, encoding="utf-8")
    except Exception:
        _safe_unlink(tmp_path)
        log.error("PDF generation crashed for record %s", record.id)
        raise RuntimeError(f"PDF generation failed for record {record.id}")

    if pisa_status.err:
        _safe_unlink(tmp_path)
        log.error("PDF generation failed for record %s (%d errors)", record.id, pisa_status.err)
        raise RuntimeError(f"PDF generation failed for record {record.id}")
    if pisa_status.warn:
        log.warning("PDF for record %s rendered with %d warnings", record.id, pisa_status.warn)

    os.replace(tmp_path, final_path)

    old_name = record.pdf_filename
    record.pdf_filename = new_name
    try:
        db.commit()
    except Exception:
        db.rollback()
        _safe_unlink(final_path)
        raise

    if old_name and old_name != new_name and Path(old_name).name == old_name:
        _safe_unlink(GENERATED_FORMS_DIR / old_name)
    # Files from before this fix were named declaration_<id>.pdf. Never serve
    # them again; remove the one for this id now that a correct file exists.
    _safe_unlink(GENERATED_FORMS_DIR / f"declaration_{record.id}.pdf")

    return str(final_path)