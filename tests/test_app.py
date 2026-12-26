import json
from decimal import Decimal
from pathlib import Path

from streamlit.testing.v1 import AppTest

from doccheck.explain import locate

INDEX = json.loads(Path("demo/index.json").read_text())


def open_app(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    return AppTest.from_file("../app.py", default_timeout=30).run()


def test_every_example_opens(monkeypatch):
    app = open_app(monkeypatch)
    for item in INDEX:
        app.button_group[0].set_value(item["title"]).run()
        assert not app.exception
        assert item["note"] in [box.value for box in app.info]


def test_public_page_has_no_upload(monkeypatch):
    app = open_app(monkeypatch)
    assert not app.get("file_uploader")


def test_checking_a_value_updates_the_message(monkeypatch):
    app = open_app(monkeypatch)
    assert any("1 value not checked" in text.value for text in app.caption)
    app.checkbox[0].check().run()
    assert not any("not checked yet" in text.value for text in app.caption)


def test_locate_prefers_the_right_context():
    texts = ["Ordered", "$5.00", "Total", "$5.00"]
    words = [(text, i, (i * 10, 0, i * 10 + 8, 8)) for i, text in enumerate(texts)]
    assert locate(words, Decimal("5"), "Total $5.00") == [[30, 0, 38, 8]]
    assert locate(words, None, None) == []
