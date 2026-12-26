"""Create 5 synthetic PDFs in samples/, each with a JSON answer key.

Every company, person and ID below is invented.
Run from the project root:  python scripts/make_samples.py
"""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

OUT = Path("samples")
STYLES = getSampleStyleSheet()

# Each invoice uses different labels and a different date format on purpose:
# real vendors do too, and that is what breaks simple regex rules.
INVOICES = [
    {
        "vendor": "Maple Street Office Supply", "number": "INV-20418",
        "date": date(2026, 9, 14), "date_format": "%m/%d/%Y", "tax_rate": "0.06",
        "labels": ("Invoice No.", "Invoice Date", "Subtotal", "Tax", "Total"),
        "items": [("Copy paper, case", 4, "38.50"), ("Gel pens, box of 12", 6, "11.25"),
                  ("Desk lamp", 2, "42.00")],
    },
    {
        "vendor": "Bluefin Web Studio", "number": "2026-0077",
        "date": date(2026, 10, 3), "date_format": "%B %d, %Y", "tax_rate": "0",
        "labels": ("Reference", "Issued", "Net amount", "Sales tax", "Amount due"),
        "items": [("Landing page design", 1, "1200.00"), ("Hosting, monthly", 12, "18.00")],
    },
    {
        "vendor": "Harbor Lane Catering", "number": "HL/5531",
        "date": date(2026, 11, 21), "date_format": "%d %b %Y", "tax_rate": "0.08",
        "labels": ("Bill #", "Date", "Food and service", "Tax (8%)", "Balance due"),
        "items": [("Lunch boxes", 35, "14.75"), ("Coffee service", 2, "65.00"),
                  ("Delivery", 1, "40.00")],
    },
]

LETTERS = [
    {
        "payer": "Example Health Plan", "patient_name": "Jordan Testwell",
        "member_id": "XHP-4410092", "auth_number": "PA-778120",
        "service": "Physical therapy", "approved_visits": 12,
        "start_date": date(2026, 9, 1), "end_date": date(2026, 11, 30), "layout": "table",
    },
    {
        "payer": "Sample Mutual Insurance", "patient_name": "Riley Mockford",
        "member_id": "SMI 20 5583 01", "auth_number": "A26-091544",
        "service": "Occupational therapy", "approved_visits": 8,
        "start_date": date(2026, 10, 15), "end_date": date(2027, 1, 15), "layout": "prose",
    },
]


def save(name, story, answer):
    SimpleDocTemplate(str(OUT / f"{name}.pdf"), pagesize=letter, title=name).build(story)
    # default=str writes dates as 2026-09-14 and money as "12.50"
    text = json.dumps(answer, indent=2, default=str)
    (OUT / f"{name}.json").write_text(text + "\n")


def p(text, style="Normal"):
    return Paragraph(text, STYLES[style])


def make_invoice(index, data):
    items = [
        {"description": d, "quantity": q, "unit_price": Decimal(u), "amount": q * Decimal(u)}
        for d, q, u in data["items"]
    ]
    subtotal = sum(item["amount"] for item in items)
    tax = (subtotal * Decimal(data["tax_rate"])).quantize(Decimal("0.01"))
    total = subtotal + tax
    number_label, date_label, sub_label, tax_label, total_label = data["labels"]

    rows = [["Description", "Qty", "Unit price", "Amount"]]
    rows += [[i["description"], i["quantity"], f"${i['unit_price']:,.2f}", f"${i['amount']:,.2f}"]
             for i in items]
    rows += [["", "", sub_label, f"${subtotal:,.2f}"], ["", "", tax_label, f"${tax:,.2f}"],
             ["", "", total_label, f"${total:,.2f}"]]
    table = Table(rows, colWidths=[210, 50, 110, 90])
    table.setStyle([("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
                    ("LINEABOVE", (0, -3), (-1, -3), 0.5, colors.grey),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT")])
    story = [p(data["vendor"], "Title"), p("INVOICE", "Heading2"),
             p(f"{number_label}: {data['number']}"),
             p(f"{date_label}: {data['date'].strftime(data['date_format'])}"),
             Spacer(1, 20), table]
    save(f"invoice_{index:02d}", story, {
        "vendor_name": data["vendor"], "invoice_number": data["number"],
        "invoice_date": data["date"], "subtotal": subtotal, "tax": tax, "total": total,
        "line_items": items,
    })


def make_letter(index, data):
    start, end = (data[k].strftime("%B %d, %Y") for k in ("start_date", "end_date"))
    story = [p(data["payer"], "Title"), p("Notice of Prior Authorization Approval", "Heading2")]
    if data["layout"] == "table":
        story.append(Table([
            ["Patient", data["patient_name"]], ["Member ID", data["member_id"]],
            ["Authorization number", data["auth_number"]], ["Approved service", data["service"]],
            ["Visits approved", data["approved_visits"]], ["Valid from", start],
            ["Valid through", end]], colWidths=[150, 250], hAlign="LEFT"))
    else:
        story += [
            p(f"Re: {data['patient_name']} (Member ID {data['member_id']})"), Spacer(1, 12),
            p(f"We have approved the request for {data['service'].lower()}. This approval covers "
              f"up to {data['approved_visits']} visits between {start} and {end}. Please include "
              f"authorization number {data['auth_number']} on every claim.")]
    story += [Spacer(1, 24), p("SYNTHETIC SAMPLE. Not a real patient or insurance document.")]
    answer = {k: v for k, v in data.items() if k not in ("payer", "layout")}
    save(f"prior_auth_{index:02d}", story, answer)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for n, invoice in enumerate(INVOICES, 1):
        make_invoice(n, invoice)
    for n, approval in enumerate(LETTERS, 1):
        make_letter(n, approval)
    print(f"Created {len(list(OUT.glob('*.pdf')))} PDFs in {OUT}/")
