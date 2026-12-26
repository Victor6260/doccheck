"""The web app.  Run it with:  streamlit run app.py"""
import streamlit as st

from web import pages
from web.theme import GITHUB, STYLE

st.set_page_config("DocCheck", page_icon="assets/home/icon.png", layout="wide")
st.html(STYLE)
st.logo("assets/home/logo.svg", size="medium")
pages.PAGES.update(
    overview=st.Page(pages.overview, title="Overview", default=True),
    demo=st.Page(pages.demo, title="Live Demo", url_path="demo"),
    upload=st.Page(pages.upload, title="Your Document", url_path="your-document"),
    evaluation=st.Page(pages.evaluation, title="Evaluation", url_path="evaluation"),
    local=st.Page(pages.local, title="Run Locally", url_path="run-locally"),
)
github = st.Page(GITHUB, title="GitHub", icon=":material/open_in_new:")
# Uploading needs an API key, so the page is in the menu only when there is one.
shown = [page for name, page in pages.PAGES.items() if name != "upload" or pages.can_upload()]
st.navigation([*shown, github], position="top").run()
