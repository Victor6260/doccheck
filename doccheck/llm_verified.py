"""Version 4: version 3 plus two independent checks, chosen from the errors it missed.

label:    a second question, without the image, asks whether the printed label really
          means this field. It stops an estimate number from passing as an invoice number.
spelling: classic OCR reads names and IDs again.

A doubtful value is not deleted. It stays as a suggestion that a person has to confirm.
The first try deleted it, and that threw away many correct values with unusual labels.
"""
import re

import yaml

from doccheck.baseline import read_text
from doccheck.checks import confirmed_by_rows
from doccheck.llm import MODEL, ask, report  # noqa: F401  (evaluate.py uses these)
from doccheck.llm_checked import RULES, reply_format, verify
from doccheck.llm_simple import describe
from doccheck.schema import load_schema

LABEL_RULE = """- label: copy the words printed with the value that say what it is. In a letter, copy the
  phrase around the value. Use null if nothing on the page says what the value is.
"""


def with_labels(fields):
    """Version 3's reply format, with a label in front of every quote."""
    shape = reply_format(fields)
    for name, spec in fields.items():
        if spec["type"] != "list":
            old = shape["properties"][name]
            old["properties"] = {"label": {"type": ["string", "null"]}, **old["properties"]}
            old["required"] = list(old["properties"])
    return shape


def wrong_labels(pdf_path, doc_type, fields, reply):
    """Ask a separate question about the labels only. Return fields whose label does not fit."""
    to_check = {name: reply[name] for name, spec in fields.items()
                if "label" in spec.get("verify", []) and isinstance(reply.get(name), dict)
                and reply[name].get("value") is not None}
    bad = {name for name, answer in to_check.items() if not answer.get("label")}
    to_check = {name: answer for name, answer in to_check.items() if name not in bad}
    if not to_check:
        return bad
    lines = [f'- {name} ({fields[name]["description"]}): label "{a["label"]}", text "{a.get("quote")}"'
             for name, a in to_check.items()]
    prompt = (
        f"Someone filled in a form from a document of type {doc_type}. For each field you see the "
        "label and text they took the value from. Decide if that label names this field.\n"
        "Answer same if it does, even if the wording is unusual. Answer other if the label is "
        "about something else, such as a different document, person, event, deadline or amount.\n"
        + "\n".join(lines))
    shape = {"type": "object", "required": list(to_check),
             "properties": {n: {"type": "string", "enum": ["same", "other"]} for n in to_check}}
    verdict = ask(pdf_path, prompt, send_image=False, response_json_schema=shape)
    return bad | {name for name in to_check if verdict.get(name) != "same"}


def squeeze(text):
    return re.sub(r"\s+", "", str(text).lower())


def unconfirmed_spelling(pdf_path, fields, record):
    """Names and IDs that classic OCR does not also find on the page."""
    names = [n for n, spec in fields.items()
             if "spelling" in spec.get("verify", []) and record[n] is not None]
    text = squeeze(read_text(pdf_path, any_rotation=True))
    return {name for name in names if squeeze(record[name]) not in text}


def first_reply(pdf_path, fields):
    """The model's own answer, before any check."""
    prompt = (f"Extract these fields from the document:\n{describe(fields)}\n{RULES}{LABEL_RULE}")
    return ask(pdf_path, prompt, response_json_schema=with_labels(fields))


def extract(pdf_path, doc_type):
    path = f"schemas/{doc_type}.yaml"
    with open(path) as file:
        config = yaml.safe_load(file)
    fields = config["fields"]
    reply = first_reply(pdf_path, fields)

    sources = dict(reply)
    for name, answer in reply.items():
        if isinstance(answer, dict) and answer.get("quote"):
            sources[name] = {**answer, "quote": f"{answer.get('label')} | {answer['quote']}"}
    record = verify(sources, config, load_schema(path))

    review = set(record["_review"]) | unconfirmed_spelling(pdf_path, fields, record)
    review |= (wrong_labels(pdf_path, doc_type, fields, reply)
               - confirmed_by_rows(record, config.get("checks", [])))
    record["_review"] = sorted(review)
    return record
