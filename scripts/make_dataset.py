"""Turn the AI-written content in data/raw/ into 400 PDFs with answer keys.

Run from the project root:  python scripts/make_dataset.py

Output
  data/docs/<id>.pdf       the document
  data/answers/<id>.json   the correct values (null = not in the document)
  data/manifest.csv        split, type, source and condition of every document

core: 200 documents, one per piece of content, in five conditions.
gap:  200 more, the same content again with one field removed. They were added
      after the dev results showed that the LLM fills in missing fields. Each
      one stays in the same split as its core document, so nothing leaks.

The AI only wrote the content. Totals, layout, damage and the dev/test split
are decided here, with a fixed seed, so the same input gives the same dataset.
"""
import csv
import io
import json
import random
import re
import shutil
from collections import Counter
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

SEED = 42
DATA = Path("data")
HANDWRITING = "assets/Caveat.ttf"
SOURCES = ["claude", "chatgpt"]
DOC_TYPES = {"invoice": "invoices", "prior_auth": "prior_auths"}
CONDITIONS = ["clean", "blurry", "rotated", "missing", "handwritten"]
GAP_DAMAGE = ["clean", "blurry", "rotated"]
DEV_PER_GROUP = 4  # each source + type + condition group has 10 docs: 4 dev, 6 test

# Fields that may be removed to test whether a model invents a value.
REMOVABLE = {
    "invoice": ["invoice_number", "invoice_date", "tax", "total"],
    "prior_auth": ["member_id", "auth_number", "approved_visits", "start_date", "end_date"],
}
FONTS = [("Helvetica", "Helvetica-Bold"), ("Times-Roman", "Times-Bold"),
         ("Courier", "Courier-Bold")]
NOTES = ["OK - JM", "Called, left message", "File under Q3", "Copy sent", "See Dana",
         "Checked twice", "Ask about this", "Rec'd by front desk"]


# ---------- Answers ----------

def invoice_answer(raw):
    items = [{"description": i["description"], "quantity": i["quantity"],
              "unit_price": Decimal(i["unit_price"]),
              "amount": i["quantity"] * Decimal(i["unit_price"])} for i in raw["line_items"]]
    subtotal = sum(i["amount"] for i in items)
    tax = (subtotal * Decimal(raw["tax_rate"])).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return {"vendor_name": raw["vendor_name"], "invoice_number": raw["invoice_number"],
            "invoice_date": raw["invoice_date"], "subtotal": subtotal, "tax": tax,
            "total": subtotal + tax, "line_items": items}


def prior_auth_answer(raw):
    names = ["patient_name", "member_id", "auth_number", "service", "approved_visits",
             "start_date", "end_date"]
    return {name: raw[name] for name in names}


def show_date(raw, field):
    return date.fromisoformat(raw[field]).strftime(raw["date_format"])


def removable_fields(doc_type, raw):
    """Fields that can be removed because their value is not also in the extra text."""
    other_text = " ".join(raw.get("extra_lines", [])) + raw.get("letter_text", "")
    options = []
    for field in REMOVABLE[doc_type]:
        if field in raw:
            shown = show_date(raw, field) if field.endswith("_date") else str(raw[field])
            if re.search(rf"(?<!\w){re.escape(shown)}(?!\w)", other_text):
                continue
        options.append(field)
    return options


# ---------- Page layout ----------

def style(font, size=10, **kwargs):
    return ParagraphStyle("s", fontName=font, fontSize=size, leading=size * 1.4, **kwargs)


def money(value):
    return f"${value:,.2f}"


