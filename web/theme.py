"""Colors, shared CSS and small HTML helpers. No page logic lives here."""
from html import escape
from urllib.parse import quote

import streamlit as st

GITHUB = "https://github.com/Victor6260/doccheck"

INK, SECONDARY, MUTED = "#0F172A", "#475569", "#64748B"
ACCENT, ACCENT_SOFT, BORDER = "#2563EB", "#EFF6FF", "#E2E8F0"
GREEN, GREEN_SOFT = "#047857", "#ECFDF5"
AMBER, AMBER_SOFT = "#B45309", "#FFFBEB"
RED, RED_SOFT = "#B91C1C", "#FEF2F2"

# status -> (label, text color, background). Blue means a person decided.
STATUSES = {
    "accepted": ("Accepted automatically", GREEN, GREEN_SOFT),
    "needs review": ("Needs review", AMBER, AMBER_SOFT),
    "confirmed": ("Confirmed by you", ACCENT, ACCENT_SOFT),
    "corrected": ("Corrected by you", ACCENT, ACCENT_SOFT),
    "missing": ("Marked as missing", ACCENT, ACCENT_SOFT),
    "incorrect": ("Known to be wrong", RED, RED_SOFT),
}

# Selectors use st.container keys (st-key-...) and Streamlit's data-testid names only.
STYLE = f"""<style>
[data-testid="stHeader"] {{background: #FFFFFF; border-bottom: 1px solid {BORDER};}}
[data-testid="stMainBlockContainer"] {{max-width: 1168px; padding: 5.5rem 1.5rem 2rem;}}
[data-testid="stBaseButton-primary"]:hover {{background: #1D4ED8; border-color: #1D4ED8;}}

.dc-eyebrow {{color: {ACCENT}; font-size: 13px; font-weight: 600; letter-spacing: .06em; margin: 0 0 12px;}}
.dc-hero {{font-size: 44px; line-height: 1.12; font-weight: 650; letter-spacing: -.025em;
  color: {INK}; margin: 0 0 20px; padding: 0; text-wrap: balance;}}
.dc-lead {{font-size: 18px; line-height: 1.6; color: {SECONDARY}; margin: 0 0 4px; max-width: 34em;}}
.dc-text {{font-size: 16px; line-height: 1.6; color: {SECONDARY}; margin: 0; max-width: 46em;}}
.dc-small {{font-size: 14px; line-height: 1.5; color: {MUTED}; margin: 0;}}
.dc-label {{font-size: 13px; font-weight: 600; color: {MUTED}; margin: 0 0 4px;}}
.dc-tag {{display: inline-block; min-width: 20px; margin-right: 8px; border-radius: 4px; color: #FFFFFF;
  font-size: 12px; font-weight: 600; line-height: 20px; text-align: center;}}
.dc-badge {{display: inline-block; font-size: 12.5px; font-weight: 600; line-height: 1;
  padding: 5px 8px; border-radius: 6px; white-space: nowrap;}}
.dc-row {{display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;}}
.dc-name {{font-weight: 600; color: {INK};}}
.dc-value {{font-size: 16px; font-weight: 500; color: {INK}; overflow-wrap: anywhere; margin: 0;}}
.dc-warning {{font-size: 14px; line-height: 1.5; color: {AMBER}; margin: 0;}}

.dc-metrics {{display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); background: #FFFFFF;
  border: 1px solid {BORDER}; border-radius: 12px;}}
.dc-metrics > div {{padding: 20px 24px; border-left: 1px solid {BORDER};}}
.dc-metrics > div:first-child {{border-left: 0;}}
.dc-number {{font-size: 30px; line-height: 1.15; font-weight: 650; letter-spacing: -.02em; color: {INK};
  font-variant-numeric: tabular-nums;}}
.dc-compact > div {{padding: 12px 20px;}}
.dc-compact .dc-number {{font-size: 22px;}}

.dc-cards {{display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px;}}
.dc-card {{background: #FFFFFF; border: 1px solid {BORDER}; border-radius: 12px; padding: 24px;}}
.dc-card img {{display: block; margin-bottom: 16px;}}
.dc-card h3 {{font-size: 18px; font-weight: 600; color: {INK}; margin: 0 0 8px; padding: 0;}}
.dc-step {{color: {MUTED}; font-weight: 500; margin-right: 8px;}}

.dc-flow {{display: grid; grid-template-columns: repeat(6, 1fr); gap: 28px;}}
.dc-flow > div {{position: relative; background: #FFFFFF; border: 1px solid {BORDER}; border-radius: 10px;
  padding: 14px 12px; font-size: 14px; line-height: 1.4; color: {SECONDARY};}}
.dc-flow b {{display: block; color: {INK}; font-weight: 600; margin-bottom: 4px;}}
.dc-flow > div:not(:last-child)::after {{content: "\\2192"; position: absolute; right: -21px; top: 50%;
  transform: translateY(-50%); color: {MUTED};}}
.dc-tools {{font-size: 14px; color: {MUTED}; margin: 0;}}

.dc-scroll {{overflow-x: auto; background: #FFFFFF; border: 1px solid {BORDER}; border-radius: 12px;}}
.dc-table {{width: 100%; border-collapse: collapse; font-size: 15px; color: {INK};}}
.dc-table th {{text-align: left; font-size: 13px; font-weight: 600; color: {MUTED}; vertical-align: bottom;}}
.dc-table th, .dc-table td {{padding: 12px 16px; border: 0; border-bottom: 1px solid {BORDER}; min-width: 110px;}}
.dc-table tr:last-child td {{border-bottom: 0;}}
.dc-table td {{vertical-align: top; font-variant-numeric: tabular-nums;}}
.dc-table small {{display: block; font-size: 13px; color: {MUTED};}}

.dc-bar {{display: grid; grid-template-columns: 150px 1fr; gap: 12px; align-items: center; margin: 10px 0;
  font-size: 14px; color: {SECONDARY};}}
.dc-track {{display: flex; align-items: center; gap: 8px;}}
.dc-fill {{height: 22px; border-radius: 3px; min-width: 2px; flex: none;}}
.dc-track b {{color: {INK}; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums;}}

.st-key-preview, .st-key-source, .st-key-items, [class*="st-key-card-"], .st-key-chart1, .st-key-chart2 {{
  background: #FFFFFF; border: 1px solid {BORDER}; border-radius: 12px; padding: 20px;}}
.st-key-preview {{box-shadow: 0 1px 2px rgba(15, 23, 42, .04), 0 8px 24px rgba(15, 23, 42, .05);}}
[class*="st-key-card-"] {{padding: 16px;}}
[class*="st-key-line-"] {{border-top: 1px solid {BORDER}; padding-top: 12px;}}
.st-key-footer {{border-top: 1px solid {BORDER}; padding-top: 16px; margin-top: 40px;}}

/* On a wide screen the document stays in view while the fields scroll. */
@media (min-width: 641px) {{
  [data-testid="stColumn"]:has(> div .st-key-source) {{position: sticky; top: 4.5rem; align-self: flex-start;}}
  .st-key-source img {{max-height: 66vh; object-fit: contain; object-position: top left;}}
}}
@media (max-width: 900px) {{.dc-flow {{grid-template-columns: repeat(3, 1fr);}}
  .dc-flow > div:nth-child(3)::after {{content: "" !important;}}}}
@media (max-width: 640px) {{
  [data-testid="stMainBlockContainer"] {{padding: 5rem 1rem 1.5rem;}}
  .dc-hero {{font-size: 32px;}}
  .dc-cards, .dc-flow {{grid-template-columns: 1fr;}}
  .dc-flow > div:not(:last-child)::after {{content: "\\2193" !important; right: auto; left: 50%; top: auto;
    bottom: -25px; transform: none;}}
  .dc-table {{min-width: 620px;}}
  .dc-metrics {{grid-template-columns: 1fr 1fr;}}
  .dc-metrics > div {{padding: 14px 16px; border-left: 0;}}
  .dc-bar {{grid-template-columns: 1fr; gap: 4px;}}
}}
</style>"""

