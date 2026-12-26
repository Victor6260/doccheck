"""Everything a person needs to review a document: values, reasons and where they are printed.

This runs version 4 without changing it. It only explains what version 4 decided.
"""
from decimal import Decimal
from difflib import SequenceMatcher

import pypdfium2 as pdfium
import pytesseract
import yaml

from doccheck.checks import confirmed_by_rows, failed_checks, is_supported
from doccheck.llm_verified import extract, first_reply, unconfirmed_spelling, wrong_labels

DPI = 130
MAX_WORDS = 12


def page_picture(pdf_path):
    return pdfium.PdfDocument(pdf_path)[0].render(scale=DPI / 72).to_pil().convert("RGB")


def read_words(image):
    """Every word on the page with its line number and its box, from OCR."""
    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
    words = []
    for i, text in enumerate(data["text"]):
        if text.strip():
            line = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            left, top = data["left"][i], data["top"][i]
            words.append((text, line, (left, top, left + data["width"][i], top + data["height"][i])))
    return words


def closest_text(words, value):
    """OCR read this name a little differently, so look for the most similar words."""
    size, best, best_ratio = len(value.split()), None, 0.75
    for start in range(len(words) - size + 1):
        text = " ".join(word[0] for word in words[start:start + size])
        ratio = SequenceMatcher(None, value.lower(), text.lower()).ratio()
        if ratio > best_ratio:
            best, best_ratio = (start, start + size), ratio
    return best


def show(value):
    """Text for the form. Amounts always get two decimals."""
    if value is None:
        return None
    return f"{value:.2f}" if isinstance(value, Decimal) else str(value)


def locate(words, value, quote):
    """Boxes around the place where this value is printed. Empty if OCR cannot find it."""
    if value is None or not quote:
        return []
    clues = set(quote.lower().split())
    best, best_score = None, None
    for start in range(len(words)):
        for end in range(start + 1, min(start + MAX_WORDS, len(words)) + 1):
            if is_supported(value, " ".join(word[0] for word in words[start:end])):
                nearby = {word[0].lower() for word in words[max(0, start - 6):end]}
                score = (len(clues & nearby), start - end)  # right context first, then short
                if best is None or score > best_score:
                    best, best_score = (start, end), score
                break
    if best is None and isinstance(value, str):
        best = closest_text(words, value)
    if best is None:
        return []
    lines = {}
    for _, line, box in words[best[0]:best[1]]:
        old = lines.get(line, box)
        lines[line] = (min(old[0], box[0]), min(old[1], box[1]),
                       max(old[2], box[2]), max(old[3], box[3]))
    return [list(box) for box in lines.values()]


def reasons_for(name, spec, record, answer, found):
    """Plain sentences that say why this field needs a person."""
    title = name.replace("_", " ")
    reasons = []
    if record[name] is None:
        if isinstance(answer, dict) and answer.get("value") is not None:
            reasons.append(f"The model answered {answer['value']}, but its source text does not "
                           "show that value, so it was removed.")
        else:
            reasons.append("Not found in the document.")
    if name in found["labels"]:
        label = answer.get("label")
        reasons.append(f'It is printed as "{label.strip(" :")}", which may not be the {title}.'
                       if label else "Nothing on the page says what this value is.")
    if name in found["spelling"]:
        reasons.append("A second reader (OCR) did not read the same text. Check the spelling.")
    if name in found["checks"]:
        reasons.append("The numbers or dates do not fit together.")
    return reasons or ["Another field was taken from the same place."]


def analyse(pdf_path, doc_type):
    """Return the page image and a JSON-ready description of every field."""
    with open(f"schemas/{doc_type}.yaml") as file:
        config = yaml.safe_load(file)
    fields = config["fields"]
    reply = first_reply(pdf_path, fields)
    record = extract(pdf_path, doc_type)
    checks = config.get("checks", [])
    found = {
        "labels": wrong_labels(pdf_path, doc_type, fields, reply) - confirmed_by_rows(record, checks),
        "spelling": unconfirmed_spelling(pdf_path, fields, record),
        "checks": failed_checks(record, checks),
    }
    image = page_picture(pdf_path)
    words = read_words(image)
    described = []
    for name, spec in fields.items():
        answer, review = reply.get(name), name in record["_review"]
        item = {"name": name, "type": spec["type"], "review": review,
                "reasons": reasons_for(name, spec, record, answer, found) if review else []}
        if spec["type"] == "list":
            item["rows"] = [{column: show(v) for column, v in row.items()}
                            for row in record[name] or []]
        else:
            quote = answer.get("quote") if isinstance(answer, dict) else None
            item["value"] = show(record[name])
            item["quote"] = " ".join(quote.split()) if quote else None
            item["boxes"] = locate(words, record[name], item["quote"])
        described.append(item)
    return image, {"doc_type": doc_type, "fields": described}
