from pathlib import Path

import pytest
from pydantic import ValidationError

from doccheck.schema import load_schema, missing_required

ANSWERS = sorted(Path("samples").glob("*.json"))


def schema_path(answer):
    doc_type = answer.stem.rsplit("_", 1)[0]  # invoice_01 -> invoice
    return f"schemas/{doc_type}.yaml"


def test_there_are_five_samples():
    assert len(ANSWERS) == 5


@pytest.mark.parametrize("answer", ANSWERS, ids=lambda p: p.stem)
def test_answer_matches_schema(answer):
    path = schema_path(answer)
    record = load_schema(path).model_validate_json(answer.read_text())
    assert missing_required(path, record) == []
    assert answer.with_suffix(".pdf").exists()


def test_bad_date_is_rejected():
    with pytest.raises(ValidationError):
        load_schema("schemas/invoice.yaml")(invoice_date="not a date")


def test_missing_total_is_flagged():
    path = "schemas/invoice.yaml"
    record = load_schema(path)(vendor_name="Test Shop")
    assert "total" in missing_required(path, record)
