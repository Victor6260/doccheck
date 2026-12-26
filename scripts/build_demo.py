"""Save the web page's examples, so visitors never use the API.

Run from the project root:  python -m scripts.build_demo
All examples are development documents. The saved Gemini replies are reused.
"""
import json
import os
from pathlib import Path

os.environ.setdefault("DOCCHECK_MODEL", "gemini-3.5-flash-lite")

from doccheck.explain import DPI, analyse  # noqa: E402  (the model name has to be set first)
from web.images import mark, sharpen  # noqa: E402
from web.theme import AMBER  # noqa: E402

DEMO = Path("demo")
HERO = "invoice_chatgpt_043_gap"
EXAMPLES = [
    ("invoice_chatgpt_043_gap", "Missing invoice date",
     "No invoice date is printed on this invoice. Gemini returned the customer order date, and the "
     "label check flagged it. Leaving the field empty is the right answer."),
    ("invoice_claude_002", "Standard invoice",
     "Every field passed the checks, so nothing was flagged."),
    ("invoice_claude_033", "Missed detection",
     "Two values on this invoice are wrong, and no check caught them. It is kept here as a failure "
     "analysis."),
    ("prior_auth_chatgpt_043", "Simulated handwriting",
     "Pen notes were added with a handwriting font. Gemini dropped a letter from the patient's name, "
     "and the OCR cross-check flagged it. Two other flags are false alarms."),
    ("prior_auth_claude_031", "Missing member ID",
     "The member ID was left blank in this letter. The field stayed empty and was sent to review."),
]

# Why the checks accepted wrong values. The ground truth comes from data/answers.
FAILURES = {
    "invoice_claude_033": {
        "invoice_number": "The number is printed as \"Estimate No.\" The label check judged that this "
                          "label names the invoice number. On another copy of this invoice it judged "
                          "the same label the other way, so this check is not consistent.",
        "invoice_date": "The date belongs to the estimate: \"Estimate No. 5498 dated March 10, 2026.\" "
                        "Gemini reported only \"dated\" as the label, so the label check never saw the "
                        "word estimate. The answer key counts \"Move Date\" as the invoice date. That "
                        "label is open to debate, but the estimate date is wrong either way.",
    },
}


def save_hero(image, result):
    """The home page shows the top of a real invoice with the flagged date marked."""
    boxes = next(field["boxes"] for field in result["fields"] if field["review"])
    page = mark(image, [(boxes, AMBER, True, None)])
    page.crop((0, 0, round(page.width * 0.80), round(page.height * 0.36))).save(
        "assets/home/source.png", optimize=True)


def main():
    DEMO.mkdir(exist_ok=True)
    index = []
    for doc_id, title, note in EXAMPLES:
        doc_type = "invoice" if doc_id.startswith("invoice") else "prior_auth"
        pdf = f"data/docs/{doc_id}.pdf"
        _, result = analyse(pdf, doc_type)
        image, result = sharpen(pdf, result, DPI)
        image.convert("L").save(DEMO / f"{doc_id}.png", optimize=True)
        (DEMO / f"{doc_id}.json").write_text(json.dumps(result, indent=2) + "\n")
        truth = json.loads(Path(f"data/answers/{doc_id}.json").read_text())
        failures = [{"name": name, "truth": truth[name], "why": why}
                    for name, why in FAILURES.get(doc_id, {}).items()]
        index.append({"id": doc_id, "title": title, "note": note, "failures": failures})
        if doc_id == HERO:
            save_hero(image, result)
        flagged = [field["name"] for field in result["fields"] if field["review"]]
        print(f"{doc_id}: check {', '.join(flagged) or 'nothing'}")
    (DEMO / "index.json").write_text(json.dumps(index, indent=2) + "\n")


if __name__ == "__main__":
    main()