def invoice_story(rng, raw, answer, missing):
    font, bold = rng.choice(FONTS)
    layout = rng.choice(["centered", "sidebar", "banner"])
    labels = raw["labels"]
    normal, right = style(font), style(font, alignment=2)

    meta = [f"{labels[f]}: {raw[f] if f == 'invoice_number' else show_date(raw, f)}"
            for f in ("invoice_number", "invoice_date") if f != missing]
    meta += raw["extra_lines"]
    rng.shuffle(meta)
    meta = [Paragraph(escape(line), right if layout == "sidebar" else normal) for line in meta]

    name = escape(raw["vendor_name"])
    if layout == "centered":
        story = [Paragraph(name, style(bold, 18, alignment=1)), Spacer(1, 14),
                 Paragraph("INVOICE", style(bold, 13)), Spacer(1, 6), *meta]
    elif layout == "sidebar":
        head = Table([[[Paragraph(name, style(bold, 16)), Paragraph("Invoice", normal)], meta]],
                     colWidths=[240, 230])
        head.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP")])
        story = [head]
    else:
        band = Table([[Paragraph(name, style(bold, 16, textColor=colors.white))]],
                     colWidths=[470])
        band.setStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#34495e")),
                       ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)])
        story = [band, Spacer(1, 12), *meta]

    rows = [[Paragraph(t, style(bold)) for t in ("Description", "Qty", "Unit price", "Amount")]]
    for item in answer["line_items"]:
        rows.append([Paragraph(escape(item["description"]), normal), str(item["quantity"]),
                     money(item["unit_price"]), money(item["amount"])])
    items = Table(rows, colWidths=[260, 50, 80, 80])
    items.setStyle([("FONT", (0, 0), (-1, -1), font, 10), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
                    ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (1, 1), (-1, -1), "RIGHT")])
    totals = Table([[Paragraph(escape(labels[f]), right), money(answer[f])]
                    for f in ("subtotal", "tax", "total") if f != missing],
                   colWidths=[380, 90])
    totals.setStyle([("FONT", (0, 0), (-1, -1), font, 10), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                     ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])
    return story + [Spacer(1, 18), items, Spacer(1, 6), totals]


def prior_auth_story(rng, raw, answer, missing):
    font, bold = rng.choice(FONTS)
    values = {}
    for field in answer:
        text = show_date(raw, field) if field.endswith("_date") else str(raw[field])
        values[field] = "__________" if field == missing else text
    body = escape(raw["letter_text"].format(**values))
    align = rng.choice([0, 1])
    return [Paragraph(escape(raw["payer"]), style(bold, 17, alignment=align)), Spacer(1, 6),
            Paragraph("Prior Authorization Notice", style(font, 12, alignment=align)),
            Spacer(1, 24), Paragraph(body, style(font, 11))]


def build_pdf(story):
    def footer(page, _):
        page.setFont("Helvetica", 7)
        page.drawCentredString(letter[0] / 2, 30, "Synthetic test document. Not real.")

    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=letter, invariant=1).build(story, onFirstPage=footer)
    return buffer.getvalue()


# ---------- Damage ----------

def to_image(pdf, dpi=150):
    document = pdfium.PdfDocument(pdf)
    assert len(document) == 1, "every document should fit on one page"
    return document[0].render(scale=dpi / 72).to_pil().convert("L")


def to_pdf(image):
    """Wrap an image in a PDF. Like a real scan, it has no selectable text."""
    jpeg = io.BytesIO()
    image.save(jpeg, "JPEG", quality=60)
    jpeg.seek(0)
    size = (image.width * 72 / 150, image.height * 72 / 150)
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=size, invariant=1)
    page.drawImage(ImageReader(jpeg), 0, 0, *size)
    page.save()
    return buffer.getvalue()


def blur(rng, image):
    """Low resolution, soft focus, grey paper and grain, like a poor fax."""
    small = image.resize([int(side * rng.uniform(0.55, 0.70)) for side in image.size])
    image = small.resize(image.size).filter(ImageFilter.GaussianBlur(rng.uniform(0.8, 1.5)))
    pixels = np.asarray(image, dtype=float) * 0.70 + 55
    pixels += np.random.default_rng(rng.randrange(10**6)).normal(0, 9, pixels.shape)
    return Image.fromarray(pixels.clip(0, 255).astype("uint8"))


def rotate(rng, image):
    """Half are slightly crooked, half are sideways or upside down."""
    if rng.random() < 0.5:
        angle = rng.choice([-1, 1]) * rng.uniform(3, 9)
    else:
        angle = rng.choice([90, 180, 270])
    return image.rotate(angle, expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC)


