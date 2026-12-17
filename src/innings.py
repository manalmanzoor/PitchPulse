# src/innings.py
# The first innings of a match, ball by ball. The model is about the chase, but the team that
# batted first set the target, so the replay plays their innings too (animation only, no win chance).
import pandas as pd

BALLS_PER_INNINGS = 120


def first_innings_rows(balls: pd.DataFrame) -> pd.DataFrame:
    """One row per delivery of the first innings, with a "before the first ball" row at the top.

    `balls` holds the ball rows of ONE match, in the order they were bowled
    (columns: innings, over, is_legal, batter, bowler, runs_total, is_wicket).
    """
    first = balls[balls["innings"] == 1].reset_index(drop=True)
    legal = first["is_legal"].astype(int)
    rows = pd.DataFrame({
        "over": first["over"].astype(int),                  # counted from 0, like the chase table
        "is_legal": legal,
        "batter": first["batter"], "bowler": first["bowler"],
        "runs_total": first["runs_total"].astype(int), "is_wicket": first["is_wicket"].astype(int),
    })
    rows["legal_balls"] = legal.cumsum()
    # Scorecard notation, as in the chase: 18.3 = 3rd ball of the 19th over. A wide keeps the number of the ball to be re-bowled.
    ball_in_over = legal.groupby(first["over"]).cumsum() + (1 - legal)
    rows["ball"] = rows["over"].astype(str) + "." + ball_in_over.astype(str)
    rows["runs_so_far"] = rows["runs_total"].cumsum()
    rows["wkts_so_far"] = rows["is_wicket"].cumsum()
    rows["balls_left"] = BALLS_PER_INNINGS - rows["legal_balls"]
    rows["crr"] = (rows["runs_so_far"] * 6 / rows["legal_balls"].where(rows["legal_balls"] > 0)).fillna(0.0)
    rows["over_ball"] = rows["legal_balls"] / 6

    start = pd.DataFrame([{
        "over": 0, "is_legal": 0, "batter": None, "bowler": None, "runs_total": 0, "is_wicket": 0, "legal_balls": 0,
        "ball": "0.0", "runs_so_far": 0, "wkts_so_far": 0, "balls_left": BALLS_PER_INNINGS, "crr": 0.0, "over_ball": 0.0,
    }])
    return pd.concat([start, rows], ignore_index=True)
