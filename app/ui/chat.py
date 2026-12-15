# app/ui/chat.py
# The pieces of the Ask PitchPulse page: drawing a tool's chart, the "How I got this" box,
# saving 👍 / 👎, and opening the chat from other pages with a question ready.
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.ui.charts import DANGER, LIME, PRIMARY, bar_chart, show, style
from src.paths import ROOT

FEEDBACK_FILE = ROOT / "data" / "feedback" / "feedback.jsonl"
CHAT_PAGE = "views/5_Ask_PitchPulse.py"

# What the visitor sees while a tool runs.
STEP_LABELS = {
    "data_coverage": "Checking what the data covers…", "chase_stats": "Checking chase records…",
    "team_record": "Looking up the team's record…", "head_to_head": "Comparing the two teams…",
    "phase_stats": "Checking scoring by phase…", "batter_stats": "Reading the batter's numbers…",
    "bowler_stats": "Reading the bowler's numbers…", "top_players": "Ranking players…",
    "find_matches": "Searching matches…", "match_summary": "Reading the match…",
    "win_probability": "Asking the model…", "explain_situation": "Asking the model why…",
    "next_ball_outcomes": "Trying every next ball…", "plan_chase": "Simulating the next overs…",
    "project_info": "Reading about the project…",
}


def situation_question(runs_needed, balls_left, wickets_left, target) -> str:
    return (f"Explain this situation: need {runs_needed} off {balls_left} "
            f"with {wickets_left} wickets left (target {target}).")


def open_chat_with(question):
    """Go to the chat page with a question ready to send."""
    st.session_state["chat_prefill"] = question
    st.switch_page(CHAT_PAGE)


def safe_markdown(text) -> str:
    """LLM text as Markdown, but a "$" stays a dollar sign instead of starting a formula."""
    return text.replace("$", r"\$")


def draw_chart(chart, key):
    """Turn a tool's chart description into a Plotly chart in the app's style."""
    data = pd.DataFrame(chart["data"])
    if data.empty:
        return
    x, y = chart["x"], chart["y"]
    if chart["type"] == "bar":
        values = data[x].astype(float)
        if (values < 0).any():                       # helps or hurts: colour by direction
            colours = [PRIMARY if v > 0 else DANGER for v in values]
            labels = [f"{v:+.2f}" for v in values]
        else:                                        # a ranking: the leader stands out
            colours = [LIME] + [PRIMARY] * (len(values) - 1)
            labels = [f"{v:g}" for v in values.round(2)]
        fig = bar_chart(data[y].astype(str), values, labels, colours, chart["title"])
        widest = values.abs().max() * 1.3 or 1
        fig.update_xaxes(range=[-widest if (values < 0).any() else 0, widest])
    else:
        fig = go.Figure()
        for (name, line), colour in zip(data.groupby(chart["colour"], sort=False),
                                        [LIME, PRIMARY, "#E3BC54", DANGER]):
            fig.add_scatter(x=line[x], y=line[y], mode="lines", name=name, line=dict(color=colour, width=2.5))
        fig.update_xaxes(title=x.replace("_", " ").capitalize())
        fig.update_yaxes(title="Win %", range=[0, 101])
        fig.update_layout(title=dict(text=chart["title"], font_size=14))
        style(fig, 320)
    show(fig, key=key)


def how_i_got_this(result, key):
    """Every tool the assistant used, what it sent and what came back."""
    with st.expander("How I got this", icon=":material/fact_check:"):
        st.caption(f"Answered by {result.model} ({result.provider}) · about {result.tokens_used:,} tokens")
        if not result.tool_calls:
            st.write("No tools were used for this answer, so it contains no numbers from the data.")
        for n, call in enumerate(result.tool_calls, start=1):
            st.markdown(f"**{n}. {call['name']}**")
            st.code(json.dumps(call["inputs"], ensure_ascii=False) if call["inputs"] else "(no inputs)",
                    language="json")
            output = call["output"]
            if "error" in output:
                st.error(output["error"])
                continue
            st.json(output.get("summary", {}), expanded=False)
            if output.get("table"):
                st.dataframe(pd.DataFrame(output["table"]), hide_index=True, key=f"{key}_table_{n}")


def save_feedback(question, answer, rating):
    """One line per rating. On Streamlit Cloud the file may not last, which is fine for a demo."""
    FEEDBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with FEEDBACK_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "question": question, "answer": answer, "rating": rating},
                              ensure_ascii=False) + "\n")
