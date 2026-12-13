# Which grounds favour chasing, and which players win chases.
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import streamlit as st

from app.common import HELPS, bar_chart, footer, setup_page, show
from src import predict

setup_page("Grounds and Players")

st.subheader("Where is chasing easiest?")
venues = predict.venue_stats(min_matches=8)
show(bar_chart(
    venues["venue"], venues["chase_win_pct"],
    [f"{v.chase_win_pct:.0f}% ({v.matches} matches)" for v in venues.itertuples()],
    HELPS, "Chases won (%)", x_range=[0, 100],
))
st.caption("Grounds with at least 8 full 20-over chases. Small differences can easily be luck, especially with "
           "few matches. Karachi's ground is counted once, although its name changed.")

st.subheader("Who are the clutch players?")
st.markdown(
    "**Win probability added (WPA)** measures how much a player changed the result, not how many runs or "
    "wickets they got. If a six lifts the chase from 40% to 55%, the batter earns +0.15 and the bowler loses "
    "0.15. A total of 1.0 is worth one whole match."
)
impact = predict.player_impact(top=20)
for column, role, title in zip(st.columns(2, gap="large"), ["batters", "bowlers"],
                               ["Batters in chases", "Bowlers defending a target"]):
    with column:
        st.markdown(f"**{title}**")
        top10 = impact[role].head(10)
        show(bar_chart(top10["player"], top10["total_wpa"], [f"{v:+.2f}" for v in top10["total_wpa"]],
                       HELPS, "Total WPA", x_range=[0, top10["total_wpa"].max() * 1.2]))
        with st.expander("Top 20 table"):
            st.dataframe(
                impact[role].rename(columns={"player": "Player", "matches": "Matches", "balls": "Balls",
                                             "total_wpa": "Total WPA", "wpa_per_100_balls": "WPA per 100 balls"}),
                hide_index=True,
                column_config={name: st.column_config.NumberColumn(format="%+.2f")
                               for name in ("Total WPA", "WPA per 100 balls")},
            )
st.caption(f"Second innings only, at least {predict.MIN_PLAYER_BALLS} balls. Run-outs count against the batter on "
           "strike, because the data used here doesn't record who was out.")

footer()
