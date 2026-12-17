# Grounds & Players: where chasing is easiest, and which players most often decide a chase.
# Written for a first-time visitor: the answer first, one plain sentence per chart, and the
# counting rules tucked away in "How we counted".
from html import escape

import streamlit as st

from app.ui.charts import HELPS, LIME, bar_chart, show
from app.ui.components import footer, page_header, panel, section_title
from src import predict


def takeaway(text):
    """One highlighted line with the main answer of a section. `text` may contain <b> tags."""
    st.html(f'<div class="pp-takeaway"><p>{text}</p></div>')


page_header("Grounds & Players", "Where is chasing easiest, and which players most often decide a chase?")

# --- Grounds -------------------------------------------------------------------------------------
section_title("Where is chasing easiest?")
venues = predict.venue_stats(min_matches=8)
best = venues.iloc[0]
best_wins = round(best["chase_win_pct"] * best["matches"] / 100)
takeaway(f"Best place to chase: <b>{escape(best['venue'])}</b>. The team batting second won "
               f"<b>{best['chase_win_pct']:.0f}%</b> of matches there ({best_wins} of {best['matches']}).")
with panel("grounds"):
    st.markdown("Each bar shows **how often the team batting second won** at that ground.")
    # The number of matches goes under each name, so the label at the end of the bar stays short
    # enough for a phone screen.
    show(bar_chart(
        [f"{v.venue}<br><span style='font-size:11px'>{v.matches} matches</span>" for v in venues.itertuples()],
        venues["chase_win_pct"], [f"{v:.0f}%" for v in venues["chase_win_pct"]],
        [LIME] + [HELPS] * (len(venues) - 1), "Chases won (%)", x_range=[0, 100],
    ))
    st.caption("Only grounds with at least 8 matches. A gap of a few percent can simply be luck.")

# --- Players -------------------------------------------------------------------------------------
section_title("Which players win chases?")
with panel("wins_added"):
    st.markdown("We score players by **wins added**: how much they changed their team's chance of winning, "
                "not how many runs or wickets they got.")
    st.html("""<ol class="pp-explain">
        <li><b>Before every ball</b>, PitchPulse knows the chasing team's chance of winning.</li>
        <li><b>A six pushes it up, a wicket pulls it down.</b> The batter and the bowler share that change:
            if a six lifts the chance from 40% to 55%, the batter gets +0.15 and the bowler −0.15.</li>
        <li><b>Add up every ball.</b> A total of <b>1.0 is one whole match won</b> for the team.</li>
    </ol>""")

impact = predict.player_impact(top=20)
SIDES = [("batters", "Batters who win chases", "batting second"),
         ("bowlers", "Bowlers who stop chases", "bowling against a chase")]
for column, (role, title, doing) in zip(st.columns(2, gap="large"), SIDES):
    table = impact[role]
    top = table.iloc[0]
    with column:
        section_title(title)
        takeaway(f"<b>{escape(top['player'])}</b> leads with <b>+{top['total_wpa']:.1f} wins added</b> "
                       f"in {top['matches']} matches {doing}.")
        with panel(role):
            top10 = table.head(10)
            show(bar_chart(top10["player"], top10["total_wpa"], [f"+{v:.1f}" for v in top10["total_wpa"]],
                           HELPS, "Wins added", x_range=[0, top10["total_wpa"].max() * 1.2]))
            with st.expander("See the top 20"):
                st.dataframe(
                    table.rename(columns={"player": "Player", "matches": "Matches", "balls": "Balls",
                                          "total_wpa": "Wins added", "wpa_per_100_balls": "Per 100 balls"}),
                    hide_index=True,
                    column_config={name: st.column_config.NumberColumn(format="%+.2f")
                                   for name in ("Wins added", "Per 100 balls")},
                )

with st.expander("How we counted"):
    st.markdown(
        f"- Only **full 20-over chases**: matches cut short by rain, ties and abandoned games are left out.\n"
        f"- Players need at least **{predict.MIN_PLAYER_BALLS} balls** in chases to appear, so a few lucky balls "
        "can't put someone on top.\n"
        "- **Wins added** is also called *win probability added (WPA)* in sports analytics.\n"
        "- A **run-out** counts against the batter on strike, because the data used here doesn't say who was out.\n"
        "- Karachi's main ground changed its name. Both names are counted as one ground."
    )

footer()
