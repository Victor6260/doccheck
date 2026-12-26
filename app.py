"""The web app.  Run it with:  streamlit run app.py"""
import streamlit as st

from web import pages

st.set_page_config("DocCheck", layout="wide")
st.html(pages.STYLE)
st.logo("assets/home/logo.svg", size="large")
pages.PAGES.update(
    home=st.Page(pages.home, title="Home", default=True),
    examples=st.Page(pages.examples, title="Examples", url_path="examples"),
    upload=st.Page(pages.upload, title="My document", url_path="my-document"),
    results=st.Page(pages.results, title="Test results", url_path="results"),
)
st.navigation(list(pages.PAGES.values()), position="top").run()
