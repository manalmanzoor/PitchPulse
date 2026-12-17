# Checks the first-innings rows that the replay animation plays before the chase.
import pandas as pd

from app.ui.replay_player import match_payload
from src import innings, predict
from src.paths import PROCESSED_DIR

LAHORE_V_QUETTA = "1475271"      # Quetta made 201/9, so the target was 202
COLUMNS = ["innings", "batting_team", "over", "is_legal", "batter", "bowler", "runs_total", "is_wicket"]


def match_balls():
    return pd.read_parquet(PROCESSED_DIR / "balls.parquet", filters=[("match_id", "==", LAHORE_V_QUETTA)], columns=COLUMNS)


def test_first_innings_adds_up_to_the_target():
    rows = innings.first_innings_rows(match_balls())
    assert rows.iloc[0]["ball"] == "0.0" and rows.iloc[0]["runs_so_far"] == 0      # the "before the first ball" row
    assert rows["runs_so_far"].iloc[-1] == 201 and rows["wkts_so_far"].iloc[-1] == 9
    assert rows["legal_balls"].iloc[-1] == 120 and rows["balls_left"].iloc[-1] == 0
    assert rows["runs_so_far"].is_monotonic_increasing


def test_first_innings_ball_labels_follow_scorecard_notation():
    rows = innings.first_innings_rows(match_balls())
    assert rows["ball"].iloc[1] == "0.1"                 # first legal ball of the first over
    assert rows.loc[rows["is_legal"] == 1, "ball"].iloc[-1] == "19.6"


def test_payload_carries_both_innings_for_the_animation():
    rows = innings.first_innings_rows(match_balls())
    payload = match_payload(predict.match_curve(LAHORE_V_QUETTA), "Lahore won", first_innings=("Quetta Gladiators", rows))
    first = payload["first"]
    assert first["team"]["name"] == "Quetta Gladiators" and first["final"] == "201/9"
    assert len(first["balls"]) == len(rows)
    assert {"bowler", "batter", "runs", "legal", "wicket", "score"} <= first["balls"][5].keys()
    assert match_payload(predict.match_curve(LAHORE_V_QUETTA), "x")["first"] is None      # still works without it
