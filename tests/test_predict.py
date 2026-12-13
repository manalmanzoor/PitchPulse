# Common-sense checks on the app model: whatever it learned, it must respect cricket logic.
import numpy as np
import pytest

from src.evaluate import SANITY_CASES, chance, load_model, runs_curve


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
