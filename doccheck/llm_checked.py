"""Version 3: the LLM must quote its source for every value, then plain code checks it.

A value that is not in its own quote is removed. Anything doubtful is listed in
"_review" so that a person looks at it.
"""
from collections import Counter

import yaml
from pydantic import ValidationError

from doccheck.checks import dates_in, failed_checks, is_supported
from doccheck.llm import MODEL, ask, report  # noqa: F401  (evaluate.py uses these)
from doccheck.llm_simple import describe
from doccheck.schema import load_schema

JSON_TYPES = {"text": "string", "date": "string", "money": "number", "integer": "integer"}

RULES = """
Rules:
- Only return values that are printed in the document. Never calculate or guess a value.
- The label may be worded differently from the field name, but it must mean the same thing.
  A date, number or amount that has another purpose is not a match.
- If a field is not in the document, return null for both quote and value. This is a correct answer.
- quote: copy the exact text that shows the value, with its label.
- Copy names and IDs letter by letter, and copy the full wording.
"""


def nullable(kind):
    return {"type": [JSON_TYPES[kind], "null"]}


def build_object(properties):
    return {"type": "object", "properties": properties, "required": list(properties)}


def reply_format(fields):
    """The exact JSON shape Gemini has to return, built from the schema file."""
    properties = {}
    for name, spec in fields.items():
        if spec["type"] == "list":
            row = {column: nullable(s["type"]) for column, s in spec["fields"].items()}
            properties[name] = {"type": "array", "items": build_object(row)}
        else:
            properties[name] = build_object({"quote": {"type": ["string", "null"]},
                                             "value": nullable(spec["type"])})
    return build_object(properties)


def verify(reply, config, model):
    """Return the values that survive the checks, and the fields a person should review."""
    fields = config["fields"]
    record, quotes, review = {}, {}, set()
    for name, spec in fields.items():
        answer = reply.get(name)
        if spec["type"] == "list":
            value = answer or None
        else:
            answer = answer if isinstance(answer, dict) else {}
            value, quotes[name] = answer.get("value"), answer.get("quote")
            if spec["type"] == "date" and value:  # accept 12/08/2025 as well as 2025-12-08
                value = next(iter(dates_in(str(value))), value)
        try:
            record[name] = getattr(model.model_validate({name: value}), name)
        except ValidationError:
            record[name] = None
            review.add(name)
        if spec["type"] == "list":
            if record[name]:
                record[name] = [row.model_dump() for row in record[name]]
        elif record[name] is not None and not is_supported(record[name], quotes[name]):
            record[name] = None
            review.add(name)
        if record[name] is None and spec["required"]:
            review.add(name)

    # Two amounts or dates resting on the same quote: at most one of them can be right.
    used = Counter((quotes[n], record[n]) for n in quotes if record[n] is not None)
    review.update(n for n in quotes if used[(quotes[n], record[n])] > 1)
    review |= failed_checks(record, config.get("checks", []))
    return {**record, "_review": sorted(review), "_quotes": quotes}


def extract(pdf_path, doc_type):
    path = f"schemas/{doc_type}.yaml"
    with open(path) as file:
        config = yaml.safe_load(file)
    prompt = f"Extract these fields from the document:\n{describe(config['fields'])}\n{RULES}"
    reply = ask(pdf_path, prompt, response_json_schema=reply_format(config["fields"]))
    return verify(reply, config, load_schema(path))
