from datetime import date
from decimal import Decimal

import yaml

from doccheck.checks import is_supported
from doccheck.llm_checked import reply_format, verify
from doccheck.schema import load_schema

PATH = "schemas/invoice.yaml"
CONFIG = yaml.safe_load(open(PATH))
MODEL = load_schema(PATH)


def reply(**changes):
    good = {
        "vendor_name": {"quote": "Test Shop", "value": "Test Shop"},
        "invoice_number": {"quote": "Invoice No.: A-17", "value": "A-17"},
        "invoice_date": {"quote": "Date: 09/14/2026", "value": "2026-09-14"},
        "subtotal": {"quote": "Subtotal $1,000.00", "value": 1000},
        "tax": {"quote": "Tax $80.00", "value": 80},
        "total": {"quote": "Total $1,080.00", "value": 1080},
        "line_items": [{"description": "Desk", "quantity": 4, "unit_price": 250, "amount": 1000}],
    }
    return {**good, **changes}


def test_good_invoice_needs_no_review():
    result = verify(reply(), CONFIG, MODEL)
    assert result["_review"] == [] and result["total"] == Decimal(1080)


def test_calculated_total_is_removed():
    total = {"quote": "Subtotal $1,000.00 Tax $80.00", "value": 1080}
    result = verify(reply(total=total), CONFIG, MODEL)
    assert result["total"] is None and "total" in result["_review"]


def test_same_quote_for_two_fields_is_flagged():
    copied = {"quote": "Subtotal $1,000.00", "value": 1000}
    result = verify(reply(total=copied), CONFIG, MODEL)
    assert {"subtotal", "total"} <= set(result["_review"])


def test_numbers_that_do_not_add_up_are_flagged():
    result = verify(reply(tax={"quote": "Tax $30.00", "value": 30}), CONFIG, MODEL)
    assert "tax" in result["_review"]
    row = {"description": "Desk", "quantity": None, "unit_price": 250, "amount": 1000}
    assert "line_items" in verify(reply(line_items=[row]), CONFIG, MODEL)["_review"]


def test_missing_required_field_is_flagged():
    empty = {"quote": None, "value": None}
    assert verify(reply(invoice_number=empty), CONFIG, MODEL)["_review"] == ["invoice_number"]


def test_empty_reply_does_not_crash():
    assert verify({}, CONFIG, MODEL)["vendor_name"] is None


def test_end_before_start_is_flagged():
    path = "schemas/prior_auth.yaml"
    config = yaml.safe_load(open(path))
    dates = {"start_date": {"quote": "from 05/01/2026", "value": "2026-05-01"},
             "end_date": {"quote": "to 04/01/2026", "value": "2026-04-01"}}
    assert {"start_date", "end_date"} <= set(verify(dates, config, load_schema(path))["_review"])


def test_support_understands_formats():
    assert is_supported(date(2026, 9, 14), "Issued 14 Sep 2026")
    assert is_supported(Decimal("1235.0"), "Due $1,235.00")
    assert not is_supported("Thurlow", "Caspian Finch")


def test_reply_format_covers_every_field():
    assert set(reply_format(CONFIG["fields"])["properties"]) == set(CONFIG["fields"])
