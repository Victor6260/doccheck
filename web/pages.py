"""The pages of the web app. app.py only puts them into a menu.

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
PICTURES = Path("assets/home")
PAGES = {}  # filled in by app.py, so that buttons can open another page
MODEL = "gemini-3.5-flash-lite"
GREEN, RED = (46, 125, 80), (200, 60, 40)

# Soft section colors. Red always means "check this" and green always means "accepted".
STYLE = """<style>
.block-container {padding-top: 5rem; max-width: 1200px;}
h1 {font-size: 2.4rem !important;}
.st-key-page, .st-key-items, .st-key-export, .st-key-step1, .st-key-step2, .st-key-step3,
.st-key-accepted, .st-key-check {border-radius: 12px; padding: 1.1rem 1.25rem;}
.st-key-page, .st-key-items, .st-key-export {background: #ffffff; border: 1px solid #dde4ea;}
.st-key-step1 {background: #edf4fa; border: 1px solid #cfe0ee;}
.st-key-check, .st-key-step2 {background: #fdf3f0; border: 1px solid #f0d3cb;}
.st-key-accepted, .st-key-step3 {background: #f0f7f3; border: 1px solid #cfe3d7;}
.st-key-page img {max-height: 72vh; object-fit: contain;}
/* On a wide screen the document stays in view while the form scrolls. */
@media (min-width: 641px) {
  [data-testid="stColumn"]:has(> div .st-key-page) {
    position: sticky; top: 4rem; align-self: flex-start;}
}
/* On a phone, step 2 keeps its text above its picture like the other steps. */
@media (max-width: 640px) {
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:last-child .st-key-step2) {
    flex-direction: column-reverse;}
}
</style>"""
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
    box, button = st.columns([7, 2], vertical_alignment="bottom")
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
            with st.container(key="check"):
                st.subheader(f"Check {len(to_check)} of {len(fields)} values")
                for field in to_check:
                    answers[field["name"]] = field_row(doc_id, field)
        with st.container(key="accepted"):
            st.subheader("Accepted" if to_check else f"All {len(fields)} values accepted")
            for field in accepted:
                answers[field["name"]] = field_row(doc_id, field)

    with page_side, st.container(key="page"):
        st.image(draw_boxes(image, fields, focus if focus_doc == doc_id else None),
                 width="stretch")
        st.caption("Green: accepted. Red: needs a check. Press Find to highlight one value.")

    if tables:
        with st.container(key="items"):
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
    with st.container(key="export"):
        st.download_button("Download CSV", output.getvalue(), f"{doc_id}.csv", "text/csv",
                           type="primary")
        if waiting:
            st.caption(f"{waiting} value{'s' if waiting > 1 else ''} not checked yet. "
                       "The file marks this.")


def home():
    left, right = st.columns([6, 5], gap="large", vertical_alignment="center")
    with left:
        st.title("AI fills in the form. DocCheck tells you which values to check.")
        st.write("Companies copy invoices and insurance letters into spreadsheets by hand. AI is "
                 "faster, but when something is missing it sometimes makes up a value.")
        alone = summary(f"llm_simple_{MODEL}")
        if alone:
            st.write(f"In our test, Gemini alone made up a value for "
                     f"**{alone['Made up with no warning']}** missing fields.")
        if st.button("Try an example", type="primary", key="try-top"):
            st.switch_page(PAGES["examples"])
    right.image(PICTURES / "hero.png", width="stretch")

    st.divider()
    st.header("How it works")
    steps = [
        ("Pick a document", "step1.png",
         "Choose an invoice or an insurance letter. AI reads it and fills in the form."),
        ("Check the red values", "step2.png",
         "Each one says why it is doubtful and where it came from. Fix it or confirm it."),
        ("Download the result", "step3.png",
         "Every value keeps its status, so you can see what a person has checked."),
    ]
    for number, (title, picture, text) in enumerate(steps, 1):
        # Steps take turns on the left and the right.
        first, second = st.columns(2, gap="large", vertical_alignment="center")
        words, image = (first, second) if number % 2 else (second, first)
        with words, st.container(key=f"step{number}"):
            st.subheader(f"Step {number}: {title}")
            st.write(text)
        image.image(PICTURES / picture, width="stretch")
    if st.button("Try an example", type="primary", key="try-bottom"):
        st.switch_page(PAGES["examples"])


def examples():
    st.title("Examples")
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
    st.title("Your document")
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
    st.title("Test results")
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