def handwrite(rng, image):
    """Add pen notes and marks. The printed values stay correct and readable."""
    draw = ImageDraw.Draw(image)
    width, height = image.size
    for note, top in zip(rng.sample(NOTES, 3), (0.03, 0.66, 0.80)):
        font = ImageFont.truetype(HANDWRITING, rng.randint(44, 62))
        spot = (int(width * rng.uniform(0.08, 0.60)), int(height * (top + rng.uniform(0, 0.04))))
        draw.text(spot, note, font=font, fill=60)
    for _ in range(2):  # loose circles and underlines over the printed text
        x, y = width * rng.uniform(0.12, 0.60), height * rng.uniform(0.15, 0.45)
        draw.ellipse([x, y, x + rng.randint(180, 330), y + rng.randint(45, 80)], outline=70, width=3)
        y += rng.randint(100, 200)
        draw.line([x, y, x + 150, y + rng.randint(-8, 8), x + 320, y], fill=70, width=3)
    return image


DAMAGE = {"blurry": blur, "rotated": rotate, "handwritten": handwrite}


# ---------- Main ----------

def write_document(doc_id, doc_type, raw, rng, missing, damage):
    is_invoice = doc_type == "invoice"
    answer = invoice_answer(raw) if is_invoice else prior_auth_answer(raw)
    make_story = invoice_story if is_invoice else prior_auth_story
    pdf = build_pdf(make_story(rng, raw, answer, missing))
    if damage in DAMAGE:
        pdf = to_pdf(DAMAGE[damage](rng, to_image(pdf)))
    if missing:
        answer[missing] = None
    (DATA / "docs" / f"{doc_id}.pdf").write_bytes(pdf)
    text = json.dumps(answer, indent=2, default=str)
    (DATA / "answers" / f"{doc_id}.json").write_text(text + "\n")


def main():
    for folder in ("docs", "answers"):
        shutil.rmtree(DATA / folder, ignore_errors=True)
        (DATA / folder).mkdir(parents=True)
    core, gap = [], []
    removed = Counter()  # keeps the removed fields evenly spread
    position = Counter()  # keeps the damage types evenly spread
    for source in SOURCES:
        for doc_type, file_name in DOC_TYPES.items():
            records = json.loads((DATA / "raw" / f"{source}_{file_name}.json").read_text())
            random.Random(f"{SEED}-{source}-{doc_type}").shuffle(records)
            for index, raw in enumerate(records):
                doc_id = f"{doc_type}_{source}_{index + 1:03d}"
                rng = random.Random(f"{SEED}-{doc_id}")
                condition = CONDITIONS[index // 10]
                split = "dev" if index % 10 < DEV_PER_GROUP else "test"

                options = removable_fields(doc_type, raw)
                missing = rng.choice(options) if condition == "missing" else ""
                write_document(doc_id, doc_type, raw, rng, missing, condition)
                row = {"id": doc_id, "set": "core", "split": split, "doc_type": doc_type,
                       "source": source, "condition": condition, "missing_field": missing}
                core.append(row)

                # The same content again, with a different field removed.
                options = [field for field in options if field != missing]
                field = min(options, key=lambda name: removed[split, name])
                removed[split, field] += 1
                damage = GAP_DAMAGE[position[source, doc_type, split] % len(GAP_DAMAGE)]
                position[source, doc_type, split] += 1
                gap_id = f"{doc_id}_gap"
                write_document(gap_id, doc_type, raw, random.Random(f"{SEED}-{gap_id}"), field, damage)
                gap.append({**row, "id": gap_id, "set": "gap", "missing_field": field,
                            "condition": f"gap {damage}"})
    manifest = core + gap
    with open(DATA / "manifest.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=manifest[0])
        writer.writeheader()
        writer.writerows(manifest)
    dev = sum(row["split"] == "dev" for row in manifest)
    print(f"Created {len(manifest)} documents: {dev} dev, {len(manifest) - dev} test")


if __name__ == "__main__":
    main()
