# Ask PitchPulse: a chat assistant that answers from our data and our model only.
# The thinking is in src/chat/; this page shows the conversation.
import streamlit as st

from app.ui.chat import STEP_LABELS, draw_chart, how_i_got_this, safe_markdown, save_feedback
from app.ui.components import footer, page_header, section_title
from src.chat import agent, llm
from src.chat.tools import data_coverage
from src.predict import win_prob_state

seasons = data_coverage()["summary"]["seasons"]
page_header("Ask PitchPulse",
            "Ask about PSL chases, what the model thinks of a situation, or how this project works.")
st.caption(f"Answers come from Cricsheet PSL data (seasons {seasons[0]} to {seasons[-1]}) and the PitchPulse "
           "model. Questions are sent to the AI provider set in the app's settings.")

if not llm.is_ready():
    with st.container(key="panel_setup"):
        st.markdown("**The assistant needs a free Groq API key.** See README → *Chat Assistant setup*. "
                    "The rest of the app works without it.")
    footer()
    st.stop()

state = st.session_state
state.setdefault("chat_log", [])          # [{"question", "result", "rating"}]

# --- Questions to start with ---
example = win_prob_state(35, 18, 4, 170)
STARTERS = {
    "Ask the data": ["Which ground is best for chasing?", "How often do teams win chasing 180+?",
                     "Best death-over batters in chases?"],
    "Explain the model": [f"Why is 35 off 18 with 4 wickets (target 170) only around {example:.0%}?",
                          "What matters most to the model?"],
    "Plan a chase": ["Need 62 off 36 with 6 wickets (target 180) — what per over keeps it above 50%?"],
    "About this project": ["How accurate is the model?", "What are its limitations?"],
}


def send(question):
    state["chat_pending"] = question


if not state["chat_log"]:
    section_title("Try one of these")
    for column, (group, questions) in zip(st.columns(4), STARTERS.items()):
        with column, st.container(key=f"panel_starter_{group.split()[-1].lower()}"):
            st.markdown(f"**{group}**")
            for n, question in enumerate(questions):
                st.button(question, key=f"starter_{group}_{n}", on_click=send, args=(question,), width="stretch")


# --- The conversation so far ---
def rate(n):
    entry = state["chat_log"][n]
    value = state.get(f"rating_{n}")
    if value is not None:
        entry["rating"] = "up" if value == 1 else "down"
        save_feedback(entry["question"], entry["result"].text, entry["rating"])


for n, entry in enumerate(state["chat_log"]):
    with st.chat_message("user"):
        st.write(entry["question"])
    with st.chat_message("assistant", avatar=":material/sports_cricket:"):
        result = entry["result"]
        if result.ok:
            st.markdown(safe_markdown(result.text))
        else:
            st.warning(result.text)
        for k, chart in enumerate(result.charts[:2]):
            draw_chart(chart, key=f"chart_{n}_{k}")
        if result.tool_calls:
            how_i_got_this(result, key=f"how_{n}")
        if result.ok:
            st.feedback("thumbs", key=f"rating_{n}", on_change=rate, args=(n,))

# --- A question sent from another page (What-If or Match Replay), shown next to the input box ---
if prefill := state.pop("chat_prefill", None):
    state["chat_ready"] = prefill
if ready := state.get("chat_ready"):
    with st.container(key="panel_prefill", horizontal=True, vertical_alignment="center"):
        st.markdown(f"**Ready to ask:** {ready}")
        if st.button("Ask this", type="primary", icon=":material/send:"):
            state.pop("chat_ready")
            send(ready)
            st.rerun()
        if st.button("Dismiss", type="tertiary"):
            state.pop("chat_ready")
            st.rerun()

# --- Counter and clear button ---
with st.container(horizontal=True, vertical_alignment="center"):
    st.caption(f"{agent.questions_used(state)} of {agent.MAX_QUESTIONS} questions used")
    if state["chat_log"] and st.button("Clear chat", icon=":material/delete_sweep:", type="tertiary"):
        agent.clear(state)
        state["chat_log"] = []
        st.rerun()

# --- A new question ---
question = st.chat_input("Ask about PSL chases…", max_chars=agent.MAX_LENGTH) or state.pop("chat_pending", None)
if question:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant", avatar=":material/sports_cricket:"):
        with st.status("Thinking…") as status:
            result = agent.ask(question, state, on_step=lambda name: status.update(label=STEP_LABELS.get(name, "Working…")))
            status.update(label="Done", state="complete" if result.ok else "error")
    state["chat_log"].append({"question": question, "result": result, "rating": None})
    st.rerun()

footer()
