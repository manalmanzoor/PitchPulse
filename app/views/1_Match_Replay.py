# Match Replay: pick a match, then watch it in the player.
from html import escape

import plotly.graph_objects as go
import streamlit as st

from app.ui.charts import show, style
from app.ui.chat import open_chat_with, situation_question
from app.ui.components import footer, key_moment_cards, match_title, page_header, panel, section_title
from app.ui.data import (
    load_curve, load_matches, load_turning_points, load_worm, nothing_found, season_team_filters,
)
from app.ui.replay_player import match_payload, replay_player
from app.ui.teams import team_colour
from src import predict
from src.chat import agent, llm
from src.chat.story import write_story

# The 2025 chase between Lahore and Quetta: the favourite changed 13 times, the most in the
# two test seasons, and it was won with one ball left.
DEFAULT_MATCH = "1475271"

page_header("Match Replay", "Relive a chase and watch each team's chance of winning move with every ball.", [
    "Choose a match. Season and Team make the list shorter.",
    "Press **Play**, or drag the slider to any ball. The bright line is the chasing team's chance of winning.",
    "Turn on **Make your call** to test yourself against the model, or pause and press **What if from here?**",
])

def match_story(match_id):
    """A button that writes a short report of this match, and a card to read it in.
    Each story is written once per visit. Closing the card keeps it, so showing it again costs nothing."""
    stories = st.session_state.setdefault("stories", {})
    shown = st.session_state.setdefault("stories_open", set())
    if match_id not in shown:
        label = "Show match story" if match_id in stories else "Write match story"
        if not st.button(label, icon=":material/edit_note:", key="story_open"):
            return
        if match_id not in stories:
            if not llm.is_ready():
                st.info("The match story needs the chat assistant's free Groq key. See README → Chat Assistant setup.")
                return
            if agent.questions_used(st.session_state) >= agent.MAX_QUESTIONS:
                st.info("Demo limit reached — refresh later.")
                return
            with st.spinner("Writing the story from the turning points…"):
                story = write_story(match_id)
            if story.tokens_used:            # stories share the visitor's question allowance
                st.session_state["chat_used"] = agent.questions_used(st.session_state) + 1
            if not story.ok:
                st.warning(story.text)
                return
            stories[match_id] = story
        shown.add(match_id)
        st.rerun()                           # draw the card in place of the button

    story = stories[match_id]
    with st.container(key="story_card"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html('<div class="pp-story-title">Match story</div>')
            if st.button("Close", icon=":material/close:", key="story_close", type="tertiary"):
                shown.discard(match_id)
                st.rerun()
        paragraphs = "".join(f"<p>{escape(p)}</p>" for p in story.text.split("\n") if p.strip())
        st.html(f'<div class="pp-story">{paragraphs}<small>Based on: '
                f'{escape("; ".join(story.based_on))}</small></div>')


# --- A shared link (?match=...&ball=...) decides where we start ---
if "match" in st.query_params:
    wanted, ball = st.query_params["match"], st.query_params.get("ball", "")
    if wanted in set(load_matches()["match_id"]):
        st.session_state["replay_match"] = wanted
        st.session_state["replay_start"] = int(ball) if ball.isdecimal() else 0
    else:
        st.warning("Match not found. Here is one of the closest finishes instead.")
        st.session_state.pop("replay_match", None)
    st.query_params.clear()      # otherwise the link would keep overriding the dropdown

# --- Match selection ---
section_title("Match selection")
left, middle, right = panel("match_selection").columns([1, 1.3, 3])
season, team = season_team_filters((left, middle))
matches = predict.list_matches(season, team)
if matches.empty:
    nothing_found("No full 20-over chases match these filters. Try another season or team.")
    footer()
    st.stop()
ids = matches["match_id"].tolist()
labels = dict(zip(ids, matches["label"]))
remembered = st.session_state.get("replay_match", DEFAULT_MATCH)
match_id = right.selectbox("Match", ids, index=ids.index(remembered) if remembered in ids else 0,
                           format_func=labels.get, key=f"match_{season}_{team}")
if match_id != remembered:
    st.session_state["replay_start"] = 0         # a different match starts at the first ball
st.session_state["replay_match"] = match_id

match = matches.set_index("match_id").loc[match_id]
curve = load_curve(match_id)
start = min(st.session_state.get("replay_start", 0), len(curve) - 1)

# --- Match summary ---
section_title("Match summary")
title, result = match_title(match, curve)
match_story(match_id)

# --- The player: replay controls, win probability chart and match statistics ---
reply = replay_player(match_payload(curve, result, start, highlight=start or None))
for asked_at, wants in ((reply.what_if, "what_if"), (reply.ask, "ask")):
    if asked_at is None:
        continue
    # Take the numbers from our own table, not from the browser.
    now = curve.iloc[min(max(int(asked_at), 0), len(curve) - 1)]
    if now["stage"] == "live" and now["legal_balls"] > 0:
        st.session_state["replay_start"] = int(asked_at)      # so coming back lands on the same ball
        situation = {
            "runs_needed": int(now["runs_needed"]), "balls_left": int(now["balls_left"]),
            "wickets_left": int(now["wickets_left"]), "target": int(now["target"]),
        }
        if wants == "ask":
            open_chat_with(situation_question(**situation))
        st.session_state["what_if_from"] = situation
        st.switch_page("views/2_What_If.py")

# --- Below the player ---
section_title("Biggest turning points")
key_moment_cards(load_turning_points(match_id, 4))

section_title("Runs by over")
fig = go.Figure()
for _, innings in load_worm(match_id).groupby("innings"):
    name = innings["batting_team"].iloc[0]
    fig.add_scatter(
        x=[0] + innings["overs_bowled"].tolist(), y=[0] + innings["runs"].tolist(), mode="lines+markers",
        name=name, line=dict(color=team_colour(name), width=2.5), marker_size=6,
        hovertemplate=name + "<br>After over %{x}: %{y} runs<extra></extra>",
    )
fig.update_xaxes(title="Overs", range=[-0.2, 20.4], dtick=2)
fig.update_yaxes(title="Total runs", rangemode="tozero")
with panel("worm"):
    show(style(fig, 340))

footer()
