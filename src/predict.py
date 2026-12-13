# src/predict.py
# Everything the app and the chatbot can ask the model. No page does its own maths:
# they all call these functions, so the same question always gets the same answer.
#
# "WPA" = win probability added: how far one ball moved the chasing team's chance of winning.
import sys
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.features import (
    BALLS_PER_INNINGS, FEATURES, WICKETS_PER_INNINGS, build_chase_table, build_matches, state_to_features,
)
from src.last_over import chase_probability
from src.paths import MODELS_DIR, PROCESSED_DIR

MIN_PLAYER_BALLS = 120   # below this, one lucky innings could top the player rankings

# The same ground before and after it was renamed. Use the current name for both.
VENUE_ALIASES = {"National Stadium, Karachi": "National Bank Cricket Arena, Karachi"}

CURVE_COLUMNS = [
    "match_id", "season", "date", "venue", "team1", "team2", "batting_team", "winner",
    "delivery_idx", "stage",
    "ball", "over", "over_ball", "legal_balls", "is_legal", "batter", "bowler", "runs_total", "is_wicket",
    "runs_so_far", "wkts_so_far", "runs_needed", "balls_left", "wickets_left", "crr", "rrr", "target",
    "p_chase", "wpa",
]


# --- Loading (each file is read once, then kept in memory) ----------------------------

@lru_cache(maxsize=1)
def load_bundle() -> dict:
    return joblib.load(MODELS_DIR / "win_model.joblib")


@lru_cache(maxsize=1)
def _balls() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / "balls.parquet")


@lru_cache(maxsize=None)
def _artifact(name: str):
    """A table saved by build_artifacts.py, or None if it has not been built yet."""
    path = PROCESSED_DIR / f"{name}.parquet"
    return pd.read_parquet(path) if path.exists() else None


# --- One situation --------------------------------------------------------------------

def _check_state(runs_needed, balls_left, wickets_left, target):
    if not 1 <= balls_left <= BALLS_PER_INNINGS:
        raise ValueError(f"Balls left must be between 1 and {BALLS_PER_INNINGS} (got {balls_left}).")
    if not 1 <= wickets_left <= WICKETS_PER_INNINGS:
        raise ValueError(f"Wickets left must be between 1 and {WICKETS_PER_INNINGS} (got {wickets_left}).")
    if not runs_needed >= 1:
        raise ValueError(f"Runs needed must be at least 1 (got {runs_needed}).")
    if not target >= runs_needed:
        raise ValueError(f"The target ({target}) can't be smaller than the runs still needed ({runs_needed}).")


def win_prob_state(runs_needed, balls_left, wickets_left, target, runs_last12=None, wkts_last12=0) -> float:
    """Chance (0 to 1) that the chasing team wins from this situation."""
    _check_state(runs_needed, balls_left, wickets_left, target)
    row = state_to_features(runs_needed, balls_left, wickets_left, target, runs_last12, wkts_last12)
    return float(chase_probability(load_bundle(), row)[0])


def explain_state(runs_needed, balls_left, wickets_left, target, runs_last12=None, wkts_last12=0) -> dict:
    """SHAP value of each feature, biggest first. Positive pushes towards a chase win.

    For a logistic regression the SHAP value is exactly weight x (scaled value - average),
    and the scaler has already made every average 0. So no SHAP library is needed here,
    which keeps the app light (a test checks this against the real library).
    Values are in log-odds, the scale on which the model adds things up.
    They explain the main model only: in the last over, win_prob_state also blends in
    the ball-by-ball estimate from src/last_over.py, which has no features to rank.
    """
    _check_state(runs_needed, balls_left, wickets_left, target)
    row = state_to_features(runs_needed, balls_left, wickets_left, target, runs_last12, wkts_last12)
    scaler, logreg = load_bundle()["model"]
    pushes = logreg.coef_[0] * scaler.transform(row)[0]
    ranked = sorted(zip(FEATURES, pushes), key=lambda item: abs(item[1]), reverse=True)
    return {name: float(push) for name, push in ranked}


# --- Win-probability curves -----------------------------------------------------------

