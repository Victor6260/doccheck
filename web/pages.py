"""The four pages of the website. app.py puts them into the menu.

The examples are saved files, so visitors never call the API. Uploading appears
only when the person running the app has set their own GEMINI_API_KEY.
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from PIL import Image

from web import metrics as m
from web.images import sharpen
from web.review import nice, workspace
from web.theme import ACCENT, GITHUB, badge, bars, icon, metrics, table, text

load_dotenv()
DEMO = Path("demo")
SAMPLE = Path("data/docs/invoice_claude_002.pdf")
PAGES = {}  # filled in by app.py, so that buttons can open another page
METHODS = [("OCR and rules", m.OCR, "#94A3B8"), ("Gemini alone", m.GEMINI, "#93B4F5"),
           ("Gemini + DocCheck", m.DOCCHECK, ACCENT)]


def go(label, page, key, **style):
    if st.button(label, key=key, **style):
        st.switch_page(PAGES[page])


def footer():
    with st.container(key="footer", horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        text("DocCheck. Built by Junfu Chen, Johns Hopkins University.", "dc-small")
        with st.container(horizontal=True, width="content", gap="medium"):
            st.page_link(GITHUB, label="GitHub")
            if PAGES:
                st.page_link(PAGES["evaluation"], label="Evaluation")
                st.page_link(PAGES["local"], label="Run Locally")


@st.cache_data
def saved_run(method, split):
    rows = m.load(method, split)
    if rows and split == "test" and not m.same_fields(rows, m.load(m.OCR, "test")):
        return None  # an incomplete run is not a result
    return rows and {"totals": m.measure(rows), "conditions": m.by_condition(rows)}


# ---------- Overview ----------

def hero():
    words, picture = st.columns([52, 48], gap="large", vertical_alignment="center")
    with words:
        st.html('<p class="dc-eyebrow">DOCUMENT AI · EXTRACTION VALIDATION</p>'
                '<h1 class="dc-hero">Catch AI extraction errors before they reach your spreadsheet.</h1>'
                '<p class="dc-lead">DocCheck checks AI-extracted fields against the original document, '
                'flags suspicious values, and lets you review the evidence before exporting.</p>')
        with st.container(horizontal=True, gap="small"):
            go("Try Live Demo", "demo", "hero-demo", type="primary", icon=":material/arrow_forward:",
               icon_position="right")
            go("View Evaluation", "evaluation", "hero-evaluation")
        text("Interactive examples · No sign-up or API key required", "dc-small")
    with picture, st.container(key="preview"):
        text("Source document", "dc-label")
        st.image("assets/home/source.png", width="stretch")
        st.html(f'<p class="dc-label">Extracted field</p><div class="dc-row"><p class="dc-value">'
                f'Invoice date: 2026-08-17</p>{badge("needs review")}</div>'
                '<p class="dc-warning" style="margin-top:8px">It is printed as "Customer order date", '
                'which may not be the invoice date.</p>')
        text("The value is on the page. It was assigned to the wrong field.", "dc-small")


def benchmark():
    alone, checked = saved_run(m.GEMINI, "test"), saved_run(m.DOCCHECK, "test")
    if not alone:
        return
    alone = alone["totals"]
    st.space("small")
    if checked:
        checked = checked["totals"]
        silent, made_up = m.silent_rates(alone, checked), m.made_up_rates(alone, checked)
        st.html(metrics([
            (m.drop(*silent), "relative reduction in silent errors compared with Gemini alone "
             f"({alone['silent']} to {checked['silent']})"),
            (m.drop(*made_up), "relative reduction in made-up values without a warning "
             f"({alone['made_up_silent']} to {checked['made_up_silent']})"),
            (m.share(checked["accepted_correct"], checked["accepted"]),
             "of automatically accepted fields are correct"),
            (m.share(checked["flagged"], checked["fields"]), "of fields go to human review"),
        ]))
        text(f"Final test on {checked['documents']} synthetic documents and {checked['fields']:,} fields "
             "that were not used to design the checks.", "dc-small")
    else:
        st.html(metrics([
            (m.share(alone["made_up"], alone["absent"]),
             f"of missing fields filled in by Gemini alone ({alone['made_up']} of {alone['absent']})"),
            (alone["silent"], "errors by Gemini alone, none with a warning"),
            (f"{alone['fields']:,}", "fields evaluated"),
            (alone["documents"], "synthetic test documents"),
        ]))
    go("Full evaluation and methodology", "evaluation", "benchmark-evaluation", type="tertiary",
       icon=":material/arrow_forward:", icon_position="right")


def how_it_works():
    st.header("How it works", anchor=False)
    cards = [
        ("extract", "01", "Extract", "Gemini reads the page of an invoice or insurance approval letter "
         "and returns structured fields, each with the text it was taken from."),
        ("validate", "02", "Validate", "Rule-based validation checks source evidence, arithmetic "
         "consistency and date order, with additional label and OCR verification."),
        ("review", "03", "Review and export", "You see the flagged fields first, with the reason and the "
         "place on the page. The CSV keeps the status of every value."),
    ]
    st.html('<div class="dc-cards">' + "".join(
        f'<div class="dc-card">{icon(name)}<h3><span class="dc-step">{number}</span>{title}</h3>'
        f'<p class="dc-text">{words}</p></div>' for name, number, title, words in cards) + "</div>")


def under_the_hood():
    st.header("Under the hood", anchor=False)
    steps = [
        ("Page image", "PDF rendered with PDFium"),
        ("Extraction", "Gemini returns value, label and quote as JSON"),
        ("Evidence match", "The value must appear in its quote"),
        ("Validation", "Labels, arithmetic, dates and OCR spelling"),
        ("Human review", "Confirm, correct or mark as missing"),
        ("CSV export", "Values, status and original warning"),
    ]
    st.html('<div class="dc-flow">' + "".join(
        f"<div><b>{title}</b>{words}</div>" for title, words in steps) + "</div>")
    left, right = st.columns(2, gap="medium")
    with left:
        with st.expander("Evidence matching"):
            text("The model has to quote the text behind each value. Code then looks for the value in "
                 "that quote and understands different date and number formats. A total that the model "
                 "calculated by itself has no matching text, so it is removed and flagged.")
        with st.expander("Label validation"):
            text("A second Gemini call sees only the printed label, not the page, and decides if it "
                 "names the field. This separates an order date from an invoice date. If the line items "
                 "add up to the subtotal, the arithmetic counts as better proof than the label.")
        with st.expander("Consistency rules"):
            text("Each document type has a YAML schema that lists its fields and rules, such as "
                 "subtotal plus tax equals total. A new document type needs a new schema file, not new "
                 "extraction code.")
    with right:
        with st.expander("OCR cross-check"):
            text("Tesseract reads names and IDs again, independently of Gemini. If it does not find the "
                 "same text, the field is flagged. OCR also locates each value on the page for the "
                 "highlights in the demo.")
        with st.expander("Synthetic dataset"):
            text("A script turns 200 pieces of written content into 400 documents with answer keys: "
                 "clean, blurry, rotated, with pen marks, or with one field removed.")
        with st.expander("Automated evaluation"):
            text("Every method runs through the same script, which judges each field as correct, wrong, "
                 "missed or made up and records if it was flagged. Model replies are saved, so checks "
                 "can be scored again without new API calls.")
    text("Python · Gemini API · Pydantic · Tesseract · PDFium · Pillow · Streamlit · pytest", "dc-tools")
    with st.container(horizontal=True, gap="small"):
        st.link_button("View source code", GITHUB, icon=":material/code:")
        go("Evaluation methodology", "evaluation", "hood-evaluation")


def overview():
    hero()
    benchmark()
    how_it_works()
    under_the_hood()
    footer()


# ---------- Live demo ----------

@st.cache_data
def demo_index():
    return json.loads((DEMO / "index.json").read_text())


@st.cache_data
def demo_document(doc_id):
    return (Image.open(DEMO / f"{doc_id}.png").convert("RGB"),
            json.loads((DEMO / f"{doc_id}.json").read_text()))


def failure_analysis(document, failures):
    st.subheader("Failure analysis", anchor=False)
    text("Both values below were accepted automatically, and both are wrong. Accepted means that no "
         "check objected. It does not mean the value is correct.")
    accepted = {field["name"]: field for field in document["fields"]}
    st.html(table(
        ["Field", "Accepted by DocCheck", "Ground truth", "Why the checks missed it"],
        [[nice(item["name"]),
          (accepted[item["name"]]["value"], f'Printed as: {accepted[item["name"]]["quote"]}'),
          item["truth"] or ("Empty", "Not printed on this invoice"), item["why"]]
         for item in failures]))
    go("How silent errors are measured", "evaluation", "failure-evaluation", type="tertiary",
       icon=":material/arrow_forward:", icon_position="right")


def demo():
    st.title("Document Review", anchor=False)
    text("Review saved extraction results from five synthetic documents. Confirm, correct or empty the "
         "flagged fields, then export. No API key needed.")
    index = {item["title"]: item for item in demo_index()}
    title = st.segmented_control("Example", list(index), default=next(iter(index)), required=True,
                                 label_visibility="collapsed")
    item = index[title]
    text(item["note"])
    image, document = demo_document(item["id"])
    if item["failures"]:
        failure_analysis(document, item["failures"])
    workspace(item["id"], image, document, wrong=[failure["name"] for failure in item["failures"]])
    footer()


# ---------- Evaluation ----------

def results_table(runs):
    rows = []
    for name, run in runs:
        t = run["totals"]
        rows.append([
            name,
            (m.share(t["correct"], t["fields"]), f"{t['correct']:,} of {t['fields']:,} fields"),
            (m.share(t["silent"], t["fields"]), f"{t['silent']:,} of {t['fields']:,} fields"),
            (m.share(t["made_up_silent"], t["absent"]), f"{t['made_up_silent']} of {t['absent']} missing fields"),
            (m.share(t["flagged"], t["fields"]), f"{t['flagged']:,} of {t['fields']:,} fields"),
        ])
    return table(["Method", "Correct values", "Silent errors", "Made-up values, no warning",
                  "Sent to a person"], rows)


def charts(runs, colors):
    left, right = st.columns(2, gap="medium")
    with left, st.container(key="chart1"):
        text("Silent errors, share of all fields", "dc-label")
        st.html(bars([(name, run["totals"]["silent"] / run["totals"]["fields"],
                       m.share(run["totals"]["silent"], run["totals"]["fields"]), colors[name])
                      for name, run in runs]))
    with right, st.container(key="chart2"):
        text("Made-up values with no warning, share of missing fields", "dc-label")
        st.html(bars([(name, run["totals"]["made_up_silent"] / run["totals"]["absent"],
                       m.share(run["totals"]["made_up_silent"], run["totals"]["absent"]), colors[name])
                      for name, run in runs]))


def comparison(before, after, colors, runs, where):
    """Gemini alone against Gemini + DocCheck: how big the change is and which step caused it."""
    silent = m.silent_rates(before, after)
    text(f"Silent errors went from {before['silent']} to {after['silent']}. That is a relative reduction of "
         f"{m.drop(*silent)}, or {m.points(*silent)} percentage points ({m.share(*silent[0])} to "
         f"{m.share(*silent[1])} of all fields). In return, a person looks at "
         f"{m.share(after['flagged'], after['fields'])} of the fields.")
    charts(runs, colors)
    st.header("Where does the improvement come from?", anchor=False)
    text("DocCheck changes two things. It asks Gemini in a different way, which changes the values. Then it "
         "flags doubtful values, which changes only what a person is told.")
    st.html(table(["Step", "Errors", "Made-up values"], [
        [("Gemini alone", "Short prompt, no warnings"), before["errors"], before["made_up"]],
        [("Extraction in DocCheck", "Stricter prompt that asks for a label and a quote, then evidence matching"),
         after["errors"], after["made_up"]],
        [("Validation in DocCheck", "Errors left without a warning after flagging"),
         after["silent"], after["made_up_silent"]]]))
    validation_quality(after, where)


def validation_quality(t, where):
    """How well the flags work, which is a different question from how well the model reads."""
    st.header("How good are the flags?", anchor=False)
    text(f"These numbers describe the validation step on the {where}, not the reading itself. A flagged "
         "error still counts as an error, because a person has to fix it.")
    false_alarms = t["flagged"] - t["caught"] - t["rightly_empty"]
    st.html(table(["Measure", "Result", "Meaning"], [
        ["Error detection recall", (m.share(t["caught"], t["errors"]), f"{t['caught']} of {t['errors']} errors"),
         "Errors that were flagged"],
        ["Error detection precision", (m.share(t["caught"], t["flagged"]), f"{t['caught']} of {t['flagged']} flags"),
         "Flags that pointed to an error"],
        ["Accuracy of accepted fields",
         (m.share(t["accepted_correct"], t["accepted"]), f"{t['accepted_correct']:,} of {t['accepted']:,} fields"),
         "Correct among the fields nobody is asked to check"],
        ["Human review rate", (m.share(t["flagged"], t["fields"]), f"{t['flagged']} of {t['fields']:,} fields"),
         "The cost of the checks"],
    ]))
    text(f"Precision is low for two reasons. {t['rightly_empty']} flags are required fields that are really "
         "missing from the document. The model left them empty, which is correct, and a person still has to "
         f"be told. The other {false_alarms} are false alarms.")


def methodology():
    st.header("Methodology and limitations", anchor=False)
    with st.expander("How were the documents made?"):
        text("Claude and ChatGPT each wrote the content of 50 invoices and 50 insurance approval letters. "
             "A script chose the layout, calculated the totals and produced the PDFs with a fixed random "
             "seed. Some were blurred, rotated or given pen marks. Each piece of content appears twice: "
             "once in the core set, and once in a gap set with one more field removed.")
    with st.expander("How was the ground truth defined?"):
        text("The script that prints a document also writes its answer key, so nothing was labelled by "
             "hand. If the script removed a field, the right answer is empty. Text is compared without "
             "regard to capital letters and spacing. The line item table counts as one field, and every "
             "row has to match.")
    with st.expander("Is every invoice date clearly labelled?"):
        text("No. The invoices use many different labels on purpose, and in roughly a quarter of them the "
             "date has a service or event label, such as Move Date, Delivery Date or Order Date. The answer "
             "key counts that date as the invoice date, because the content was written that way and no "
             "other date for the invoice is printed. A person could reasonably leave such a field empty, so "
             "part of the date errors and flags come from this choice. It is the same for every method.")
    with st.expander("Why do the two Gemini methods have different accuracy?"):
        text("They use the same model and the same page image, but not the same prompt. Gemini alone gets the "
             "list of fields with short descriptions. DocCheck also tells it not to guess, and asks for the label "
             "and an exact quote with every value. These are separate model calls, so the raw values differ.")
        text("Flagging never changes a value, so it cannot raise the share of correct values. The evidence "
             "match can, because it removes a value that its own quote does not contain. On the development "
             "set it removed one correct value and fixed no error, so the gain in accuracy there comes from "
             "the prompt. Gemini's answers also vary a little between runs, so small differences in accuracy "
             "should not be read as an effect of the checks.")
    with st.expander("What is a silent error?"):
        text("A value that is wrong, missed or made up, and that the tool did not flag. A user would not "
             "notice it. OCR and Gemini alone have no warnings, so all their errors are silent.")
    with st.expander("How were missing fields evaluated?"):
        text("For every field that was removed, any returned value counts as made up. That includes a "
             "total the model calculated by itself, because nothing on the page confirms it.")
    with st.expander("Were test documents kept apart from development?"):
        text("Yes. 80 of the 200 pieces of content are for development and 120 for the final test. Both "
             "versions of the same content stay on the same side. The checks were designed by looking at "
             "development errors only, and each method runs once on the test documents. The gap set was "
             "added to both sides after development results showed that Gemini fills in missing fields, "
             "and before any test run.")
    with st.expander("Known limitations"):
        st.markdown(
            "- All documents are synthetic, and the pen marks use a handwriting font. Results on real "
            "scans will differ.\n"
            "- Two document types, one page each, in English.\n"
            "- One model, Gemini 3.5 Flash-Lite. Its answers vary a little between runs.\n"
            "- The label check can give different answers for the same label. The Missed detection example "
            "in the demo shows this.\n"
            "- If Gemini misreads a word and OCR does too, no check notices.")
    with st.expander("Reproduce the evaluation"):
        st.code("python -m scripts.make_dataset\n"
                "python -m scripts.evaluate baseline\n"
                f"python -m scripts.evaluate llm_simple --model {m.MODEL}\n"
                f"python -m scripts.evaluate llm_verified --model {m.MODEL}", language="bash")
        text("These commands score the development set. Saved Gemini replies in results/cache are reused, "
             "so they need no API calls. Test results are stored in results/, one row per field.")


def evaluation():
    st.title("Evaluation & Results", anchor=False)
    text("How often does each method get a field wrong, and how often does it warn you?")
    colors = {name: color for name, _, color in METHODS}
    test = [(name, saved_run(method, "test")) for name, method, _ in METHODS]
    test = [(name, run) for name, run in test if run]
    dev = [(name, saved_run(method, "dev")) for name, method, _ in METHODS[1:]]
    dev = [(name, run) for name, run in dev if run]
    size = test[0][1]["totals"]
    st.html(metrics([
        (size["documents"], "synthetic test documents"), (f"{size['fields']:,}", "fields per method"),
        (size["absent"], "fields removed on purpose"), (2, "document types")], compact=True))
    complete = len(test) == len(METHODS)

    st.header("Final test" if complete else "Final test: baselines", anchor=False)
    text("240 documents that were not used to design the checks. One run per method.")
    st.html(results_table(test))
    if complete:
        before, after = test[1][1]["totals"], test[2][1]["totals"]
        comparison(before, after, colors, test, "test set")
    else:
        text("DocCheck's own test run is in progress and appears here when all 240 documents are done. "
             "Until then, the comparison below uses the development set.", "dc-small")

    if len(dev) == 2 and not complete:
        before, after = dev[0][1]["totals"], dev[1][1]["totals"]
        st.header("Effect of DocCheck: development set", anchor=False)
        text(f"{before['documents']} documents and {before['fields']:,} fields. The checks were designed on "
             "these documents, so expect this result to be better than the final test.")
        st.html(results_table(dev))
        comparison(before, after, colors, dev, "development set")

    with st.expander("Gemini alone on each kind of document"):
        conditions = dict(test).get("Gemini alone", {}).get("conditions", {})
        names = {"missing": "One field removed", "handwritten": "Simulated pen marks"}
        st.html(table(["Test documents", "Correct values"], [
            [names.get(name, name.replace("gap ", "Gap set, ").capitalize()),
             (m.share(right, total), f"{right} of {total} fields")]
            for name, (right, total) in conditions.items()]))
    methodology()
    footer()


def can_upload():
    """Reading a new document needs an API key, which only a local copy has."""
    return bool(os.environ.get("GEMINI_API_KEY"))


def read_upload(data, doc_type):
    """Read one uploaded PDF. The result stays in this browser session."""
    os.environ.setdefault("DOCCHECK_MODEL", m.MODEL)
    from doccheck import llm
    from doccheck.explain import DPI, analyse

    # Uploads go to a temporary folder that is deleted afterwards, never into the project.
    with tempfile.TemporaryDirectory() as folder:
        llm.CACHE = Path(folder)
        path = Path(folder) / f"{hashlib.sha256(data).hexdigest()[:16]}.pdf"
        path.write_bytes(data)
        try:
            image, document = analyse(path, doc_type)
        except SystemExit as stopped:  # llm.py stops the program when Gemini is unavailable
            raise RuntimeError(str(stopped).strip()) from None
        return sharpen(path, document, DPI)


def upload():
    st.title("Your Document", anchor=False)
    text("Upload a one-page PDF, compare every field with the page, change what is wrong and export the "
         "result.")
    st.warning("The page is sent to Google Gemini. Use made-up or public documents only, never real "
               "personal, medical or financial records.", icon=":material/warning:")
    doc_types = sorted(path.stem for path in Path("schemas").glob("*.yaml"))
    left, right = st.columns([35, 65], gap="medium")
    doc_type = left.selectbox("Document type", doc_types, format_func=lambda name: nice(name).replace(
        "Prior auth", "Prior authorization letter"))
    file = right.file_uploader("PDF (only the first page is read)", type="pdf")
    if not file:
        st.download_button("Download a sample invoice", SAMPLE.read_bytes(), "sample_invoice.pdf",
                           "application/pdf", type="tertiary", icon=":material/download:")
        footer()
        return
    key = f"{hashlib.sha256(file.getvalue()).hexdigest()[:12]}-{doc_type}"
    if st.session_state.get("upload", {}).get("key") != key:
        try:
            with st.spinner("Reading the document. This can take a minute."):
                image, document = read_upload(file.getvalue(), doc_type)
        except Exception as error:
            st.error(f"This document could not be read. {error}")
            footer()
            return
        st.session_state["upload"] = {"key": key, "image": image, "document": document}
    workspace(key, st.session_state["upload"]["image"], st.session_state["upload"]["document"])
    footer()


def local():
    st.title("Run Locally", anchor=False)
    text("Run DocCheck on your own computer to review your own PDFs. The public website only shows saved "
         "examples, so that nobody uploads private documents to a shared server and no visitor uses up "
         "the project's API quota.")
    st.header("Setup", anchor=False)
    st.markdown("**1. Get the code and install it.** Tested with Python 3.12.")
    st.code(f"git clone {GITHUB}.git\ncd doccheck\npip install -r requirements.txt", language="bash")
    st.markdown("**2. Install Tesseract**, the OCR program that cross-checks spelling.")
    st.code("brew install tesseract            # macOS\nsudo apt install tesseract-ocr    # Ubuntu",
            language="bash")
    st.markdown("**3. Add your Gemini API key.** Create a free key in "
                "[Google AI Studio](https://aistudio.google.com) and save it in a file named `.env` in the "
                "project folder. Git ignores this file. Never share the key or commit it.")
    st.code("GEMINI_API_KEY=your-key", language="bash")
    st.markdown("**4. Start the app.** The menu now has a page called Your Document.")
    st.code("streamlit run app.py", language="bash")
    st.header("Where your document goes", anchor=False)
    text("The app runs on your computer, but the page image is sent to Google Gemini to be read. On the "
         "free tier, Google may use it to improve its products. DocCheck itself does not keep the file: it "
         "is deleted after reading. Do not use real medical or financial records.")
    with st.container(horizontal=True, gap="small"):
        st.link_button("Open the README on GitHub", f"{GITHUB}#readme", type="primary",
                       icon=":material/open_in_new:")
        go("Back to the live demo", "demo", "local-demo")
    footer()
