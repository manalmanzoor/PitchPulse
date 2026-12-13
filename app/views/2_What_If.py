# Type or enter any chase situation and see who is ahead.
import streamlit as st

from app.ui.charts import HELPS, HURTS, bar_chart, percent, show, win_bar
from app.ui.components import footer, page_header
from app.ui.teams import GREY
from src.last_over import LAST_OVER
from src.what_if import explain_in_groups, next_events, parse_situation

page_header("What-If")
st.write("Describe a chase in your own words, or set the numbers yourself.")

LIMITS = {"runs_needed": (1, 400), "balls_left": (1, 120), "wickets_left": (1, 10), "target": (1, 400)}
# "What if from here?" on the Match Replay page leaves its situation here.
if "what_if_from" in st.session_state:
    st.session_state.update(st.session_state.pop("what_if_from"))
for name, value in {"runs_needed": 35, "balls_left": 18, "wickets_left": 4, "target": 170}.items():
    st.session_state.setdefault(name, value)


def read_text():
    """Copy what was typed into the number boxes. Runs before the page is redrawn."""
    found = parse_situation(st.session_state["situation"])
    out_of_range = [k for k, v in found.items() if not LIMITS[k][0] <= v <= LIMITS[k][1]]
    st.session_state["text_problem"] = None
    if out_of_range:
        limits = ", ".join(f"{k.replace('_', ' ')} {LIMITS[k][0]}–{LIMITS[k][1]}" for k in out_of_range)
        st.session_state["text_problem"] = f"Those numbers aren't possible in a T20 chase. Allowed: {limits}."
    elif found:
        st.session_state.update(found)
        if "target" not in found:   # keep the target possible if a big chase was typed
            st.session_state["target"] = max(st.session_state["target"], st.session_state["runs_needed"])
    elif st.session_state["situation"].strip():
        st.session_state["text_problem"] = "I couldn't read that. Try: need 35 off 18, 4 wickets left"


st.text_input("Situation", key="situation", on_change=read_text,
              placeholder="need 35 off 18, 4 wickets left")
if st.session_state.get("text_problem"):
    st.warning(st.session_state["text_problem"])

a, b, c, d = st.columns(4)
a.number_input("Runs needed", *LIMITS["runs_needed"], key="runs_needed")
b.number_input("Balls left", *LIMITS["balls_left"], key="balls_left")
c.number_input("Wickets left", *LIMITS["wickets_left"], key="wickets_left")
d.number_input("Target", *LIMITS["target"], key="target",
               help="The full score to reach. It matters less than the other three numbers.")
state = tuple(int(st.session_state[k]) for k in ("runs_needed", "balls_left", "wickets_left", "target"))

try:
    events = next_events(*state)
except ValueError as problem:     # predict.py explains what is wrong in plain words
    st.error(str(problem))
    footer()
    st.stop()

st.metric("Chasing team's win chance", percent(events["Right now"]))
win_bar("Chasing team", "Defending team", events["Right now"], colours=(HELPS, GREY))

left, right = st.columns(2, gap="large")
with left:
    st.subheader("What happens next?")
    show(bar_chart(events, [p * 100 for p in events.values()], [percent(p) for p in events.values()],
                   [HELPS, GREY, GREY], "Win chance (%)", height=240, x_range=[0, 112]))
    st.caption("The middle bar uses up one ball and one wicket. The bottom bar uses up six balls and 12 runs.")
with right:
    st.subheader("Why?")
    pushes = explain_in_groups(*state)
    widest = max(abs(v) for v in pushes.values()) * 1.35
    show(bar_chart(pushes, pushes.values(), [f"{v:+.1f}" for v in pushes.values()],
                   [HELPS if v > 0 else HURTS for v in pushes.values()],
                   "← hurts the chase | helps the chase →", height=300, x_range=[-widest, widest]))
    note = "Each bar compares this situation with an average moment in a PSL chase (SHAP values)."
    if state[1] <= LAST_OVER:
        note += (" In the last over the win chance also uses a ball-by-ball calculation that these bars "
                 "don't include, so the two may not match exactly.")
    st.caption(note)

footer()
