import os
from datetime import timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from xhtml2pdf import pisa

from app.models.orm_models import DeclarationRecord

BASE_DIR = Path(__file__).resolve().parent.parent          # points to app/
TEMPLATES_DIR = BASE_DIR / "templates"
FONTS_DIR = BASE_DIR / "static" / "fonts"
GENERATED_FORMS_DIR = BASE_DIR.parent / "data" / "generated_forms"

IST = ZoneInfo("Asia/Kolkata")

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
)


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


def _get_pdf_path(record_id: int) -> str:
    return str(GENERATED_FORMS_DIR / f"declaration_{record_id}.pdf")


def generate_declaration_pdf(record: DeclarationRecord, force_regenerate: bool = False) -> str:
    """
    Renders and saves the declaration form PDF for a record.
    If the PDF already exists and force_regenerate is False, returns the existing file.
    """
    os.makedirs(GENERATED_FORMS_DIR, exist_ok=True)
    output_path = _get_pdf_path(record.id)

    if os.path.exists(output_path) and not force_regenerate:
        return output_path

    template = _env.get_template("aadhaar_form.html")

    html_content = template.render(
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

    with open(output_path, "wb") as output_file:
        pisa_status = pisa.CreatePDF(html_content, dest=output_file)

    if pisa_status.err:
        raise RuntimeError(f"PDF generation failed for record {record.id}")

    return output_path