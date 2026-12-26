import json
from types import SimpleNamespace

from google.genai import errors

from doccheck import llm, llm_simple

PDF = "samples/invoice_01.pdf"


def fake_gemini(monkeypatch, tmp_path, text):
    """Replace the real API, so tests are free and need no key."""
    calls = []

    def call(contents, config):
        calls.append(contents)
        usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=5,
                                thoughts_token_count=None)
        return SimpleNamespace(text=text, usage_metadata=usage), 1.5

    monkeypatch.setattr(llm, "call", call)
    monkeypatch.setattr(llm, "CACHE", tmp_path)
    monkeypatch.setattr(llm, "SECONDS_BETWEEN_CALLS", 0)
    return calls


def test_reply_is_saved_and_reused(monkeypatch, tmp_path):
    calls = fake_gemini(monkeypatch, tmp_path, json.dumps({"total": 323.83}))
    assert llm_simple.extract(PDF, "invoice") == {"total": 323.83}
    assert llm_simple.extract(PDF, "invoice") == {"total": 323.83}
    assert len(calls) == 1


def test_prompt_lists_every_field(monkeypatch, tmp_path):
    calls = fake_gemini(monkeypatch, tmp_path, "{}")
    llm_simple.extract(PDF, "invoice")
    assert all(name in calls[0][1] for name in ("vendor_name", "total", "unit_price"))


def test_busy_server_is_tried_again(monkeypatch):
    attempts = []

    def generate_content(**_):
        attempts.append(1)
        if len(attempts) < 3:
            raise errors.APIError(503, {"error": {"code": 503, "message": "overloaded"}})
        return "reply"

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(llm.genai, "Client", lambda **_: client)
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    reply, seconds = llm.call([], {})
    assert reply == "reply" and len(attempts) == 3 and seconds < 1


def test_broken_reply_counts_as_empty(monkeypatch, tmp_path):
    fake_gemini(monkeypatch, tmp_path, "Sorry, I cannot read this.")
    assert llm_simple.extract(PDF, "invoice") == {}
