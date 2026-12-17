# What-If: make up any chase situation and see who is ahead.
from html import escape

import streamlit as st

from app.ui.charts import GRID, HELPS, HURTS, TEXT, bar_chart, gauge, percent, show
from app.ui.chat import open_chat_with, situation_question
from app.ui.components import footer, friendly_errors, info_tip, page_header, panel, section_title
from src.last_over import LAST_OVER
from src.predict import win_prob_state
from src.validation import MAX_BALLS, MAX_TARGET, MAX_WICKETS, validate_state
from src.what_if import EXAMPLE, explain_in_groups, next_ball, read_situation, reasons_in_words

FIELDS = ("runs_needed", "balls_left", "wickets_left", "target")
START = dict(zip(FIELDS, (35, 18, 4, 170)))
# name -> (icon, (runs needed, balls left, wickets left, target)). Made-up situations, not real matches.
PRESETS = {
    "Close finish · 12 runs, 6 balls": ("🔥", (12, 6, 3, 170)),
    "Easy chase · 40 runs, 48 balls": ("🚀", (40, 48, 8, 160)),
    "In trouble · 70 runs, 42 balls": ("📉", (70, 42, 3, 160)),
    "Fresh start · 180 runs, 120 balls": ("🏁", (180, 120, 10, 180)),
}


def label_for(text):
    st.html(f'<div class="pp-step">{escape(text)}</div>')


page_header("What-If", "Make up any moment of a chase and see who is more likely to win.", [
    "Press one of the ready-made situations, describe your own in words, or change the numbers.",
    "The answer updates straight away. **What happens next?** shows how much the next ball matters.",
    "**Why?** lists what helps and hurts the chasing team the most.",
])

# "What if from here?" on the Match Replay page leaves its situation here.
if "what_if_from" in st.session_state:
    st.session_state.update(st.session_state.pop("what_if_from"))


# These two run when something is pressed or typed, before the page is drawn again.
def use_preset(numbers):
    st.session_state.update(zip(FIELDS, numbers))
    st.session_state["situation"], st.session_state["text_problem"] = "", None


def use_text():
    text = st.session_state["situation"]
    st.session_state["text_problem"] = None
    if text.strip():
        state, problem = read_situation(text, {f: st.session_state[f] for f in FIELDS})
        if problem:
            st.session_state["text_problem"] = problem
        else:
            st.session_state.update(state)


def red_text(where, message):
    where.html(f'<div class="pp-error" role="alert">⚠ {escape(message).replace("*", "")}</div>')


def verdict(p):
    if p >= 0.6:
        return "Chasing team are favourites"
    return "Too close to call" if p > 0.4 else "Bowling side on top"


# A fragment reruns on its own, so changing a number doesn't redraw the rest of the page.
@st.fragment
def what_if():
    with friendly_errors():
        for field, value in START.items():
            st.session_state.setdefault(field, value)

        section_title("Set the situation")
        current = tuple(st.session_state[f] for f in FIELDS)
        with panel("situation"):
            label_for("Try an example (made-up, not a real match)")
            cards = st.columns(len(PRESETS))
            for card, (label, (icon, numbers)) in zip(cards, PRESETS.items()):
                card.button(label, icon=icon, on_click=use_preset, args=(numbers,), width="stretch",
                            type="primary" if numbers == current else "secondary", key=f"preset_{label}")

            label_for("Or type it")
            st.text_input("Describe it in your own words", key="situation", on_change=use_text,
                          placeholder=EXAMPLE, max_chars=120, label_visibility="collapsed")
            if st.session_state.get("text_problem"):
                red_text(st, st.session_state["text_problem"])

            label_for("Or change the numbers")
            # 0 can be entered on purpose: validate_state then explains that the match is over.
            boxes = st.columns(4)
            state = {
                "runs_needed": boxes[0].number_input(
                    "Runs needed", 0, MAX_TARGET, step=1, key="runs_needed",
                    help="Runs the chasing team still has to score to win."),
                "balls_left": boxes[1].number_input(
                    "Balls left", 0, MAX_BALLS, step=1, key="balls_left", help="6 balls = 1 over. 120 = the full 20 overs."),
                "wickets_left": boxes[2].number_input(
                    "Wickets left", 0, MAX_WICKETS, step=1, key="wickets_left",
                    help="10 at the start. At 0 the team is all out."),
                "target": boxes[3].number_input(
                    "Target", 0, MAX_TARGET, step=1, key="target",
                    help="The full score to reach. It matters less than the other three numbers."),
            }
        ok, errors, warnings = validate_state(**state)
        for box, field in zip(boxes, FIELDS):
            if field in errors:
                red_text(box, errors[field])
        for warning in warnings:
            st.html(f'<div class="pp-note">{escape(warning)}</div>')
        if ok:
            result(*(state[f] for f in FIELDS))
        else:
            st.info("Fix the number marked in red to see the chance of winning.")


