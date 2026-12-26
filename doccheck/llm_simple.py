"""Version 2: show the page to an LLM and simply ask for the fields."""
import yaml

from doccheck.llm import MODEL, ask, report  # noqa: F401  (evaluate.py uses these)

FORMATS = {"text": "text", "date": "YYYY-MM-DD", "money": "number without currency sign",
           "integer": "whole number"}


def describe(fields, indent=""):
    lines = []
    for name, spec in fields.items():
        if spec["type"] == "list":
            lines.append(f"{indent}- {name}: {spec['description']}. A list of objects with:")
            lines.append(describe(spec["fields"], indent + "  "))
        else:
            lines.append(f"{indent}- {name}: {spec['description']} ({FORMATS[spec['type']]})")
    return "\n".join(lines)


def extract(pdf_path, doc_type):
    with open(f"schemas/{doc_type}.yaml") as file:
        fields = yaml.safe_load(file)["fields"]
    return ask(pdf_path, f"Extract these fields from the document as JSON:\n{describe(fields)}")
