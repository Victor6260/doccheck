import csv
import io
import json
from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from doccheck.explain import locate
from web import metrics
from web.review import current, decide, numbers, to_csv

INDEX = json.loads(Path("demo/index.json").read_text())
FIRST = json.loads(Path("demo/invoice_chatgpt_043_gap.json").read_text())["fields"]
DATE = "invoice_chatgpt_043_gap-invoice_date"


def open_page(monkeypatch, name):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = AppTest.from_string(f"from web import pages\npages.{name}()", default_timeout=30).run()
    assert not app.exception
    return app


def page_text(app):
    return " ".join(str(block.proto.body) for block in app.get("html"))


def headings(app):
    return [heading.value for heading in app.subheader]


def field(name):
    return next(item for item in FIRST if item["name"] == name)


# ---------- Pages ----------

def test_whole_app_starts_on_the_overview(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not app.exception
    assert "Try Live Demo" in [button.label for button in app.button]


def test_other_pages_open(monkeypatch):
    open_page(monkeypatch, "evaluation")
    open_page(monkeypatch, "local")
    assert len(open_page(monkeypatch, "upload").get("file_uploader")) == 1


def test_upload_is_in_the_menu_only_with_a_key(monkeypatch):
    from web import pages
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert not pages.can_upload()
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    assert pages.can_upload()


def test_every_example_opens(monkeypatch):
    app = open_page(monkeypatch, "demo")
    for item in INDEX:
        app.button_group[0].set_value(item["title"]).run()
        assert not app.exception
        assert ("Failure analysis" in headings(app)) == bool(item["failures"])


# ---------- Review ----------

@pytest.mark.parametrize("item", INDEX, ids=lambda item: item["title"])
def test_section_counts_add_up_to_the_totals(monkeypatch, item):
    app = open_page(monkeypatch, "demo")
    app.button_group[0].set_value(item["title"]).run()
    fields = json.loads(Path(f"demo/{item['id']}.json").read_text())["fields"]
    flagged = sum(field["review"] for field in fields)
    titles = headings(app) + [box.label for box in app.expander]
    assert f"Accepted automatically ({len(fields) - flagged})" in titles
    assert (f"Needs review ({flagged})" in titles) == (flagged > 0)


def test_mark_as_missing_then_undo(monkeypatch):
    app = open_page(monkeypatch, "demo")
    assert "Needs review (1)" in headings(app)
    app.button(key=f"{DATE}-missing").click().run()
    assert "Decided by you (1)" in headings(app)
    assert "Review complete. Ready to export." in [box.value for box in app.success]
    assert "Extracted: 2026-08-17" in page_text(app)  # the original value stays visible
    app.button(key=f"{DATE}-undo").click().run()
    assert "Needs review (1)" in headings(app) and not app.success


def test_typing_a_new_value_counts_as_corrected(monkeypatch):
    app = open_page(monkeypatch, "demo")
    app.text_input(key=f"{DATE}-value").set_value("2026-09-03")
    app.button(key=f"{DATE}-confirm").click().run()
    assert "Corrected by you" in page_text(app) and "2026-09-03" in page_text(app)


def test_an_accepted_value_can_be_typed_over(monkeypatch):
    app = open_page(monkeypatch, "demo")
    app.text_input(key="invoice_chatgpt_043_gap-tax-value").set_value("150.00").run()
    assert "Decided by you (1)" in headings(app) and "Needs review (1)" in headings(app)
    assert "Extracted: 152.88" in page_text(app)


def test_numbers_match_between_page_and_fields():
    tags = numbers(FIRST, {})
    assert set(tags) == {item["name"] for item in FIRST if item.get("boxes")}
    order = sorted(tags, key=lambda name: tags[name][0])
    assert order == ["vendor_name", "invoice_date", "invoice_number", "subtotal", "tax", "total"]


def test_decisions_stay_with_their_document(monkeypatch):
    app = open_page(monkeypatch, "demo")
    app.button(key=f"{DATE}-missing").click().run()
    app.button_group[0].set_value("Missing member ID").run()
    assert "Needs review (1)" in headings(app) and "Decided by you (1)" not in headings(app)
    app.button_group[0].set_value("Missing invoice date").run()
    assert "Decided by you (1)" in headings(app)


@pytest.mark.parametrize("typed, status", [
    ("2026-08-17", "confirmed"), (" 2026-08-17 ", "confirmed"), ("2026-09-03", "corrected"), ("", "missing")])
def test_decide(typed, status):
    assert decide(field("invoice_date"), typed)["status"] == status


def test_csv_keeps_status_original_value_and_warning():
    made = {"invoice_date": {"status": "missing", "value": ""}}
    rows = {row["field"]: row for row in csv.DictReader(io.StringIO(to_csv(FIRST, made)))}
    date = rows["invoice_date"]
    assert (date["value"], date["status"], date["extracted_value"]) == ("", "missing", "2026-08-17")
    assert "Customer order date" in date["warning"]
    assert (rows["total"]["value"], rows["total"]["status"]) == ("1951.48", "accepted")
    assert rows["line_items 1 quantity"]["value"] == "2"
    assert current(field("invoice_date"), {}) == ("2026-08-17", "needs review")


# ---------- Numbers ----------

def row(result, review="", expected="x"):
    return {"id": "a", "condition": "clean", "result": result, "review": review, "expected": expected}


def test_a_flagged_error_is_still_an_error_but_not_silent():
    t = metrics.measure([row("correct"), row("wrong"), row("wrong", "yes"),
                         row("fabricated", "yes", ""), row("fabricated", "", ""), row("correct", "yes", "")])
    assert (t["errors"], t["silent"], t["caught"]) == (4, 2, 2)
    assert (t["made_up"], t["made_up_silent"], t["absent"]) == (2, 1, 3)
    assert (t["accepted"], t["accepted_correct"], t["rightly_empty"]) == (3, 1, 1)


def test_numbers_on_the_home_page_come_from_the_results(monkeypatch):
    t = metrics.measure(metrics.load(metrics.GEMINI, "test"))
    assert (t["documents"], t["fields"], t["made_up"], t["absent"]) == (240, 1680, 39, 144)


def test_drop_compares_rates():
    assert metrics.drop((40, 100), (10, 100)) == "75%"
    assert metrics.drop((40, 100), (20, 200)) == "75%"


def test_relative_and_absolute_reductions_are_different_numbers():
    rates = [(40, 1000), (10, 1000)]
    assert metrics.drop(*rates) == "75%"
    assert metrics.points(*rates) == "3.0"


@pytest.fixture
def stand_in_run(monkeypatch, tmp_path):
    """Replace the unfinished test run with changed baseline rows. Only the page is tested, not the numbers."""
    from web import pages
    load = metrics.load

    def use(rows):
        monkeypatch.setattr(metrics, "load", lambda method, split: rows if (method, split) == (
            metrics.DOCCHECK, "test") else load(method, split))
        pages.saved_run.clear()
    rows = [dict(row, review="yes" if row["result"] == "fabricated" else "")
            for row in load(metrics.GEMINI, "test")]
    yield use, rows
    pages.saved_run.clear()


def test_pages_switch_to_the_final_test_when_it_is_complete(monkeypatch, stand_in_run):
    use, rows = stand_in_run
    use(rows)
    home, results = page_text(open_page(monkeypatch, "overview")), page_text(open_page(monkeypatch, "evaluation"))
    assert "in progress" not in results and "Effect of DocCheck" not in results
    assert "relative reduction in silent errors compared with Gemini alone (64 to 25)" in home
    assert "of automatically accepted fields are correct" in home and "human review" in home
    assert "Final test on 240 synthetic documents and 1,680 fields" in home


def test_an_incomplete_test_run_is_not_shown(monkeypatch, stand_in_run):
    use, rows = stand_in_run
    use(rows[:560])
    assert "in progress" in page_text(open_page(monkeypatch, "evaluation"))
    assert "relative reduction" not in page_text(open_page(monkeypatch, "overview"))


def test_locate_prefers_the_right_context():
    texts = ["Ordered", "$5.00", "Total", "$5.00"]
    words = [(text, i, (i * 10, 0, i * 10 + 8, 8)) for i, text in enumerate(texts)]
    assert locate(words, Decimal("5"), "Total $5.00") == [[30, 0, 38, 8]]
    assert locate(words, None, None) == []