def result(*state):
    now = win_prob_state(*state)
    section_title("Chance of winning")
    with panel("what_if_result"):
        left, right = st.columns([1, 1.3], gap="large", vertical_alignment="center")
        with left:
            gauge(now, verdict(now))
            rate = state[0] * 6 / state[1]
            st.html(f'''<div class="pp-rate">Required run rate: <b>{rate:.1f} an over</b>
                {info_tip("Runs needed per over from here to win.")}</div>''')
            with st.container(horizontal=True, horizontal_alignment="center"):
                if st.button("Ask about this", icon=":material/forum:", key="ask_about_this"):
                    open_chat_with(situation_question(*state))
        with right:
            st.markdown("**What happens next?**")
            after = next_ball(*state)
            labels = [f"{percent(p)}  ({round((p - now) * 100):+d})" for p in after.values()]
            fig = bar_chart(after, [p * 100 for p in after.values()], [""] * len(after),
                            [HELPS if p >= now else HURTS for p in after.values()],
                            "Chance of winning after the next ball (%)", height=270, x_range=[0, 150])
            # The labels stand in their own column, so the dashed line never runs through them.
            fig.add_scatter(x=[104] * len(after), y=list(after), text=labels, mode="text",
                            textposition="middle right", hoverinfo="skip", showlegend=False)
            fig.update_traces(hovertemplate="%{y}: %{x:.0f}%<extra></extra>", selector={"type": "bar"})
            fig.add_vline(x=now * 100, line_dash="dash", line_color=TEXT, line_width=1)
            fig.update_xaxes(tickvals=[0, 25, 50, 75, 100]).update_layout(showlegend=False)
            show(fig, key="next_ball")
            st.caption("The dashed line is the chance right now. Brackets show the change in percentage points.")

    section_title("Why?")
    pushes = explain_in_groups(*state)
    left, right = panel("why").columns(2, gap="large", vertical_alignment="center")
    items = "".join(
        f'<li><i class="{"helps" if helps else "hurts"}">{"▲ Helps" if helps else "▼ Hurts"}</i>'
        f"<b>{escape(name)}</b>: {escape(fact)}</li>"
        for name, helps, fact in reasons_in_words(pushes, *state))
    left.html(f'<ul class="pp-reasons">{items}</ul>')
    note = "Compared with an average moment in a PSL chase. These are the three biggest reasons."
    if state[1] <= LAST_OVER:
        note += (" In the last over the chance also uses a ball-by-ball calculation that these "
                 "reasons don't include, so the two may not match exactly.")
    left.caption(note)
    with right:
        top = dict(list(pushes.items())[:3])
        widest = max(abs(v) for v in top.values()) * 1.35
        fig = bar_chart(top, top.values(), [f"{v:+.1f}" for v in top.values()],
                        [HELPS if v > 0 else HURTS for v in top.values()],
                        "← hurts the chase | helps the chase →", height=210, x_range=[-widest, widest])
        fig.add_vline(x=0, line_color=GRID)
        show(fig, key="why")
        st.caption("Longer bar = bigger effect (SHAP values).")


what_if()
footer()
