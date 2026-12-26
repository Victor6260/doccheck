"""Send one page to Gemini and save the reply, so no document is ever paid for twice."""
import hashlib
import io
import json
import os
import time
from pathlib import Path
from statistics import median

import pypdfium2 as pdfium
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv()  # reads GEMINI_API_KEY from the .env file, which git ignores
MODEL = os.environ.get("DOCCHECK_MODEL", "gemini-3.8-flash")
SECONDS_BETWEEN_CALLS = 6  # from start to start, to stay under the free tier's requests-per-minute limit
CACHE = Path("results/cache")
RETRY_WAITS = [10, 30, 60]
TIMEOUT = 120  # seconds before a silent request is tried again
used = {}  # document name -> its saved replies in this run
last_call = 0.0


def page_image(pdf_path):
    """The same 200 dpi picture that the OCR baseline reads, so the comparison is fair."""
    page = pdfium.PdfDocument(pdf_path)[0]
    buffer = io.BytesIO()
    page.render(scale=200 / 72).to_pil().save(buffer, "PNG")
    return buffer.getvalue()


def call(contents, config):
    """Return the reply and how long the successful request took, without any waiting."""
    client = genai.Client(http_options=types.HttpOptions(timeout=TIMEOUT * 1000))
    for wait in [*RETRY_WAITS, None]:
        start = time.time()
        try:
            reply = client.models.generate_content(model=MODEL, contents=contents, config=config)
            return reply, time.time() - start
        except errors.APIError as error:
            if error.code not in (429, 499, 500, 502, 503, 504):
                raise SystemExit(f"\nGemini refused the request: {error}")
            problem = f"{error.code} {error.message}"
        except Exception as error:  # the SDK's network library decides the exact type
            if "timeout" not in type(error).__name__.lower():
                raise
            problem = f"no answer after {TIMEOUT} s"
        if wait is None:
            raise SystemExit(f"\nStopped: {problem}\nFinished documents are saved. "
                             "Run the same command later to continue.")
        print(f"\n  Gemini: {problem[:150]}\n  Trying again in {wait} s", flush=True)
        time.sleep(wait)


def ask(pdf_path, prompt, send_image=True, **config):
    """Return Gemini's JSON reply as a dict. Reuse the saved reply if nothing changed."""
    global last_call
    settings = json.dumps([MODEL, prompt, config], sort_keys=True)
    key = hashlib.sha256(settings.encode()).hexdigest()[:10]
    path = CACHE / f"{Path(pdf_path).stem}_{key}.json"
    if not path.exists():
        contents = [prompt]
        if send_image:
            image = types.Part.from_bytes(data=page_image(pdf_path), mime_type="image/png")
            contents = [image, prompt]
        time.sleep(max(0, last_call + SECONDS_BETWEEN_CALLS - time.time()))
        last_call = time.time()
        reply, seconds = call(contents, {"response_mime_type": "application/json", **config})
        usage = reply.usage_metadata
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "model": MODEL, "text": reply.text, "api_seconds": round(seconds, 2),
            "input_tokens": usage.prompt_token_count or 0,
            "output_tokens": (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0),
        }, indent=2))
    saved = json.loads(path.read_text())
    used.setdefault(Path(pdf_path).stem, []).append(saved)
    try:
        data = json.loads(saved["text"] or "")
    except json.JSONDecodeError:
        return {}
    if isinstance(data, list) and data:
        data = data[0]
    return data if isinstance(data, dict) else {}


def report():
    """Typical time and average tokens per document."""
    def average(name):
        return sum(reply[name] for replies in used.values() for reply in replies) / len(used)

    # Replies saved by the first version have no clean time, because it included waiting.
    times = [sum(reply["api_seconds"] for reply in replies) for replies in used.values()
             if all("api_seconds" in reply for reply in replies)]
    speed = f"median {median(times):.1f} s" if times else "time not measured"
    return (f"{MODEL}: {speed}, {average('input_tokens'):.0f} input tokens "
            f"and {average('output_tokens'):.0f} output tokens per document")
