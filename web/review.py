"""The review workspace: source document on the left, extracted fields on the right.

Decisions are kept in st.session_state["reviews"][document][field] as {"status", "value"}.
The extracted values are never changed, so every decision can be traced and undone.
"""
import csv
import io
from html import escape

import streamlit as st

from web.images import mark
from web.theme import ACCENT, AMBER, GREEN, badge, metrics, text

PERSON = ("confirmed", "corrected", "missing")


# ---------- State and export, without any drawing ----------

def decisions(doc_id):
    return st.session_state.setdefault("reviews", {}).setdefault(doc_id, {})


def current(field, made):
    """Return (value, status) of a field after any decision by a person."""
    if field["name"] in made:
        return made[field["name"]]["value"], made[field["name"]]["status"]
    return field.get("value") or "", "needs review" if field["review"] else "accepted"


def decide(field, typed):
    """What a typed value means: nothing left, the same value, or a correction."""
    typed = typed.strip()
    if not typed:
        return {"status": "missing", "value": ""}
    same = typed == (field.get("value") or "")
    return {"status": "confirmed" if same else "corrected", "value": typed}


def to_csv(fields, made):
    """One row per value, with its status and what the tool said before the review."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["field", "value", "status", "extracted_value", "warning"])
    for field in fields:
        value, status = current(field, made)
        warning = " ".join(field["reasons"])
        if field["type"] != "list":
            writer.writerow([field["name"], value, status, field["value"] or "", warning])
            continue
        for number, row in enumerate(field["rows"], 1):
            for column, cell in row.items():
                writer.writerow([f"{field['name']} {number} {column}", cell, status, cell, warning])
    return output.getvalue()


# ---------- Button callbacks ----------

def save_typed(doc_id, field, key):
    decisions(doc_id)[field["name"]] = decide(field, st.session_state[key])


def set_status(doc_id, name, status, value):
    decisions(doc_id)[name] = {"status": status, "value": value}


def undo(doc_id, name):
    decisions(doc_id).pop(name, None)


def reset(doc_id):
    decisions(doc_id).clear()


def select(doc_id, name):
    st.session_state["focus"] = (doc_id, name)


# ---------- Drawing ----------

def nice(name):
    return name.replace("_", " ").capitalize().replace(" id", " ID").replace("Auth ", "Authorization ")


def source_button(doc_id, field, key, label="Show source"):
    if field.get("boxes"):
        st.button(label, key=f"{key}-source", type="tertiary", icon=":material/search:",
                  on_click=select, args=(doc_id, field["name"]))


def numbers(fields, made):
    """The number of every field that has a place on the page, as a small tag in its status color."""
    placed = sorted((field for field in fields if field.get("boxes")),
                    key=lambda field: (field["boxes"][0][1] // 20, field["boxes"][0][0]))  # reading order
    return {field["name"]: (n, f'<span class="dc-tag" style="background:{shade(current(field, made)[1])}">{n}</span>')
            for n, field in enumerate(placed, 1)}


def shade(status):
    return ACCENT if status in PERSON else AMBER if status == "needs review" else GREEN


def heading(field, status, wrong, number=""):
    badges = badge(status) + (" " + badge("incorrect") if field["name"] in wrong else "")
    st.html(f'<div class="dc-row"><span class="dc-name">{number}{escape(nice(field["name"]))}</span>'
            f"<span>{badges}</span></div>")


def typed_value(doc_id, field, key, value):
    st.text_input(nice(field["name"]), value=value, key=f"{key}-value", label_visibility="collapsed",
                  placeholder="Not found in the document")


def open_card(doc_id, field, key, wrong, number):
    """A flagged field that still needs a decision."""
    heading(field, "needs review", wrong, number)
    typed_value(doc_id, field, key, field["value"] or "")
    for reason in field["reasons"]:
        text(reason, "dc-warning")
    if field["quote"]:
        text(f"Printed as: {field['quote']}", "dc-small")
    with st.container(horizontal=True, gap="small", vertical_alignment="center"):
        if field["value"]:
            st.button("Confirm value", key=f"{key}-confirm", on_click=save_typed,
                      args=(doc_id, field, f"{key}-value"), help="Edit the value first to correct it.")
        else:
            st.button("Save value", key=f"{key}-confirm", on_click=save_typed,
                      args=(doc_id, field, f"{key}-value"), help="Type the value if you can see it.")
        st.button("Mark as missing", key=f"{key}-missing", on_click=set_status,
                  args=(doc_id, field["name"], "missing", ""),
                  help="Leave the field empty because the document does not contain it.")
        source_button(doc_id, field, key)


def done_card(doc_id, field, key, value, status, wrong, number):
    """A field that a person has decided. The original value and warning stay visible."""
    heading(field, status, wrong, number)
    text(value or "Empty", "dc-value")
    text(f"Extracted: {field['value'] or 'nothing'}", "dc-small")
    for reason in field["reasons"]:
        text(f"Flagged because: {reason}", "dc-small")
    with st.container(horizontal=True, gap="small"):
        st.button("Undo", key=f"{key}-undo", type="tertiary", icon=":material/undo:",
                  on_click=undo, args=(doc_id, field["name"]))
        source_button(doc_id, field, key)


def accepted_row(doc_id, field, key, wrong, number):
    """A field that passed the checks. Typing another value corrects it."""
    alarm = badge("incorrect") if field["name"] in wrong else ""
    st.html(f'<div class="dc-row"><span class="dc-label">{number}{escape(nice(field["name"]))}</span>'
            f"{alarm}</div>")
    with st.container(horizontal=True, gap="small", vertical_alignment="center"):
        st.text_input(nice(field["name"]), value=field["value"] or "", key=f"{key}-value",
                      label_visibility="collapsed", placeholder="Not found in the document",
                      on_change=save_typed, args=(doc_id, field, f"{key}-value"))
        source_button(doc_id, field, key, "Source")
    if field["quote"] and field["quote"] != field["value"]:
        text(f"Printed as: {field['quote']}", "dc-small")


@st.dialog("Source document", width="large")
def enlarge(picture):
    st.image(picture, width="stretch")


def source_panel(doc_id, image, fields, made, tags):
    flagged = [field["name"] for field in fields if field["review"] and field.get("boxes")]
    focus_doc, focus = st.session_state.get("focus", (None, None))
    if focus_doc != doc_id:
        focus = flagged[0] if flagged else None
    picture = mark(image, [(field["boxes"], shade(current(field, made)[1]), field["name"] == focus,
                            tags[field["name"]][0]) for field in fields if field.get("boxes")])
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.subheader("Source document", anchor=False)
        if st.button("Enlarge", key=f"{doc_id}-enlarge", type="tertiary", icon=":material/zoom_in:"):
            enlarge(picture)
    st.image(picture, width="stretch")
    text("The numbers match the fields. Amber: needs review. Green: accepted automatically. Blue: decided by you."
         + (f" Highlighted: {nice(focus).lower()}." if focus else ""), "dc-small")


def table_line(field):
    """The table is one of the counted fields, so it is listed with the others. It is shown below them."""
    rows = len(field["rows"])
    st.html(f'<div class="dc-row"><span class="dc-label">{escape(nice(field["name"]))}</span></div>'
            f'<p class="dc-text">{rows} row{"" if rows == 1 else "s"}, shown in the table below. '
            "The whole table counts as one field.</p>")


def table_panel(doc_id, field, made):
    value, status = current(field, made)
    heading(field, status, ())
    for reason in field["reasons"]:
        text(reason, "dc-warning")
    rows = [{nice(name): cell for name, cell in row.items()} for row in field["rows"]]
    st.dataframe(rows, hide_index=True, width="stretch")
    key = f"{doc_id}-{field['name']}"
    if status == "needs review":
        st.button("Confirm table", key=f"{key}-confirm", on_click=set_status,
                  args=(doc_id, field["name"], "confirmed", ""))
    elif status in PERSON:
        st.button("Undo", key=f"{key}-undo", type="tertiary", icon=":material/undo:",
                  on_click=undo, args=(doc_id, field["name"]))


def workspace(doc_id, image, document, wrong=()):
    """Draw the whole review. wrong: accepted fields that are known to be incorrect."""
    fields, made = document["fields"], decisions(doc_id)
    status = {field["name"]: current(field, made)[1] for field in fields}
    tags = numbers(fields, made)
    tag = {name: html for name, (_, html) in tags.items()}
    listed = sorted(fields, key=lambda field: (field["type"] == "list",
                                               tags.get(field["name"], (len(fields),))[0]))
    waiting = [field for field in listed if status[field["name"]] == "needs review"]
    done = [field for field in listed if status[field["name"]] in PERSON]
    accepted = [field for field in listed if status[field["name"]] == "accepted"]
    counts = list(status.values())
    open_count = counts.count("needs review")

    totals, actions = st.columns([7, 3], vertical_alignment="center", gap="medium")
    totals.html(metrics([
        (len(fields), "fields checked"),
        (counts.count("accepted"), "accepted automatically"),
        (open_count, "needs review" if open_count == 1 else "need review"),
        (sum(value in PERSON for value in counts), "decided by you")], compact=True))
    with actions:
        st.download_button("Export CSV", to_csv(fields, made), f"{doc_id}.csv", "text/csv",
                           type="primary", icon=":material/download:", width="stretch")
        if made:
            st.button("Reset review", key=f"{doc_id}-reset", type="tertiary", width="stretch",
                      on_click=reset, args=(doc_id,))
        elif open_count:
            text("Open fields are exported as needs review.", "dc-small")
    if any(field["review"] for field in fields) and not open_count:
        st.success("Review complete. Ready to export.", icon=":material/check:")

    left, right = st.columns([56, 44], gap="medium")
    with left, st.container(key="source"):
        source_panel(doc_id, image, fields, made, tags)
    with right:
        if waiting:
            st.subheader(f"Needs review ({len(waiting)})", anchor=False)
            for field in waiting:
                key = f"{doc_id}-{field['name']}"
                with st.container(key=f"card-{key}"):
                    if field["type"] == "list":
                        table_line(field)
                    else:
                        open_card(doc_id, field, key, wrong, tag.get(field["name"], ""))
        if done:
            st.subheader(f"Decided by you ({len(done)})", anchor=False)
            for field in done:
                key = f"{doc_id}-{field['name']}"
                with st.container(key=f"card-{key}"):
                    if field["type"] == "list":
                        table_line(field)
                    else:
                        done_card(doc_id, field, key, *current(field, made), wrong,
                                  tag.get(field["name"], ""))
        if accepted:
            with st.expander(f"Accepted automatically ({len(accepted)})", expanded=True,
                             key=f"{doc_id}-accepted"):
                text("These passed the checks. That does not prove they are correct. Type to change a value.",
                     "dc-small")
                for field in accepted:
                    key = f"{doc_id}-{field['name']}"
                    with st.container(key=f"line-{key}", gap="xsmall"):
                        if field["type"] == "list":
                            table_line(field)
                        else:
                            accepted_row(doc_id, field, key, wrong, tag.get(field["name"], ""))

    tables = [field for field in fields if field["type"] == "list"]
    if tables:
        with st.container(key="items"):
            for field in tables:
                table_panel(doc_id, field, made)
