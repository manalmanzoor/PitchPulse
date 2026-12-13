# src/features.py
# Turns the raw ball-by-ball table into tables the analysis and the model can use.
# Run "python src/features.py" to rebuild data/processed/chase_features.parquet.
import sys
from pathlib import Path

import pandas as pd

# "python src/features.py" only puts src/ on the import path, so add the project root too.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.paths import PROCESSED_DIR

BALLS_PER_INNINGS = 120
WICKETS_PER_INNINGS = 10

# The model's inputs. The order matters: the model expects columns in exactly this order.
FEATURES = [
    "runs_needed", "balls_left", "wickets_left", "crr", "rrr", "rr_gap",
    "runs_last12", "wkts_last12", "phase", "target",
]
LABEL = "chase_won"

# Not used by the model, but the app needs them to describe each ball.
INFO_COLUMNS = [
    "match_id", "season", "date", "venue", "team1", "team2", "batting_team",
    "delivery_idx", "over", "legal_balls", "batter", "bowler", "runs_total",
    "is_wicket", "runs_so_far", "wkts_so_far", "winner",
]


def season_order(balls: pd.DataFrame) -> list[str]:
    """Seasons from oldest to newest, using the first match date of each season.

    Season names mix two styles ("2020/21", "2021"), so dates are the safe way to order them.
    Dates are stored as YYYY-MM-DD text, which sorts correctly as it is.
    """
    return balls.groupby("season")["date"].min().sort_values().index.tolist()


def build_matches(balls: pd.DataFrame) -> pd.DataFrame:
    """One row per match, with an `is_clean` flag for matches the model can learn from."""
    matches = balls.groupby("match_id").agg(
        season=("season", "first"),
        date=("date", "first"),
        venue=("venue", "first"),
        team1=("team1", "first"),
        team2=("team2", "first"),
        winner=("winner", "first"),
        method=("method", "first"),
        result=("result", "first"),
    )

    # Joining on match_id leaves NaN where a match has no second innings.
    first = balls[balls["innings"] == 1].groupby("match_id")
    second = balls[balls["innings"] == 2].groupby("match_id")
    matches = matches.assign(
        first_innings_score=first["runs_total"].sum(),
        chasing_team=second["batting_team"].first(),
        target=second["target"].first(),
        target_overs=second["target_overs"].first(),
    )
    matches["has_second_innings"] = matches["chasing_team"].notna()

    # Rain rules, ties and shortened chases are a different game from a normal
    # 20-over chase, so they would teach the model the wrong thing.
    matches["is_clean"] = (
        matches["method"].isna()
        & matches["result"].isna()
        & matches["has_second_innings"]
        & (matches["target_overs"].isna() | (matches["target_overs"] == 20))
    )

    # Only meaningful for clean matches; the others have no fair winner of the chase.
    matches["chase_won"] = (matches["winner"] == matches["chasing_team"]).astype(int)
    return matches.sort_values("date", kind="stable").reset_index()


def add_rates_and_phase(df: pd.DataFrame) -> pd.DataFrame:
    """Add run rates and phase. Needs runs_so_far, legal_balls, runs_needed and balls_left.

    Training rows and What-If rows both go through here, so they can never be
    calculated in two different ways.
    """
    # .clip(lower=1) avoids dividing by zero before the first ball and after the last.
    crr = df["runs_so_far"] * 6 / df["legal_balls"].clip(lower=1)
    rrr = df["runs_needed"] * 6 / df["balls_left"].clip(lower=1)
    # Powerplay = overs 1-6 (0), middle = overs 7-16 (1), death = overs 17-20 (2).
    phase = (df["legal_balls"] > 36).astype(int) + (df["legal_balls"] > 96).astype(int)
    return df.assign(crr=crr, rrr=rrr, rr_gap=rrr - crr, phase=phase)


