# app/ui/data.py
# Loads everything the pages show. Streamlit reruns the whole page on every click, so each
# loader is cached: the file is read once and kept in memory.
import json

import pandas as pd
import streamlit as st

from src import innings, predict
from src.paths import PROCESSED_DIR, REPORTS_DIR


@st.cache_resource(show_spinner=False)
def load_model():
    return predict.load_bundle()


@st.cache_data(show_spinner=False)
def load_metrics():
    return json.loads((REPORTS_DIR / "metrics.json").read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def load_matches():
    return predict.list_matches()


@st.cache_data(show_spinner=False)
def load_curve(match_id):
    return predict.match_curve(match_id)


@st.cache_data(show_spinner=False)
def load_turning_points(match_id, n):
    return predict.turning_points(match_id, n)


@st.cache_data(show_spinner=False)
def load_test_predictions():
    return pd.read_parquet(PROCESSED_DIR / "test_predictions.parquet", columns=["p_chase", "chase_won"])


@st.cache_data(show_spinner=False)
def load_worm(match_id):
    """Cumulative runs at the end of each over, for both innings."""
    balls = pd.read_parquet(PROCESSED_DIR / "balls.parquet", filters=[("match_id", "==", match_id)],
                            columns=["innings", "batting_team", "over", "runs_total"])
    worm = balls.groupby(["innings", "batting_team", "over"], as_index=False)["runs_total"].sum()
    worm["runs"] = worm.groupby("innings")["runs_total"].cumsum()
    worm["overs_bowled"] = worm["over"] + 1
    return worm


@st.cache_data(show_spinner=False)
def load_first_innings(match_id):
    """The team that batted first, and every ball of their innings (for the replay animation)."""
    balls = pd.read_parquet(PROCESSED_DIR / "balls.parquet", filters=[("match_id", "==", match_id)],
                            columns=["innings", "batting_team", "over", "is_legal", "batter", "bowler", "runs_total", "is_wicket"])
    team = balls.loc[balls["innings"] == 1, "batting_team"].iloc[0]
    return team, innings.first_innings_rows(balls)


def season_team_filters(columns=None):
    """Two dropdowns side by side. Returns None for "all", which predict.py understands."""
    matches = load_matches()
    seasons = matches["season"].drop_duplicates().tolist()      # already newest first
    teams = sorted(set(matches["team1"]) | set(matches["team2"]))
    left, right = columns or st.columns(2)
    season = left.selectbox("Season", ["All seasons"] + seasons, key="filter_season")
    team = right.selectbox("Team", ["All teams"] + teams, key="filter_team")
    return (None if season == "All seasons" else season), (None if team == "All teams" else team)


def _reset_filters():
    st.session_state["filter_season"] = "All seasons"
    st.session_state["filter_team"] = "All teams"


def nothing_found(message):
    """A friendly message for when the filters leave nothing to show, with a way out."""
    st.info(message)
    st.button("Reset filters", icon=":material/restart_alt:", on_click=_reset_filters)
