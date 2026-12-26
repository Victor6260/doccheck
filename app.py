"""The web page.  Run it with:  streamlit run app.py

The examples are saved files, so visitors never call the API. Uploading appears
only when the person running the app has set their own GEMINI_API_KEY.
"""
import csv
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from PIL import Image, ImageDraw

load_dotenv()
DEMO = Path("demo")
RESULTS = Path("results")
MODEL = "gemini-3.5-flash-lite"
GREEN, RED = (46, 125, 80), (200, 60, 40)
VERSIONS = [
    ("OCR and rules, no AI", "baseline"),
    ("Gemini alone", f"llm_simple_{MODEL}"),
    ("Gemini with checks (this tool)", f"llm_verified_{MODEL}"),
]


def nice(name):
    return name.replace("_", " ").capitalize().replace(" id", " ID")


def draw_boxes(image, fields, focus):
    """Outline every source on the page. The selected field is filled in."""
    page = image.convert("RGB")
    draw = ImageDraw.Draw(page, "RGBA")
    for field in fields:
        color = RED if field["review"] else GREEN
        for left, top, right, bottom in field.get("boxes", []):
            chosen = field["name"] == focus
            draw.rectangle([left - 5, top - 5, right + 5, bottom + 5], outline=color,
                           width=4 if chosen else 2, fill=(*color, 60) if chosen else None)
    # Cut off the empty margins and the footer, so the text is easier to read.
    ink = page.convert("L").point(lambda v: 255 if v < 128 else 0)
    ink = ink.crop((0, 0, page.width, int(page.height * 0.94)))
    left, top, right, bottom = ink.getbbox() or (0, 0, *page.size)
    return page.crop((max(0, left - 40), max(0, top - 40),
                      min(page.width, right + 40), min(page.height, bottom + 40)))


def field_row(doc_id, field):
    """One value of the form. Returns the current value and its status."""
    key = f"{doc_id}-{field['name']}"
    box, button = st.columns([5, 1], vertical_alignment="bottom")
    value = box.text_input(nice(field["name"]), value=field["value"] or "", key=f"{key}-value",
                           placeholder="Not in the document")
    if field["boxes"] and button.button("Find", key=f"{key}-find", help="Show it on the page"):
        st.session_state["focus"] = (doc_id, field["name"])
        st.rerun()
    if field["review"]:
        for reason in field["reasons"]:
            st.markdown(f":red[{reason}]")
    if field["quote"]:
        st.caption(f"Source: {field['quote']}")
    checked = field["review"] and st.checkbox("I checked this", key=f"{key}-ok")
    if value != (field["value"] or ""):
        return value, "edited"
    if checked:
        return value, "confirmed"
    return value, "needs review" if field["review"] else "accepted"


def review_page(doc_id, image, document):
    fields = [field for field in document["fields"] if field["type"] != "list"]
    tables = [field for field in document["fields"] if field["type"] == "list"]
    to_check = [field for field in fields if field["review"]]
    accepted = [field for field in fields if not field["review"]]
    focus_doc, focus = st.session_state.get("focus", (None, None))
    page_side, form_side = st.columns([6, 5], gap="large")

    with form_side:
        answers = {}
        if to_check:
            st.subheader(f"Check {len(to_check)} of {len(fields)} values")
            for field in to_check:
                with st.container(border=True):
                    answers[field["name"]] = field_row(doc_id, field)
        st.subheader("Accepted" if to_check else f"All {len(fields)} values accepted")
        for field in accepted:
            answers[field["name"]] = field_row(doc_id, field)

    with page_side:
        st.image(draw_boxes(image, fields, focus if focus_doc == doc_id else None),
                 width="stretch")
        st.caption("Green: accepted. Red: needs a check. Press Find to highlight one value.")

    for table in tables:
        st.subheader(nice(table["name"]))
        for reason in table["reasons"]:
            st.markdown(f":red[{reason}]")
        rows = [{nice(name): value for name, value in row.items()} for row in table["rows"]]
        st.dataframe(rows, hide_index=True, width="stretch")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["field", "value", "status"])
    for field in fields:
        writer.writerow([field["name"], *answers[field["name"]]])
    for table in tables:
        for number, row in enumerate(table["rows"], 1):
            status = "needs review" if table["review"] else "accepted"
            for name, value in row.items():
                writer.writerow([f"{table['name']} {number} {name}", value, status])
    waiting = sum(status == "needs review" for _, status in answers.values())
    st.download_button("Download CSV", output.getvalue(), f"{doc_id}.csv", "text/csv", type="primary")
    if waiting:
        st.caption(f"{waiting} value{'s' if waiting > 1 else ''} not checked yet. "
                   "The file says so next to them.")


