# The single balls that swung PSL chases the most.
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import streamlit as st

from app.common import curve_chart, footer, load_curve, season_team_filters, setup_page, show
from src import predict

ROWS_SHOWN = 100

setup_page("Turning Points")
st.write("The balls that moved the chasing team's win chance the most. Select a row to see its match.")

season, team = season_team_filters()
points = predict.top_turning_points(ROWS_SHOWN, season, team)
if points.empty:
    st.info("No full 20-over chases match these filters. Try another season or team.")
    footer()
    st.stop()

table = points.assign(
    match=points["team1"] + " vs " + points["team2"],
    before=points["p_before"] * 100, after=points["p_chase"] * 100, change=points["wpa"] * 100,
)
columns = {
    "date": "Date", "match": "Match", "ball": "Over", "batter": "Batter",
    "bowler": "Bowler", "event": "What happened", "before": "Before", "after": "After", "change": "Change",
}
choice = st.dataframe(
    table[list(columns)].rename(columns=columns), hide_index=True, height=360,
    on_select="rerun", selection_mode="single-row", key=f"points_{season}_{team}",
    column_config={
        "Match": st.column_config.TextColumn(width=215),
        "Before": st.column_config.NumberColumn(format="%.0f%%", help="Chasing team's win chance before the ball"),
        "After": st.column_config.NumberColumn(format="%.0f%%", help="Chasing team's win chance after the ball"),
        "Change": st.column_config.NumberColumn(format="%+.0f", help="In percentage points"),
    },
)

selected = choice.selection.rows
point = points.iloc[selected[0] if selected else 0]     # the biggest swing until a row is selected
st.subheader(f"{point['team1']} vs {point['team2']}, {point['date']}")
st.write(f"**{point['description']}** ({point['batting_team']} chasing {point['target']}, won by {point['winner']})")
show(curve_chart(load_curve(point["match_id"]), highlight=point["delivery_idx"], height=420))

footer()
