from doccheck import llm_verified

PDF = "samples/invoice_01.pdf"
OCR = "Maple Street Office Supply Invoice No.: INV-20418"


def field(label, quote, value):
    return {"label": label, "quote": quote, "value": value}


def run(monkeypatch, changes, verdict):
    reply = {
        "vendor_name": field(None, "Maple Street Office Supply", "Maple Street Office Supply"),
        "invoice_number": field("Invoice No.", "Invoice No.: INV-20418", "INV-20418"),
        "invoice_date": field("Date", "Date: 09/14/2026", "2026-09-14"),
        "subtotal": field("Subtotal", "$84.00", 84), "tax": field("Tax", "$0.00", 0),
        "total": field("Total", "$84.00", 84),
        "line_items": [{"description": "Lamp", "quantity": 2, "unit_price": 42, "amount": 84}],
        **changes}
    asked = []

    def ask(pdf, prompt, send_image=True, **config):
        if send_image:
            return reply
        asked.append(prompt)
        names = config["response_json_schema"]["properties"]
        return {name: verdict.get(name, "same") for name in names}

    monkeypatch.setattr(llm_verified, "ask", ask)
    monkeypatch.setattr(llm_verified, "read_text", lambda *_, **__: OCR)
    return llm_verified.extract(PDF, "invoice"), asked


def test_good_document_needs_no_review(monkeypatch):
    record, asked = run(monkeypatch, {}, {})
    assert record["_review"] == [] and record["tax"] == 0 and len(asked) == 1


def test_estimate_number_is_not_an_invoice_number(monkeypatch):
    wrong = {"invoice_number": field("Estimate No.", "Estimate No. 5498", "5498")}
    record, _ = run(monkeypatch, wrong, {"invoice_number": "other"})
    assert record["invoice_number"] == "5498" and "invoice_number" in record["_review"]


def test_value_without_label_is_flagged(monkeypatch):
    record, asked = run(monkeypatch, {"total": field(None, "$84.00", 84)}, {})
    assert "total" in record["_review"] and "- total" not in asked[0]


def test_unusual_label_is_fine_if_the_rows_add_up(monkeypatch):
    unusual = {"subtotal": field("Tuition", "Tuition $84.00", 84)}
    record, _ = run(monkeypatch, unusual, {"subtotal": "other"})
    assert record["_review"] == []


def test_date_split_over_two_lines_is_understood(monkeypatch):
    dates = {"invoice_date": field("Date", "Date: September 14,\n2026", "09/14/2026")}
    record, _ = run(monkeypatch, dates, {})
    assert str(record["invoice_date"]) == "2026-09-14" and record["_review"] == []


def test_misread_name_is_flagged_but_kept(monkeypatch):
    name = "Maple Stret Office Supply"
    record, _ = run(monkeypatch, {"vendor_name": field(None, name, name)}, {})
    assert record["vendor_name"] == name and record["_review"] == ["vendor_name"]
