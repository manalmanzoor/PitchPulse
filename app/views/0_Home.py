# Home: what PitchPulse is, how good it is, and how it works.
import streamlit as st

from app.ui.charts import calibration_chart, show
from app.ui.components import footer, hero, icon_steps, info_tip, metric_card, panel, section_title
from app.ui.data import load_metrics, load_test_predictions

metrics = load_metrics()
final = metrics["final_model"]

# The opening animation plays once per visit, not every time Home is opened again.
play = not st.session_state.get("home_played")
st.session_state["home_played"] = True

hero("Predict. Analyse. Experience PSL.",
     "PitchPulse follows Pakistan Super League chases ball by ball and shows each team's chance of winning.",
     "views/1_Match_Replay.py", "Explore now", play=play)

a, b, c = st.columns(3)
with a:
    metric_card("matches", "Matches analysed", metrics["total_matches"], count=metrics["total_matches"],
                play=play, delay=1.5)
with b:
    metric_card("loss", "Test log loss ↓", f"{final['log_loss']:.2f}", play=play, delay=1.65,
                tip="How far off the predictions are. Lower is better. Always guessing the average "
                    f"scores {metrics['always_guess_average']['log_loss']:.2f}.")
with c:
    right = round(final["accuracy_last_5_overs"] * 100)
    metric_card("winner", "Right winner (last 5 overs) ↑", f"{right}%", count=right, play=play, delay=1.8,
                tip=f"How often the favourite went on to win, in {metrics['test_matches']} test matches "
                    f"from {' and '.join(metrics['test_seasons'])}.")

left, right_side = st.columns([1.15, 1], gap="medium")
with left, panel("how"):
    with st.container(horizontal=True, vertical_alignment="center"):
        section_title("How it works")
        if st.button("Quick Guide", key="quick_guide", type="tertiary"):
            st.session_state["tour_step"] = 0      # opens the guided tour
            st.rerun()
    icon_steps([
        ("stumps", "Match Data", "Score, wickets & balls remaining."),
        ("brain", "ML Prediction", "Model calculates winning chances."),
        ("growth", "Win Probability", "Updates after every ball."),
    ])
with right_side, panel("trust"):
    section_title("Prediction Reliability")
    show(calibration_chart(load_test_predictions()))
    seasons = " and ".join(metrics["test_seasons"])
    st.html(f'<p class="pp-chart-note">Predictions are well calibrated with a slight cautious bias.'
            f'{info_tip(f"If the model were perfect, the green line would sit on the dashed one. Above it, chasing teams won more often than predicted, so in {seasons} the model was a little too cautious about chases.")}</p>')

footer()
