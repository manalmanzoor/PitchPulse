import pytest

from src.predict import explain_state
from src.what_if import explain_in_groups, next_events, parse_situation


@pytest.mark.parametrize("text, expected", [
    ("need 35 off 18, 4 wickets left", {"runs_needed": 35, "balls_left": 18, "wickets_left": 4}),
    ("35 runs from 18 balls with 4 wkts in hand", {"runs_needed": 35, "balls_left": 18, "wickets_left": 4}),
    ("Need 50 runs off 5 overs, 6 wickets down", {"runs_needed": 50, "balls_left": 30, "wickets_left": 4}),
    ("60 needed off 4.3 overs, 3 down", {"runs_needed": 60, "balls_left": 27, "wickets_left": 7}),
    ("chasing 180, 12 off the last 6", {"runs_needed": 12, "balls_left": 6, "target": 180}),
    ("1 wicket left", {"wickets_left": 1}),
    ("hello", {}),
])
def test_parse_situation(text, expected):
    assert parse_situation(text) == expected


def test_next_events_handles_a_finished_match():
    events = next_events(10, 6, 1, 170)
    assert events["A wicket falls next ball"] == 0   # last wicket: all out
    assert events["Next over goes for 12"] == 1      # only 10 were needed
    assert next_events(20, 6, 5, 170)["Next over goes for 12"] == 0   # out of balls


def test_wicket_hurts():
    events = next_events(35, 18, 4, 170)
    assert events["A wicket falls next ball"] < events["Right now"]


def test_grouping_keeps_the_total():
    state = (35, 18, 4, 170)
    assert sum(explain_in_groups(*state).values()) == pytest.approx(sum(explain_state(*state).values()))
