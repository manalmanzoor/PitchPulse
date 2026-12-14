# Home: what PitchPulse is, how good it is, and where to go next.
import streamlit as st

from app.ui import art
from app.ui.charts import calibration_chart, show
from app.ui.components import explore_card, footer, hero, metric_card, numbered_steps, panel, section_title
from app.ui.data import load_metrics, load_model, load_test_predictions

metrics, model = load_metrics(), load_model()
final = metrics["final_model"]

hero("Predict. Analyse. Experience PSL.",
     "PitchPulse follows Pakistan Super League chases ball by ball and shows each team's chance of winning.",
     "views/1_Match_Replay.py", "Explore now")

a, b, c = st.columns(3)
with a:
    metric_card("matches", "Matches analysed", metrics["total_matches"])
with b:
    metric_card("loss", "Test log loss", f"{final['log_loss']:.2f}",
                tip="How far off the predictions are. Lower is better. Always guessing the average "
                    f"scores {metrics['always_guess_average']['log_loss']:.2f}.")
with c:
    metric_card("winner", "Right winner (last 5 overs)", f"{final['accuracy_last_5_overs']:.0%}",
                tip=f"How often the favourite went on to win, in {metrics['test_matches']} test matches "
                    f"from {' and '.join(metrics['test_seasons'])}.")

section_title("Explore")
cards = [
    ("replay", art.photo("card_replay") or art.as_url(art.card_replay()),
     "Play back a chase and watch the chances move.", "views/1_Match_Replay.py", "Match Replay"),
    ("what_if", art.as_url(art.card_what_if()),
     "Make up a situation and see who is ahead.", "views/2_What_If.py", "What-If"),
    ("turning", art.photo("card_turning_points") or art.as_url(art.card_turning_points()),
     "The single balls that changed matches.", "views/3_Turning_Points.py", "Turning Points"),
    ("grounds", art.photo("card_grounds") or art.as_url(art.card_grounds()),
     "Where chasing is easiest, and who delivers.", "views/4_Grounds_and_Players.py", "Grounds & Players"),
]
for column, card in zip(st.columns(4), cards):
    with column:
        explore_card(*card)

left, right = st.columns(2, gap="large")
with left:
    section_title("How it works")
    # Read the model's name from the saved file, so this text stays true if the model changes.
    name = model["model_name"]
    others = [m for m in metrics["models"] if "calibrated" not in m and m != name]
    steps = [
        ("The situation.", "After every ball, the match becomes a few numbers: runs needed, balls left, "
                           "wickets left, run rates and more."),
        ("The model.", f"A {name.lower()} model learned from past PSL chases how often teams win from each "
                       f"situation. It did better than {' and '.join(others)} on the test matches."),
    ]
    if "ball_outcomes" in model:
        steps.append(("The last over.", "With six balls or fewer left, it gradually switches to working out "
                                        "every way the over could go, using real death-over balls."))
    numbered_steps(steps)
    st.caption("It only knows the score. It can't see who is batting or bowling, the pitch or the weather.")
with right:
    section_title("Can you trust the percentages?")
    with panel("trust"):
        show(calibration_chart(load_test_predictions()))
        st.caption("If the model were perfect, the solid line would sit on the dashed one. Above it, chasing "
                   f"teams won more often than predicted, so in {' and '.join(metrics['test_seasons'])} the "
                   "model was a little too cautious about chases.")

footer()
