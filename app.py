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
    evaluation=st.Page(pages.evaluation, title="Evaluation", url_path="evaluation"),
    local=st.Page(pages.local, title="Run Locally", url_path="run-locally"),
)
github = st.Page(GITHUB, title="GitHub", icon=":material/open_in_new:")
st.navigation([*pages.PAGES.values(), github], position="top").run()