def build_curves(balls: pd.DataFrame) -> pd.DataFrame:
    """Win probability after every delivery of every clean chase in `balls`.

    `stage` is "start" (before the first ball), "live" or "end" (the result is known).
    Wides and no-balls are included: if they were skipped, their runs and stumpings
    would be credited to whoever faced the next ball.
    """
    df = build_chase_table(balls, every_delivery=True)
    if df.empty:
        return pd.DataFrame(columns=CURVE_COLUMNS)

    finished = (df["runs_needed"] <= 0) | (df["wickets_left"] <= 0) | (df["balls_left"] <= 0)
    df["stage"] = np.where(finished, "end", "live")
    # Once the chase is over the answer is the result itself, not a prediction.
    df["p_chase"] = np.where(finished, df["chase_won"], chase_probability(load_bundle(), df))

    # Scorecard notation: 18.3 = 3rd ball of the 19th over. A wide gets the number of
    # the ball that has to be bowled again.
    ball_in_over = df.groupby(["match_id", "over"])["is_legal"].cumsum() + (1 - df["is_legal"])
    df["ball"] = df["over"].astype(str) + "." + ball_in_over.astype(str)

    # One extra row per match for the moment before the first ball.
    start = df.groupby("match_id", as_index=False).first()
    start = start.assign(
        stage="start", ball="0.0", over=0, legal_balls=0, is_legal=0, delivery_idx=-1,
        batter=None, bowler=None, runs_total=0, is_wicket=0, runs_so_far=0, wkts_so_far=0,
        runs_needed=start["target"], balls_left=BALLS_PER_INNINGS, wickets_left=WICKETS_PER_INNINGS,
        crr=0.0, rrr=start["target"] * 6 / BALLS_PER_INNINGS,
        p_chase=[win_prob_state(t, BALLS_PER_INNINGS, WICKETS_PER_INNINGS, t) for t in start["target"]],
    )

    # A side can be all out with fewer than 10 wickets if a player is injured. Then no
    # finishing ball exists, so add a closing row with no batter or bowler to credit.
    last = df.groupby("match_id", as_index=False).last()
    unfinished = last[last["stage"] == "live"]
    closing = unfinished.assign(
        stage="end", batter=None, bowler=None, runs_total=0, is_wicket=0, is_legal=0,
        delivery_idx=unfinished["delivery_idx"] + 1, p_chase=unfinished["chase_won"].astype(float),
    )

    parts = [part for part in (start, df, closing) if not part.empty]
    curves = pd.concat(parts, ignore_index=True).sort_values(["match_id", "delivery_idx"])
    curves["wpa"] = curves.groupby("match_id")["p_chase"].diff().fillna(0.0)
    curves["over_ball"] = curves["legal_balls"] / 6
    return curves[CURVE_COLUMNS].reset_index(drop=True)


def all_curves() -> pd.DataFrame:
    saved = _artifact("all_curves")
    return build_curves(_balls()) if saved is None else saved


def match_curve(match_id) -> pd.DataFrame:
    """Win probability through one chase, from before the first ball to the result."""
    match_id = str(match_id)
    if _artifact("all_curves") is None:
        balls = _balls()
        curve = build_curves(balls[balls["match_id"] == match_id])
    else:
        curve = all_curves()
        curve = curve[curve["match_id"] == match_id]
    if curve.empty:
        raise ValueError(f"No full 20-over chase found for match {match_id}. "
                         "Rain-affected, tied and abandoned matches are not covered.")
    return curve.reset_index(drop=True)


# --- Turning points -------------------------------------------------------------------

def _what_happened(ball) -> str:
    runs = f"{ball.runs_total} run{'' if ball.runs_total == 1 else 's'}"
    if ball.is_wicket:
        text = "WICKET" if ball.runs_total == 0 else f"WICKET, {runs}"
    else:
        text = "dot ball" if ball.runs_total == 0 else runs
    return text if ball.is_legal else f"{text} (wide or no-ball)"


