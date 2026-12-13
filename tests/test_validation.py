import random

import pandas as pd
import pytest

from src import validation
from src.paths import PROCESSED_DIR
from src.predict import win_prob_state
from src.validation import RARE, validate_state
from src.what_if import next_ball

GOOD = {"target": 170, "runs_needed": 35, "balls_left": 18, "wickets_left": 4}


def check(**changes):
    return validate_state(**{**GOOD, **changes})


def test_a_normal_situation_is_fine():
    assert check() == (True, {}, [])


@pytest.mark.parametrize("field", list(GOOD))
@pytest.mark.parametrize("value", [None, "", "12", 2.5, True, float("nan"), float("inf")])
def test_missing_or_not_whole(field, value):
    ok, errors, _ = check(**{field: value})
    assert not ok and "whole number" in errors[field]


@pytest.mark.parametrize("field, value, words", [
    ("target", 0, "between 1 and 300"), ("target", 301, "between 1 and 300"), ("target", -5, "between"),
    ("runs_needed", 0, "already won"), ("runs_needed", -3, "already won"),
    ("runs_needed", 171, "more than the target"),
    ("balls_left", 0, "No balls left"), ("balls_left", -1, "between 1 and 120"), ("balls_left", 121, "between"),
    ("balls_left", 120, "must equal the target"),
    ("wickets_left", 0, "All out"), ("wickets_left", -1, "between 1 and 10"), ("wickets_left", 11, "between"),
])
def test_impossible_situations(field, value, words):
    ok, errors, warnings = check(**{field: value})
    assert not ok and not warnings
    assert words in " ".join(errors.values())


def test_every_wrong_field_gets_its_own_message():
    assert set(validate_state(0, 0, 0, 0)[1]) == set(GOOD)


def test_edges_that_are_allowed():
    assert check(runs_needed=170, balls_left=120, wickets_left=10)[0]
    assert check(runs_needed=1, balls_left=1, wickets_left=1)[0]
    assert check(runs_needed=35.0)[0]


@pytest.mark.parametrize("changes, warning", [
    ({"runs_needed": 37, "balls_left": 6}, "more than a six every ball"),
    ({"runs_needed": 16, "balls_left": 6}, "Very steep"),
    ({"target": 280, "runs_needed": 100, "balls_left": 50}, RARE),
    ({"target": 40, "runs_needed": 20, "balls_left": 60}, RARE),
    ({"runs_needed": 165, "balls_left": 114, "wickets_left": 1}, RARE),     # 9 down in the first over
])
def test_warnings(changes, warning):
    ok, errors, warnings = check(**changes)
    assert ok and not errors and any(warning in w for w in warnings)


def test_steep_starts_above_15_an_over():
    assert not check(runs_needed=15, balls_left=6)[2]


def test_limits_match_the_training_data():
    table = pd.read_parquet(PROCESSED_DIR / "chase_features.parquet")
    over = (table["legal_balls"] - 1) // 6
    runs = table.groupby(over)["runs_so_far"]
    assert (table["target"].min(), table["target"].max()) == validation.DATA_TARGETS
    assert runs.max().cummax().tolist() == validation.MOST_RUNS
    assert runs.min()[::-1].cummin()[::-1].tolist() == validation.FEWEST_RUNS
    assert table.groupby(over)["wkts_so_far"].max().cummax().tolist() == validation.MOST_WICKETS


def test_whatever_passes_can_be_predicted():
    """Random inputs: either a clear error, or a real probability. Never a crash."""
    rng, passed = random.Random(1), 0
    for _ in range(1500):
        target = rng.randint(-5, 310)
        state = (target, rng.randint(-5, max(target, 0) + 5), rng.randint(-2, 122), rng.randint(-1, 11))
        ok, errors, _ = validate_state(*state)
        assert ok != bool(errors)
        if ok:
            passed += 1
            args = (*state[1:], state[0])
            chances = [win_prob_state(*args), *next_ball(*args).values()]
            assert all(0 <= p <= 1 for p in chances)
    assert passed > 300
