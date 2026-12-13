# app/ui/tour.py
# A four-step guided tour in a pop-up. st.session_state["tour_step"] remembers the step;
# when it is missing, the tour is closed.
import streamlit as st

STEPS = [
    ("What the win % means",
     "**70%** means: in past PSL chases that looked like this one, the chasing team won about 7 times out "
     "of 10. It's a chance, not a promise, so 30% teams do win sometimes.",
     "views/0_Home.py", "See the basics"),
    ("Replay a match",
     "Pick a match and press **Play**. The line climbs when the chasing team is doing well and falls when "
     "wickets go down.",
     "views/1_Match_Replay.py", "Try a replay"),
    ("Ask \"what if?\"",
     "Type something like *need 35 off 18, 4 wickets left*. You'll see who is ahead and what is helping or "
     "hurting the chase.",
     "views/2_What_If.py", "Try a What-If"),
    ("Read the turning points",
     "Some balls change everything. Turning points are ranked by how far a single ball moved the win "
     "chance, for example from 24% to 100%.",
     "views/3_Turning_Points.py", "See the turning points"),
]


def close():
    st.session_state.pop("tour_step", None)


@st.dialog("Quick tour", on_dismiss=close)
def _dialog():
    step = st.session_state.get("tour_step", 0)
    title, text, page, try_label = STEPS[step]
    st.caption(f"Step {step + 1} of {len(STEPS)}")
    st.subheader(title)
    st.write(text)

    back, try_it, forward = st.columns([1, 2, 1])
    if step > 0 and back.button("Back", width="stretch"):
        st.session_state["tour_step"] = step - 1
        st.rerun(scope="fragment")       # redraw only the pop-up
    if try_it.button(try_label, type="primary", width="stretch"):
        close()
        st.switch_page(page)
    if step < len(STEPS) - 1:
        if forward.button("Next", width="stretch"):
            st.session_state["tour_step"] = step + 1
            st.rerun(scope="fragment")
    elif forward.button("Done", width="stretch"):
        close()
        st.rerun()


def show_if_open():
    if "tour_step" in st.session_state:
        _dialog()