def rank_turning_points(curves: pd.DataFrame, per_match: int) -> pd.DataFrame:
    """The biggest swings of each match, largest first, with a sentence describing each."""
    played = curves.assign(p_before=curves["p_chase"] - curves["wpa"], swing=curves["wpa"].abs())
    played = played[played["batter"].notna()]   # start and closing rows are not real balls
    top = (
        played.sort_values("swing", ascending=False, kind="stable")
        .groupby("match_id").head(per_match).reset_index(drop=True)
    )
    top["event"] = [_what_happened(b) for b in top.itertuples()]
    top["description"] = [
        f"{b.ball}: {b.bowler} to {b.batter} — {b.event}, chase {b.p_before:.0%} → {b.p_chase:.0%}"
        for b in top.itertuples()
    ]
    return top


def turning_points(match_id, n=5) -> pd.DataFrame:
    """The n balls that moved this match the most."""
    return rank_turning_points(match_curve(match_id), n)


def top_turning_points(n=None, season=None, team=None) -> pd.DataFrame:
    """Biggest swings across all matches (at most 10 per match)."""
    table = _artifact("turning_points_all")
    if table is None:
        table = rank_turning_points(all_curves(), per_match=10)
    table = _filter(table, season, team)
    return table if n is None else table.head(n)


# --- Matches, grounds and players -----------------------------------------------------

def _filter(table, season, team):
    if season is not None:
        table = table[table["season"] == season]
    if team is not None:
        table = table[(table["team1"] == team) | (table["team2"] == team)]
    return table.reset_index(drop=True)


def build_match_index(balls) -> pd.DataFrame:
    """Clean matches, newest first, with a label for dropdowns."""
    matches = build_matches(balls)
    matches = matches[matches["is_clean"]].copy()
    matches["target"] = matches["first_innings_score"] + 1
    matches["label"] = (matches["date"] + " · " + matches["team1"] + " vs " + matches["team2"]
                        + " · " + matches["venue"])
    columns = ["match_id", "date", "season", "team1", "team2", "chasing_team", "target",
               "venue", "winner", "chase_won", "label"]
    return matches[columns].sort_values("date", ascending=False, kind="stable").reset_index(drop=True)


def list_matches(season=None, team=None) -> pd.DataFrame:
    table = _artifact("matches_index")
    return _filter(build_match_index(_balls()) if table is None else table, season, team)


def build_venue_stats(matches) -> pd.DataFrame:
    stats = (
        matches.assign(venue=matches["venue"].replace(VENUE_ALIASES))
        .groupby("venue")["chase_won"].agg(matches="size", chase_win_pct="mean").reset_index()
    )
    stats["chase_win_pct"] = (stats["chase_win_pct"] * 100).round(1)
    return stats.sort_values("chase_win_pct", ascending=False).reset_index(drop=True)


def venue_stats(min_matches=8) -> pd.DataFrame:
    """How often the chasing team wins at each ground."""
    stats = _artifact("venue_stats")
    if stats is None:
        stats = build_venue_stats(list_matches())
    return stats[stats["matches"] >= min_matches].reset_index(drop=True)


def build_player_impact(curves) -> dict:
    """Total WPA per player, in chases only (the model has no opinion on first innings).

    A batter gets the change on every ball they faced; a bowler gets the opposite.
    Run-outs go to the batter on strike because the data doesn't say who was out.
    """
    played = curves[curves["batter"].notna()]
    tables = {}
    for role, column, sign in [("batters", "batter", 1), ("bowlers", "bowler", -1)]:
        table = played.groupby(column).agg(
            matches=("match_id", "nunique"), balls=("is_legal", "sum"), total_wpa=("wpa", "sum"),
        ).reset_index(names="player")
        table["total_wpa"] *= sign
        table["wpa_per_100_balls"] = table["total_wpa"] / table["balls"].clip(lower=1) * 100
        table = table[table["balls"] >= MIN_PLAYER_BALLS]
        tables[role] = table.sort_values("total_wpa", ascending=False).reset_index(drop=True)
    return tables


def player_impact(top=20) -> dict:
    """{"batters": ..., "bowlers": ...}, ranked by total WPA. 1.0 = worth one whole match."""
    tables = {role: _artifact(f"player_impact_{role}") for role in ("batters", "bowlers")}
    if any(table is None for table in tables.values()):
        tables = build_player_impact(all_curves())
    return {role: table.head(top).reset_index(drop=True) for role, table in tables.items()}