ICONS = {
    "extract": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    "validate": '<path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
    "review": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>',
}


def icon(name):
    """st.html removes inline SVG, so the icon is an image with the drawing inside its address."""
    drawing = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{ACCENT}" '
               f'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')
    return f'<img src="data:image/svg+xml,{quote(drawing)}" width="24" height="24" alt="">'


def text(content, style="dc-text"):
    st.html(f'<p class="{style}">{escape(content)}</p>')


def badge(status):
    label, color, background = STATUSES[status]
    return f'<span class="dc-badge" style="color:{color};background:{background}">{label}</span>'


def metrics(items, compact=False):
    """A row of numbers. items is a list of (number, label)."""
    cells = "".join(f'<div><div class="dc-number">{escape(str(number))}</div>'
                    f'<p class="dc-small">{escape(label)}</p></div>' for number, label in items)
    return f'<div class="dc-metrics{" dc-compact" if compact else ""}">{cells}</div>'


def table(columns, rows):
    """Every cell is text, or (text, small note)."""
    def cell(value):
        if isinstance(value, tuple):
            return f"{escape(str(value[0]))}<small>{escape(str(value[1]))}</small>"
        return escape(str(value))

    head = "".join(f"<th>{escape(column)}</th>" for column in columns)
    body = "".join("<tr>" + "".join(f"<td>{cell(value)}</td>" for value in row) + "</tr>" for row in rows)
    return f'<div class="dc-scroll"><table class="dc-table"><tr>{head}</tr>{body}</table></div>'


def bars(rows):
    """Horizontal bars on one shared 0-based scale. rows: (name, share, label, color)."""
    longest = max(share for _, share, _, _ in rows) or 1
    return "".join(
        f'<div class="dc-bar"><span>{escape(name)}</span><span class="dc-track">'
        f'<span class="dc-fill" style="width:{share / longest * 62:.2f}%;background:{color}"></span>'
        f"<b>{escape(label)}</b></span></div>" for name, share, label, color in rows)
