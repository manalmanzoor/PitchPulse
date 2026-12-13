# Two things are checked here: that the app model respects cricket logic, and that the
# functions in src/predict.py return what the app expects.
import numpy as np
import pandas as pd
import pytest
import shap

from src import predict
from src.evaluate import SANITY_CASES, chance, load_model, runs_curve
from src.features import FEATURES, state_to_features
from src.last_over import chance_by_outcomes
from src.paths import PROCESSED_DIR


@pytest.fixture(scope="module")
def model():
    return load_model("win_model")


@pytest.mark.parametrize("text, state, low, high", SANITY_CASES, ids=[c[0] for c in SANITY_CASES])
def test_sanity_cases(model, text, state, low, high):
    assert low <= chance(model, *state) <= high


@pytest.mark.parametrize("balls_left", [6, 30, 60, 100])
@pytest.mark.parametrize("wickets_left", [2, 5, 9])
def test_needing_more_runs_never_helps(model, balls_left, wickets_left):
    assert (np.diff(runs_curve(model, balls_left, wickets_left)) <= 1e-9).all()


def test_more_wickets_left_never_hurts(model):
    chances = [chance(model, 60, 40, wickets, 170) for wickets in range(1, 11)]
    assert (np.diff(chances) >= -1e-9).all()


def test_more_balls_left_never_hurts(model):
    # Also covers the change-over from the main model to the last-over estimate.
    for runs, wickets in [(4, 3), (9, 3), (20, 5)]:
        chances = [chance(model, runs, balls, wickets, 170) for balls in range(1, 20)]
        assert (np.diff(chances) >= -1e-9).all()


def test_last_ball_is_worked_out_from_real_outcomes():
    # Half the balls are dots, a quarter go for four, a quarter are wickets.
    outcomes = ((1, 0, 0, 0.5), (1, 0, 4, 0.25), (1, 1, 0, 0.25))
    assert chance_by_outcomes(4, 1, 5, outcomes) == pytest.approx(0.25)
    # Two balls: hit now (0.25), or survive a dot and hit next (0.5 x 0.25), or lose a
    # wicket and hit next (0.25 x 0.25) - which is impossible with only one wicket left.
    assert chance_by_outcomes(4, 2, 5, outcomes) == pytest.approx(0.4375)
    assert chance_by_outcomes(4, 2, 1, outcomes) == pytest.approx(0.375)


def test_four_off_the_last_ball_is_possible(model):
    assert 0.1 < chance(model, 4, 1, 4, 170) < 0.4


# --- The prediction functions ---------------------------------------------------------

@pytest.fixture(scope="module")
def match_id():
    return predict.list_matches()["match_id"].iloc[0]


def test_win_prob_state_is_a_probability():
    p = predict.win_prob_state(35, 18, 4, 170)
    assert isinstance(p, float) and 0 <= p <= 1


@pytest.mark.parametrize("state", [
    (35, 0, 4, 170), (35, 121, 4, 170),     # balls left
    (35, 18, 0, 170), (35, 18, 11, 170),    # wickets left
    (0, 18, 4, 170),                        # runs needed
    (171, 18, 4, 170),                      # needs more than the target
])
def test_impossible_states_are_rejected(state):
    with pytest.raises(ValueError):
        predict.win_prob_state(*state)


def test_explain_state_matches_the_shap_library(model):
    chase = pd.read_parquet(PROCESSED_DIR / "chase_features.parquet")
    state = (35, 18, 4, 170)
    ours = predict.explain_state(*state)
    # By default the library samples the background; use every row to compare exactly.
    scaler, logreg = model["model"]
    background = shap.maskers.Independent(scaler.transform(chase[FEATURES]), max_samples=len(chase))
    library = shap.LinearExplainer(logreg, background)(scaler.transform(state_to_features(*state))).values[0]
    assert [ours[f] for f in FEATURES] == pytest.approx(library.tolist(), abs=1e-6)
    assert list(ours.values()) == sorted(ours.values(), key=abs, reverse=True)


def test_match_curve_starts_and_ends_correctly(match_id):
    curve = predict.match_curve(match_id)
    first, last = curve.iloc[0], curve.iloc[-1]
    target = first["target"]
    assert first["stage"] == "start" and first["legal_balls"] == 0
    assert first["p_chase"] == pytest.approx(predict.win_prob_state(target, 120, 10, target))
    assert last["stage"] == "end"
    assert last["p_chase"] == float(last["winner"] == last["batting_team"])


def test_every_curve_is_complete():
    curves = predict.all_curves()
    by_match = curves.groupby("match_id")
    assert curves["p_chase"].between(0, 1).all()
    assert (by_match["stage"].agg(lambda s: (s == "start").sum()) == 1).all()
    assert (by_match["stage"].agg(lambda s: (s == "end").sum()) == 1).all()
    assert (by_match["stage"].last() == "end").all()
    # All the ball-by-ball changes must add up to the journey from start to result.
    journey = by_match["p_chase"].last() - by_match["p_chase"].first()
    assert by_match["wpa"].sum().tolist() == pytest.approx(journey.tolist())


def test_saved_curves_match_a_fresh_calculation(match_id):
    # Fails if the model or data changed and build_artifacts.py was not run again.
    balls = pd.read_parquet(PROCESSED_DIR / "balls.parquet")
    fresh = predict.build_curves(balls[balls["match_id"] == match_id])
    assert predict.match_curve(match_id)["p_chase"].tolist() == pytest.approx(fresh["p_chase"].tolist())


def test_unknown_match_is_rejected():
    with pytest.raises(ValueError):
        predict.match_curve("not-a-match")


def test_turning_points(match_id):
    top = predict.turning_points(match_id, n=4)
    assert len(top) == 4
    assert top["swing"].is_monotonic_decreasing
    assert "→" in top["description"].iloc[0]


def test_list_matches_filters():
    table = predict.list_matches(season="2026", team="Lahore Qalandars")
    assert len(table) > 0 and (table["season"] == "2026").all()
    assert ((table["team1"] == "Lahore Qalandars") | (table["team2"] == "Lahore Qalandars")).all()


def test_venue_stats_and_player_impact():
    venues = predict.venue_stats(min_matches=8)
    assert (venues["matches"] >= 8).all() and venues["chase_win_pct"].between(0, 100).all()
    assert "National Stadium, Karachi" not in set(venues["venue"])   # merged with its new name
    impact = predict.player_impact(top=5)
    assert len(impact["batters"]) == len(impact["bowlers"]) == 5
    assert (impact["batters"]["balls"] >= predict.MIN_PLAYER_BALLS).all()