def add_state_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add the match situation after each delivery.

    `df` must hold every second-innings delivery, including wides and no-balls:
    they add runs, so dropping them first would make the score wrong.
    """
    df = df.sort_values(["match_id", "delivery_idx"]).reset_index(drop=True)
    by_match = df.groupby("match_id")

    df["runs_so_far"] = by_match["runs_total"].cumsum()
    df["wkts_so_far"] = by_match["is_wicket"].cumsum()
    df["runs_needed"] = df["target"] - df["runs_so_far"]
    df["balls_left"] = BALLS_PER_INNINGS - df["legal_balls"]
    df["wickets_left"] = WICKETS_PER_INNINGS - df["wkts_so_far"]

    # Momentum: what happened in the last 12 deliveries (about two overs).
    for new, source in [("runs_last12", "runs_total"), ("wkts_last12", "is_wicket")]:
        rolling = by_match[source].rolling(12, min_periods=1).sum()
        df[new] = rolling.reset_index(level=0, drop=True).astype(int)

    return add_rates_and_phase(df)


def build_chase_table(balls: pd.DataFrame, every_delivery: bool = False) -> pd.DataFrame:
    """The training table: one row per legal ball of every clean chase.

    every_delivery=True also keeps wides, no-balls and the finishing ball. The app
    needs those so each change in win probability goes to the right batter and bowler.
    """
    matches = build_matches(balls)
    clean = matches[matches["is_clean"]].set_index("match_id")

    # Number the deliveries before filtering, so their original order is never lost.
    df = balls.assign(delivery_idx=balls.groupby(["match_id", "innings"]).cumcount())
    df = df[(df["innings"] == 2) & df["match_id"].isin(clean.index)].copy()

    # Older files can lack a target; it is always the first-innings score + 1.
    # (astype(float) keeps this working when no match is clean and the column is empty.)
    fallback = df["match_id"].map(clean["first_innings_score"]).astype(float) + 1
    df["target"] = df["target"].fillna(fallback).astype(int)
    df[LABEL] = (df["winner"] == df["batting_team"]).astype(int)

    df = add_state_features(df)

    info = [c for c in INFO_COLUMNS if c not in FEATURES]
    if every_delivery:
        return df[info + ["is_legal"] + FEATURES + [LABEL]]

    # Keep live situations only: once the chase is won or lost there is nothing to predict.
    live = (
        (df["is_legal"] == 1)
        & (df["runs_needed"] > 0) & (df["wickets_left"] > 0) & (df["balls_left"] > 0)
    )
    return df.loc[live, info + FEATURES + [LABEL]].reset_index(drop=True)


def state_to_features(runs_needed, balls_left, wickets_left, target,
                      runs_last12=None, wkts_last12=0) -> pd.DataFrame:
    """Turn one typed-in situation into a one-row table the model can read."""
    legal_balls = BALLS_PER_INNINGS - balls_left
    runs_so_far = target - runs_needed
    if runs_last12 is None:
        # Assume the recent pace equals the average pace (crr * 2 = runs per 12 balls),
        # but never more than the runs actually scored, which matters in the first two overs.
        crr = runs_so_far * 6 / max(legal_balls, 1)
        runs_last12 = min(crr * 2, runs_so_far)

    row = pd.DataFrame([{
        "runs_needed": runs_needed, "balls_left": balls_left, "wickets_left": wickets_left,
        "target": target, "runs_last12": runs_last12, "wkts_last12": wkts_last12,
        "legal_balls": legal_balls, "runs_so_far": runs_so_far,
    }])
    return add_rates_and_phase(row)[FEATURES]


if __name__ == "__main__":
    chase = build_chase_table(pd.read_parquet(PROCESSED_DIR / "balls.parquet"))
    chase.to_parquet(PROCESSED_DIR / "chase_features.parquet", index=False)
    print("Table shape:", chase.shape)
    print("Matches:", chase["match_id"].nunique())
    print("Mean of chase_won (per ball):", round(chase[LABEL].mean(), 3))
    print("Chase win rate (per match):", round(chase.groupby("match_id")[LABEL].first().mean(), 3))
