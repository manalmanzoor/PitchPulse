# src/what_if.py
# Helpers for the What-If page: reading a typed situation, and trying out what happens next.
# Kept out of the page itself so they can be tested without opening the app.
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.predict import explain_state, win_prob_state

# "35 off 18", "35 runs from 18 balls", "35 needed off 3 overs"
RUNS_AND_BALLS = re.compile(
    r"(\d+)\s*(?:more\s+)?(?:runs?\s*)?(?:needed\s*|required\s*|to win\s*)?(?:off|from|in)\s*(?:the\s+last\s+)?"
    r"(\d+)(?:\.([0-5]))?\s*(overs?)?", re.I)
WICKETS_LOST = re.compile(r"(\d+)\s*(?:wickets?|wkts?)?\s*(?:down|lost|gone)", re.I)
WICKETS_LEFT = re.compile(r"(\d+)\s*(?:wickets?|wkts?)", re.I)   # "4 wickets left", "4 wkts in hand"
TARGET = re.compile(r"(?:target(?:\s+(?:is|of))?|chasing)\s*:?\s*(\d+)", re.I)


def parse_situation(text: str) -> dict:
    """Read "need 35 off 18, 4 wickets left". Returns only the parts it could find."""
    found = {}
    if match := RUNS_AND_BALLS.search(text):
        runs, number, extra_balls, overs = match.groups()
        found["runs_needed"] = int(runs)
        found["balls_left"] = int(number) * 6 + int(extra_balls or 0) if overs else int(number)
    if match := WICKETS_LOST.search(text):          # checked first: "6 wickets down" = 4 left
        found["wickets_left"] = 10 - int(match.group(1))
    elif match := WICKETS_LEFT.search(text):
        found["wickets_left"] = int(match.group(1))
    if match := TARGET.search(text):
        found["target"] = int(match.group(1))
    return found


def _chance_after(runs_needed, balls_left, wickets_left, target, **recent) -> float:
    """Like win_prob_state, but also answers when the match is already over."""
    if runs_needed <= 0:
        return 1.0
    if balls_left <= 0 or wickets_left <= 0:
        return 0.0
    return win_prob_state(runs_needed, balls_left, wickets_left, target, **recent)


def next_events(runs_needed, balls_left, wickets_left, target) -> dict:
    """Win chance now, if a wicket falls next ball, and if the next over goes for 12."""
    return {
        "Right now": win_prob_state(runs_needed, balls_left, wickets_left, target),
        "A wicket falls next ball": _chance_after(
            runs_needed, balls_left - 1, wickets_left - 1, target, wkts_last12=1),
        "Next over goes for 12": _chance_after(runs_needed - 12, balls_left - 6, wickets_left, target),
    }


# Features that say the same thing in different ways are easier to understand as one bar.
# SHAP values can simply be added together, so grouping them is still exact.
FEATURE_GROUPS = {
    "Runs needed": ["runs_needed"],
    "Balls left": ["balls_left"],
    "Wickets left": ["wickets_left"],
    "Run rates (current vs required)": ["crr", "rrr", "rr_gap"],
    "Size of the target": ["target"],
    "Recent form and phase": ["runs_last12", "wkts_last12", "phase"],
}


def explain_in_groups(runs_needed, balls_left, wickets_left, target) -> dict:
    """Push of each group on the prediction, biggest first. Positive helps the chase."""
    pushes = explain_state(runs_needed, balls_left, wickets_left, target)
    grouped = {name: sum(pushes[f] for f in features) for name, features in FEATURE_GROUPS.items()}
    return dict(sorted(grouped.items(), key=lambda item: abs(item[1]), reverse=True))
