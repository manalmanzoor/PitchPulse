# app/ui/splash.py
# The welcome screen, shown once per visit before the app itself.
import threading

import streamlit as st

from app.ui import art


def should_show() -> bool:
    seen = st.session_state.get("intro_seen")
    if seen is None:
        # First visit. A shared link (?match=...) should open the shared moment straight away.
        seen = st.session_state["intro_seen"] = "match" in st.query_params
    return not seen


def warm_up():
    """Load the slow libraries and the model. Takes several seconds, but only the first time."""
    from app.ui import charts, data   # noqa: F401
    data.predict.load_bundle()


def show():
    st.html(f"""<div class="pp-splash">
        <img src="{art.as_url(art.logo(animated=True))}" alt="PitchPulse logo">
        <h1>Pitch<span>Pulse</span></h1>
        <h2>Who's winning the chase — ball by ball</h2>
        <p>PitchPulse has studied past Pakistan Super League chases. Give it any moment of a chase and
           it estimates how likely the batting side is to win from there.</p>
        <div class="pp-points">
          <div><b>Replay a match</b>Watch the chances move with every ball</div>
          <div><b>Try a What-If</b>Make up a situation and see who's ahead</div>
          <div><b>See the turning points</b>Find the balls that changed matches</div>
        </div></div>""")

    with st.container(key="splash_buttons", horizontal=True, horizontal_alignment="center"):
        start = st.button("Get started", type="primary", icon=":material/sports_cricket:")
        tour = st.button("Take the 30-second tour", icon=":material/help:")
    with st.container(key="splash_skip", horizontal=True, horizontal_alignment="center"):
        skip = st.button("Skip intro", type="tertiary")

    if start or tour or skip:
        st.session_state["intro_seen"] = True
        if tour:
            st.session_state["tour_step"] = 0
        st.rerun()

    # The screen is visible now. While the visitor reads it, load what the next page needs.
    threading.Thread(target=warm_up, daemon=True).start()
