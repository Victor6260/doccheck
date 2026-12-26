from datetime import date

from doccheck.baseline import parse_date, parse_invoice, parse_prior_auth
from doccheck.scoring import judge

INVOICE = """Test Shop
Invoice No.: A-17
Invoice Date: 09/14/2026
Description Qty Unit price Amount
Copy paper, case 4 $38.50 $154.00
Subtotal $154.00
Tax $9.24
Total $163.24
"""


def test_simple_invoice():
    result = parse_invoice(INVOICE)
    assert result["invoice_number"] == "A-17"
    assert result["invoice_date"] == "2026-09-14"
    assert (result["subtotal"], result["tax"], result["total"]) == ("154.00", "9.24", "163.24")
    assert result["line_items"][0]["description"] == "Copy paper, case"


def test_empty_page_gives_empty_fields():
    assert set(parse_invoice("").values()) == {None}
    assert set(parse_prior_auth("").values()) == {None}


def test_all_date_formats():
    for text in ("09/14/2026", "2026-09-14", "September 14, 2026", "14 Sep 2026"):
        assert parse_date(text) == str(date(2026, 9, 14))


def test_one_bad_row_makes_the_table_wrong():
    good = [{"description": "Pens", "quantity": 2}, {"description": "Lamp", "quantity": 1}]
    assert judge(good, [{"description": "pens", "quantity": 2}, good[1]]) == "correct"
    assert judge(good, good[:1]) == "wrong"
    assert judge(good, [good[0], {"description": "Lamp", "quantity": 7}]) == "wrong"
