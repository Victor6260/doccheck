import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from doccheck.schema import load_schema

DATA = Path("data")
ROWS = list(csv.DictReader(open(DATA / "manifest.csv")))


def answer(row):
    return json.loads((DATA / "answers" / f"{row['id']}.json").read_text())


def test_both_sets_are_split_80_to_120():
    for name in ("core", "gap"):
        splits = Counter(row["split"] for row in ROWS if row["set"] == name)
        assert splits == {"dev": 80, "test": 120}


def test_gap_documents_stay_with_their_original():
    split = {row["id"]: row["split"] for row in ROWS}
    for row in ROWS:
        if row["set"] == "gap":
            assert row["missing_field"]
            assert row["split"] == split[row["id"].removesuffix("_gap")]


def test_every_group_is_split_the_same_way():
    groups = Counter((r["source"], r["doc_type"], r["condition"], r["split"]) for r in ROWS
                     if r["set"] == "core")
    assert len(groups) == 40
    assert all(count == (4 if key[3] == "dev" else 6) for key, count in groups.items())


def test_every_answer_matches_its_schema():
    models = {t: load_schema(f"schemas/{t}.yaml") for t in ("invoice", "prior_auth")}
    for row in ROWS:
        models[row["doc_type"]].model_validate(answer(row))
        assert (DATA / "docs" / f"{row['id']}.pdf").exists()


def test_only_the_removed_field_is_null():
    for row in ROWS:
        empty = [name for name, value in answer(row).items() if value is None]
        assert empty == ([row["missing_field"]] if row["missing_field"] else [])


def test_invoice_totals_add_up():
    for row in ROWS:
        if row["doc_type"] == "invoice" and not row["missing_field"]:
            a = answer(row)
            assert Decimal(a["subtotal"]) + Decimal(a["tax"]) == Decimal(a["total"])
