# Which grounds favour chasing, and which players win chases.
import streamlit as st

from app.ui.charts import HELPS, LIME, bar_chart, show
from app.ui.components import footer, page_header, panel, section_title
from src import predict

page_header("Grounds & Players", "Where chasing is easiest, and which players change results the most.")

section_title("Where is chasing easiest?")
venues = predict.venue_stats(min_matches=8)
with panel("grounds"):
    show(bar_chart(
        venues["venue"], venues["chase_win_pct"],
        [f"{v.chase_win_pct:.0f}% ({v.matches} matches)" for v in venues.itertuples()],
        [LIME] + [HELPS] * (len(venues) - 1), "Chases won (%)", x_range=[0, 100],
    ))
    st.caption("Grounds with at least 8 full 20-over chases. Small differences can easily be luck, especially with "
               "few matches. Karachi's ground is counted once, although its name changed.")

section_title("Who are the clutch players?")
st.markdown(
    "**Win probability added (WPA)** measures how much a player changed the result, not how many runs or "
    "wickets they got. If a six lifts the chase from 40% to 55%, the batter earns +0.15 and the bowler loses "
    "0.15. A total of 1.0 is worth one whole match."
)
impact = predict.player_impact(top=20)
for column, role, title in zip(st.columns(2, gap="large"), ["batters", "bowlers"],
                               ["Batters in chases", "Bowlers defending a target"]):
    with column, panel(role):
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
