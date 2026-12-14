# app/Home.py
# The front door of the app:  streamlit run app/Home.py
# It runs on every click, sets up the look and the menu, then hands over to one page.
# (The pages are in app/views/. A folder called "pages" would switch on Streamlit's own menu.)
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import streamlit as st

from app.ui import splash, tour
from app.ui.components import PAGES, friendly_errors, load_styles, sidebar

st.set_page_config(page_title="PitchPulse", page_icon="🏏", layout="wide", initial_sidebar_state=248)
load_styles()

# position="hidden": Streamlit handles the page addresses, we draw the menu ourselves.
page = st.navigation(
    [st.Page(file, title=title, icon=icon, default=(title == "Home")) for file, title, icon in PAGES],
    position="hidden",
)

if splash.should_show():
    splash.show()
else:
    sidebar(page.title)
    with st.spinner("Getting the scorebook ready…"):
        splash.warm_up()      # instant after the first visit
    tour.show_if_open()
    with friendly_errors():
        page.run()