def examples():
    index = json.loads((DEMO / "index.json").read_text())
    notes = {item["title"]: item for item in index}
    title = st.pills("Example documents", list(notes), default=index[0]["title"],
                     required=True)
    item = notes[title]
    st.info(item["note"])
    review_page(item["id"], Image.open(DEMO / f"{item['id']}.png"),
                json.loads((DEMO / f"{item['id']}.json").read_text()))


@st.cache_data(show_spinner="Reading the document. This can take a minute.", max_entries=20)
def read_upload(data, doc_type):
    os.environ.setdefault("DOCCHECK_MODEL", MODEL)
    from doccheck import llm
    from doccheck.explain import analyse

    # Uploads go to a temporary folder that is deleted afterwards, never into the project.
    with tempfile.TemporaryDirectory() as folder:
        llm.CACHE = Path(folder)
        path = Path(folder) / f"{hashlib.sha256(data).hexdigest()[:16]}.pdf"
        path.write_bytes(data)
        try:
            return analyse(path, doc_type)
        except SystemExit as stopped:  # llm.py stops the program when Gemini is unavailable
            raise RuntimeError(str(stopped).strip()) from None


def upload():
    if not os.environ.get("GEMINI_API_KEY"):
        st.write("Uploading works when you run this app on your own computer with your own free "
                 "Gemini API key. The README has the steps. This public page only shows saved "
                 "examples.")
        return
    st.warning("The file is sent to Google Gemini. Use made-up or public documents only, never "
               "real patient records.")
    doc_types = sorted(path.stem for path in Path("schemas").glob("*.yaml"))
    doc_type = st.selectbox("Document type", doc_types, format_func=nice)
    file = st.file_uploader("PDF (only the first page is read)", type="pdf")
    if file:
        try:
            image, document = read_upload(file.getvalue(), doc_type)
        except Exception as error:
            st.error(f"This document could not be read. {error}")
            return
        review_page(hashlib.sha256(file.getvalue()).hexdigest()[:8], image, document)


def summary(name):
    """Read one results file and count what matters."""
    path = RESULTS / f"{name}_test.csv"
    if not path.exists():
        return None
    with open(path) as file:
        rows = list(csv.DictReader(file))
    silent = [row for row in rows if row["result"] != "correct" and not row["review"]]
    empty = [row for row in rows if row["expected"] == ""]
    made_up = sum(row["result"] == "fabricated" for row in silent)
    return {
        "Correct": f"{sum(row['result'] == 'correct' for row in rows) / len(rows):.1%}",
        "Wrong with no warning": f"{len(silent)} of {len(rows)}",
        "Made up with no warning": f"{made_up} of {len(empty)}",
        "Sent to a person": f"{sum(bool(row['review']) for row in rows) / len(rows):.0%}",
    }


def results():
    st.write("Each version read the same 240 test documents once. They are synthetic invoices and "
             "insurance approval letters: clean, blurry, rotated, marked with a pen, or with a "
             "field removed.")
    table = []
    for title, name in VERSIONS:
        numbers = summary(name) or dict.fromkeys(
            ["Correct", "Wrong with no warning", "Made up with no warning", "Sent to a person"],
            "Not run yet")
        table.append({"Version": title, **numbers})
    st.table(table)
    st.markdown(
        "**Wrong with no warning** counts wrong, missed and made-up values that the tool did not "
        "mark for a check. These are the errors a user would not notice.\n\n"
        "**Made up with no warning** counts values given for fields that are not in the "
        "document.\n\n"
        "The documents are synthetic, so results on real scans will differ. The pen marks use a "
        "handwriting font.")


st.set_page_config("DocCheck", layout="wide")
st.title("DocCheck")
st.write("Reads a document, fills in a form, and tells you which values to check before you "
         "trust them.")
examples_tab, upload_tab, results_tab = st.tabs(["Examples", "Your document", "Test results"])
with examples_tab:
    examples()
with upload_tab:
    upload()
with results_tab:
    results()
