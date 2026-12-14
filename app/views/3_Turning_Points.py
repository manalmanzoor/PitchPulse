# The single balls that swung PSL chases the most.
import streamlit as st

from app.ui.charts import curve_chart, show
from app.ui.components import footer, page_header, panel, section_title
from app.ui.data import load_curve, season_team_filters
from src import predict

ROWS_SHOWN = 100

page_header("Turning Points",
            "The balls that moved the chasing team's win chance the most. Select a row to see its match.")

season, team = season_team_filters(panel("filters").columns(2))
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
        "Match": st.column_config.TextColumn(width=200),
        "Before": st.column_config.NumberColumn(format="%.0f%%", help="Chasing team's win chance before the ball"),
        "After": st.column_config.NumberColumn(format="%.0f%%", help="Chasing team's win chance after the ball"),
        "Change": st.column_config.NumberColumn(format="%+.0f", help="In percentage points"),
    },
)

selected = choice.selection.rows
point = points.iloc[selected[0] if selected else 0]     # the biggest swing until a row is selected
section_title(f"{point['team1']} vs {point['team2']}, {point['date']}")
with panel("turning_point"):
    st.write(f"**{point['description']}** ({point['batting_team']} chasing {point['target']}, won by {point['winner']})")
    show(curve_chart(load_curve(point["match_id"]), highlight=point["delivery_idx"], height=420))

footer()
