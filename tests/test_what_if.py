import pytest

from src.predict import explain_state
from src.what_if import (
    explain_in_groups, next_ball, next_events, parse_situation, read_situation, reasons_in_words,
)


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


NOW = {"target": 170, "runs_needed": 35, "balls_left": 18, "wickets_left": 4}


@pytest.mark.parametrize("text, expected", [
    ("need 12 off 6", {**NOW, "runs_needed": 12, "balls_left": 6}),           # the rest stays
    ("need 200 off 100", {**NOW, "runs_needed": 200, "balls_left": 100, "target": 200}),
    ("180 off 120, 10 wickets left", {"target": 180, "runs_needed": 180, "balls_left": 120, "wickets_left": 10}),
    ("60 off 4.3 overs", {**NOW, "runs_needed": 60, "balls_left": 27}),
])
def test_read_situation(text, expected):
    assert read_situation(text, NOW) == (expected, None)


@pytest.mark.parametrize("text, words", [
    ("", "couldn't read"), ("who wins?", "couldn't read"), ("-5 off 6", "couldn't read"),
    ("12.5 off 6", "couldn't read"), ("0 off 6", "already won"), ("5 off 0", "No balls left"),
    ("35 off 18, 10 down", "All out"), ("500 off 60", "between 1 and 300"),
    ("35 off 18, 12 down", "between 1 and 10"),
])
def test_read_situation_explains_problems(text, words):
    state, problem = read_situation(text, NOW)
    assert state is None and words in problem


@pytest.mark.parametrize("state", [(35, 18, 4, 170), (12, 6, 3, 170), (40, 48, 8, 160), (180, 120, 10, 180)])
def test_next_ball_is_in_a_sensible_order(state):
    after = next_ball(*state)
    assert after["Wicket"] < after["Dot ball"] < after["Single"] < after["Four"] < after["Six"]


def test_next_ball_at_the_very_end():
    assert next_ball(4, 1, 1, 170) == {"Dot ball": 0, "Single": 0, "Four": 1, "Six": 1, "Wicket": 0}


def test_three_reasons_in_words():
    state = (180, 120, 10, 180)       # nothing bowled yet: there is no run rate so far
    reasons = reasons_in_words(explain_in_groups(*state), *state)
    assert len(reasons) == 3 and reasons[0] == ("Runs needed", False, "180 still to get")
