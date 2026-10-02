import os
from jinja2 import Environment, FileSystemLoader
from xhtml2pdf import pisa

from app.models.orm_models import DeclarationRecord

TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")
GENERATED_FORMS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "generated_forms")

_env = Environment(loader=FileSystemLoader(TEMPLATES_DIR))


def mask_aadhaar(aadhaar_number: str | None) -> str:
    """Returns only the last 4 digits of the Aadhaar number, masked format."""
    if not aadhaar_number or len(aadhaar_number) < 4:
        return "____"
    return f"XXXX XXXX {aadhaar_number[-4:]}"


def _get_pdf_path(record_id: int) -> str:
    """Every record's PDF has a fixed, predictable path based on its ID."""
    return os.path.join(GENERATED_FORMS_DIR, f"declaration_{record_id}.pdf")


def generate_declaration_pdf(record: DeclarationRecord, force_regenerate: bool = False) -> str:
    """
    Renders and saves the declaration form PDF for a record.
    If the PDF already exists on disk and force_regenerate is False,
    returns the existing file instead of regenerating it (reprint case).
    """
    os.makedirs(GENERATED_FORMS_DIR, exist_ok=True)
    output_path = _get_pdf_path(record.id)

    if os.path.exists(output_path) and not force_regenerate:
        return output_path

    template = _env.get_template("aadhaar_form.html")

    html_content = template.render(
        transaction_no=record.transaction_no or "",
        transaction_date=record.transaction_date.strftime("%d/%m/%Y") if record.transaction_date else "",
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