from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import ConfigDict, Field, create_model

TYPES = {"text": str, "date": date, "money": Decimal, "integer": int}


def build_model(name, fields):
    """Turn a dict of field definitions into a Pydantic model."""
    columns = {}
    for field_name, spec in fields.items():
        if spec["type"] == "list":
            field_type = list[build_model(field_name, spec["fields"])]
        else:
            field_type = TYPES[spec["type"]]
        # Every field may be None: "not in the document" is a valid answer.
        columns[field_name] = (
            field_type | None,
            Field(default=None, description=spec["description"]),
        )
    return create_model(name, __config__=ConfigDict(extra="forbid"), **columns)


def load_schema(path):
    config = yaml.safe_load(Path(path).read_text())
    return build_model(config["name"], config["fields"])


def missing_required(path, record):
    """Names of top-level required fields that are empty and need human review."""
    config = yaml.safe_load(Path(path).read_text())
    return [
        name
        for name, spec in config["fields"].items()
        if spec["required"] and not getattr(record, name)
        and getattr(record, name) != 0
    ]
