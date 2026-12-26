"""Version 1: no AI. Read the page with OCR, then find fields with regex rules."""
import re
from datetime import datetime

import pypdfium2 as pdfium
import pytesseract

DATE = r"(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2}|[A-Z][a-z]+ \d{1,2}, \d{4}|\d{1,2} [A-Z][a-z]{2} \d{4})"
DATE_FORMATS = ["%m/%d/%Y", "%Y-%m-%d", "%B %d, %Y", "%d %b %Y"]
MONEY = r"\$?([\d,]+\.\d{2})"


COMMON = r"\b(the|to|your|you|is|for|per|date|invoice|tax|total)\b"


def read_text(pdf_path, any_rotation=False):
    """PDF -> picture -> text. Scans have no selectable text, so all files use OCR."""
    page = pdfium.PdfDocument(pdf_path)[0]
    image = page.render(scale=200 / 72).to_pil()
    if not any_rotation:
        return pytesseract.image_to_string(image)
    # Read it four ways up and keep the one with the most ordinary words.
    texts = [pytesseract.image_to_string(image.rotate(angle, expand=True))
             for angle in (0, 90, 180, 270)]
    return max(texts, key=lambda text: len(re.findall(COMMON, text.lower())))


def find(pattern, text):
    match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def find_money(pattern, text):
    value = find(pattern + r".*?" + MONEY + r"\s*$", text)
    return value.replace(",", "") if value else None


def parse_date(text):
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(text or "", date_format).date().isoformat()
        except ValueError:
            pass
    return None


def parse_invoice(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    rows = re.findall(rf"^(.+?) (\d+) {MONEY} {MONEY}$", text, re.MULTILINE)
    return {
        "vendor_name": lines[0] if lines else None,
        "invoice_number": find(r"^.*(?:invoice|inv|bill)\b\.? ?(?:no|number|num|id|ref|#)?\.? ?: (.+)$", text),
        "invoice_date": parse_date(find(rf"^.*(?:date|issued|billed).*?: {DATE}", text)),
        "subtotal": find_money(r"^.*(?:sub-?total|before tax|charges|fees)", text),
        "tax": find_money(r"^.*\btax\b", text),
        "total": find_money(r"^(?!.*sub).*(?:\btotal|due|payable|pay\b)", text),
        "line_items": [
            {"description": d, "quantity": q, "unit_price": u.replace(",", ""),
             "amount": a.replace(",", "")} for d, q, u, a in rows
        ] or None,
    }


def parse_prior_auth(text):
    text = " ".join(text.split())  # letters are prose, so line breaks mean nothing
    dates = re.findall(DATE, text)
    return {
        "patient_name": find(r"dear ([^,]+),", text),
        "member_id": find(r"(?:member|plan) (?:id|number)[^\w]*(?:is )?([\w/.-]*\d[\w/.-]*\w)", text),
        "auth_number": find(r"(?:authorization|approval)(?: number| code)?[^\w]*(?:is )?([\w/.-]*\d[\w/.-]*\w)", text),
        "service": find(r"(?:approved|authorized|visits for|visits of) (?!up|for|a |\d)([a-z -]+?)(?: for| from| under|[.,])", text),
        "approved_visits": find(r"(\d+) (?:\w+ )?(?:visits|sessions|appointments)", text),
        "start_date": parse_date(dates[0]) if dates else None,
        "end_date": parse_date(dates[1]) if len(dates) > 1 else None,
    }


def extract(pdf_path, doc_type):
    text = read_text(pdf_path)
    return parse_invoice(text) if doc_type == "invoice" else parse_prior_auth(text)
