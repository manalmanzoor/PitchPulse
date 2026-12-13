# Replay a chase ball by ball.
import sys
import time
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import plotly.graph_objects as go
import streamlit as st

from app.common import (
    curve_chart, footer, load_curve, load_turning_points, load_worm, season_team_filters, setup_page,
    show, style, team_colour, win_bar,
)
from src import predict

setup_page("Match Replay")


def count(number, word):
    return f"{number} {word}{'' if number == 1 else 's'}"


# --- Pick a match ---
season, team = season_team_filters()
matches = predict.list_matches(season, team)
if matches.empty:
    st.info("No full 20-over chases match these filters. Try another season or team.")
    footer()
    st.stop()
labels = matches.set_index("match_id")["label"]
match_id = st.selectbox("Match", labels.index, format_func=labels.get)

match = matches.set_index("match_id").loc[match_id]
curve = load_curve(match_id)
chasing = match["chasing_team"]
defending = match["team2"] if chasing == match["team1"] else match["team1"]
end = curve.iloc[-1]
if match["chase_won"]:
    margin = f"{count(10 - end['wkts_so_far'], 'wicket')} with {count(end['balls_left'], 'ball')} left"
else:
    margin = count(match["target"] - 1 - end["runs_so_far"], "run")
st.subheader(f"{chasing} chasing {match['target']} against {defending}")
st.write(f"**Result:** {match['winner']} won by {margin}")

# --- Controls ---
last_row = len(curve) - 1
position_key = f"position_{match_id}"     # one per match, so a new match starts at its end
# A widget's value can't be changed after it is drawn, so Play leaves its final position
# here and it is applied on the next run, before the slider exists.
if st.session_state.pop("finished", None) == match_id:
    st.session_state[position_key] = last_row
st.session_state.setdefault(position_key, last_row)

play_col, speed_col, jump_col = st.columns([1, 2, 5], vertical_alignment="bottom")
play = play_col.button("▶ Play", type="primary", width="stretch")
speed = speed_col.slider("Speed (balls per second)", 1, 4, 3)
position = jump_col.slider("Jump to ball (counts wides and no-balls)", 0, last_row, key=position_key)

# --- The live part, redrawn for every ball while playing ---
bar_area = st.empty()
chart_col, side_col = st.columns([3, 1], gap="large")
chart_area = chart_col.empty()
with side_col:
    situation_area = st.empty()
    st.markdown("**Biggest turning points**")
    for point in load_turning_points(match_id, 3).itertuples():
        st.markdown(f"- {point.description}")


def draw(row):
    now = curve.iloc[row]
    with bar_area.container():
        win_bar(chasing, defending, now["p_chase"])
    with chart_area.container():
        show(curve_chart(curve, upto=row), key=f"curve_{match_id}_{row}")
    with situation_area.container():
        st.markdown(f"**Ball {now['ball']}: {now['runs_so_far']}/{now['wkts_so_far']}**")
        a, b = st.columns(2)
        a.metric("Runs needed", max(now["runs_needed"], 0))
        b.metric("Balls left", now["balls_left"])
        a.metric("Wickets left", now["wickets_left"])
        b.metric("Required rate", f"{now['rrr']:.1f}" if now["stage"] != "end" else "–")


if not play:
    draw(position)

# --- Worm ---
st.subheader("Runs by over")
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
show(style(fig, 340))

footer()

# --- Play ---
# Last on purpose: everything else is already on the page while this loop runs.
if play:
    start = 0 if position == last_row else position    # at the end, Play starts over
    for row in range(start, last_row + 1):
        started = time.time()
        draw(row)
        # Drawing takes time too, so only wait for whatever is left of this ball's turn.
        time.sleep(max(0, 1 / speed - (time.time() - started)))
    st.session_state["finished"] = match_id
    st.rerun()
