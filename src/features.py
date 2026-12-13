# src/features.py
# Turns the raw ball-by-ball table into tables the analysis and the model can use.
# (Phase 2 adds the model features to this file.)
import pandas as pd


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
