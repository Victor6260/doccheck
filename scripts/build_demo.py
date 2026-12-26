"""Save the web page's examples, so visitors never use the API.

Run from the project root:  python -m scripts.build_demo
All examples are development documents. The saved Gemini replies are reused.
"""
import json
import os
from pathlib import Path

os.environ.setdefault("DOCCHECK_MODEL", "gemini-3.5-flash-lite")

from doccheck.explain import analyse  # noqa: E402  (the model name has to be set first)

DEMO = Path("demo")
EXAMPLES = [
    ("invoice_chatgpt_043_gap", "Invoice with no date",
     "This invoice has no invoice date. The model used the customer order date instead, and the "
     "label check caught it."),
    ("invoice_claude_002", "Ordinary invoice",
     "Every value passed the checks, so there is nothing to review."),
    ("invoice_claude_033", "A mistake it misses",
     "This invoice has no invoice number. The model used the estimate number, and also took the "
     "estimate's date instead of the move date. No check caught either one. Errors like these are "
     "why the results page counts silent errors."),
    ("prior_auth_chatgpt_043", "Letter with pen marks",
     "The patient is Leila Bramblemont. The model left out a letter, and the second reader "
     "noticed."),
    ("prior_auth_claude_031", "Letter with no member ID",
     "The member ID was left blank in this letter. The tool says so instead of guessing."),
]


def main():
    DEMO.mkdir(exist_ok=True)
    index = []
    for doc_id, title, note in EXAMPLES:
        doc_type = "invoice" if doc_id.startswith("invoice") else "prior_auth"
        image, result = analyse(f"data/docs/{doc_id}.pdf", doc_type)
        image.convert("L").save(DEMO / f"{doc_id}.png", optimize=True)
        (DEMO / f"{doc_id}.json").write_text(json.dumps(result, indent=2) + "\n")
        index.append({"id": doc_id, "title": title, "note": note})
        flagged = [field["name"] for field in result["fields"] if field["review"]]
        print(f"{doc_id}: check {', '.join(flagged) or 'nothing'}")
    (DEMO / "index.json").write_text(json.dumps(index, indent=2) + "\n")


if __name__ == "__main__":
    main()
