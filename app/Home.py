# app/Home.py
# Start the app with:  streamlit run app/Home.py
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[1])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import plotly.graph_objects as go
import streamlit as st
from sklearn.calibration import calibration_curve

from app.common import GREY, HELPS, footer, load_metrics, load_test_predictions, setup_page, show, style

setup_page("🏏 PitchPulse")
st.write(
    "PitchPulse watches a Pakistan Super League chase ball by ball and works out each team's chance of "
    "winning. Replay any full 20-over chase since 2016, try your own match situation, or find the single "
    "balls that turned matches around."
)

metrics = load_metrics()
final = metrics["final_model"]
a, b, c = st.columns(3)
a.metric("Matches used", metrics["total_matches"])
b.metric("Test log loss", f"{final['log_loss']:.2f}",
         help=f"Lower is better. Always guessing the average scores {metrics['always_guess_average']['log_loss']:.2f}.")
c.metric("Right winner picked in the last 5 overs", f"{final['accuracy_last_5_overs']:.0%}")
st.caption(f"Tested on {metrics['test_matches']} matches from {' and '.join(metrics['test_seasons'])} "
           "that the test model was not trained on. The app then uses a version trained on all matches.")

st.subheader("Explore")
links = st.columns(4)
links[0].page_link("pages/1_Match_Replay.py", label="Match Replay", icon="▶️")
links[1].page_link("pages/2_What_If.py", label="What-If", icon="🤔")
links[2].page_link("pages/3_Turning_Points.py", label="Turning Points", icon="⚡")
links[3].page_link("pages/4_Grounds_and_Players.py", label="Grounds and Players", icon="🏟️")

left, right = st.columns(2, gap="large")
with left:
    st.subheader("How it works")
    st.markdown(
        """
1. **The situation.** After every ball, the match becomes a few numbers: runs needed, balls left,
   wickets left, run rates and the last two overs.
2. **The model.** A logistic regression learned from past PSL chases how often teams win from each
   kind of situation. It beat a random forest and XGBoost on the test seasons.
3. **The last over.** With six balls or fewer left, it gradually switches to working out every way
   the over could go, using real death-over balls.

**What it can't see:** who is batting or bowling, the pitch, or the weather. It only knows the score.
        """
    )
with right:
    st.subheader("Can you trust the percentages?")
    test = load_test_predictions()
    actual, predicted = calibration_curve(test["chase_won"], test["p_chase"], n_bins=10)
    fig = go.Figure()
    fig.add_scatter(x=[0, 100], y=[0, 100], mode="lines", name="Perfect",
                    line=dict(color=GREY, dash="dash", width=1), hoverinfo="skip")
    fig.add_scatter(x=predicted * 100, y=actual * 100, mode="lines+markers", name="PitchPulse",
                    line=dict(color=HELPS, width=2.5), marker_size=9,
                    hovertemplate="Model said %{x:.0f}%<br>Chases won: %{y:.0f}%<extra></extra>")
    fig.update_xaxes(title="Model's win chance (%)", range=[0, 102])
    fig.update_yaxes(title="Chases actually won (%)", range=[0, 102])
    show(style(fig, 340))
    st.caption("Points above the dashed line mean chasing teams did better than the model expected. "
               "In 2025 and 2026 it was too cautious about chases in the middle of the range.")

footer()
