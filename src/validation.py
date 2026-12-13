# src/validation.py
# One place that decides whether a chase situation makes sense, and explains the problem
# in plain words when it doesn't. It knows nothing about Streamlit, so it is easy to test.
#
#   errors   = the situation is impossible or already over. No prediction is shown.
#   warnings = it is possible, but the answer should be taken with care.

MAX_TARGET = 300
MAX_BALLS = 120
MAX_WICKETS = 10

STEEP_RATE = 15            # runs per over
DATA_TARGETS = (60, 264)   # smallest and largest target among the 339 chases the model learned from

# The most and fewest runs, and the most wickets lost, seen in each over (1 to 20) of those
# chases. Anything beyond these is new to the model. tests/test_validation.py checks them
# against the data, so they can't go out of date unnoticed.
MOST_RUNS = [21, 37, 50, 64, 75, 97, 104, 118, 128, 137, 146, 151, 161, 168, 188, 202, 217, 235, 240, 247]
FEWEST_RUNS = [0, 0, 2, 3, 8, 9, 19, 23, 25, 33, 36, 47, 48, 51, 52, 53, 56, 94, 103, 107]
MOST_WICKETS = [2, 2, 4, 4, 5, 6, 6, 7, 8, 8, 8, 9, 9, 9, 9, 9, 9, 9, 9, 9]

RARE = ("This situation is rarer than anything in the training data, "
        "so treat the % as a rough guide.")


def _is_whole(value) -> bool:
    """True for 12 and 12.0. False for 12.5, text, None, True, "not a number" and infinity."""
    if value is None or isinstance(value, (bool, str)):
        return False
    try:
        return int(value) == value
    except (TypeError, ValueError, OverflowError):
        return False


def validate_state(target, runs_needed, balls_left, wickets_left):
    """Check one situation. Returns (ok, errors, warnings).

    `errors` is a dictionary {field name: message}, so a page can show each message next to
    the right box. `warnings` is a list of sentences.
    """
    values = {"target": target, "runs_needed": runs_needed,
              "balls_left": balls_left, "wickets_left": wickets_left}
    names = {"target": "Target", "runs_needed": "Runs needed",
             "balls_left": "Balls left", "wickets_left": "Wickets left"}
    errors = {field: f"{names[field]} must be a whole number."
              for field, value in values.items() if not _is_whole(value)}

    # Each number on its own.
    if "target" not in errors and not 1 <= target <= MAX_TARGET:
        errors["target"] = f"Target must be between 1 and {MAX_TARGET}."
    if "runs_needed" not in errors and runs_needed <= 0:
        errors["runs_needed"] = "The chasing team has already won."
    if "balls_left" not in errors:
        if balls_left == 0:
            errors["balls_left"] = "No balls left — the match is over."
        elif not 1 <= balls_left <= MAX_BALLS:
            errors["balls_left"] = f"Balls left must be between 1 and {MAX_BALLS}."
    if "wickets_left" not in errors:
        if wickets_left == 0:
            errors["wickets_left"] = "All out — the match is over."
        elif not 1 <= wickets_left <= MAX_WICKETS:
            errors["wickets_left"] = f"Wickets left must be between 1 and {MAX_WICKETS}."

    # Numbers that contradict each other.
    if "target" not in errors and "runs_needed" not in errors:
        if runs_needed > target:
            errors["runs_needed"] = f"Runs needed can't be more than the target ({int(target)})."
        elif balls_left == MAX_BALLS and runs_needed != target:
            errors["runs_needed"] = (f"With all {MAX_BALLS} balls left nothing has been scored yet, "
                                     f"so runs needed must equal the target ({int(target)}).")
    if errors:
        return False, errors, []

    warnings = []
    if runs_needed > 6 * balls_left:
        warnings.append("Needs more than a six every ball — almost impossible without extras.")
    elif runs_needed * 6 / balls_left > STEEP_RATE:
        warnings.append("Very steep chase.")
    if _is_rare(int(target), int(runs_needed), int(balls_left), int(wickets_left)):
        warnings.append(RARE)
    return True, {}, warnings


def _is_rare(target, runs_needed, balls_left, wickets_left) -> bool:
    if not DATA_TARGETS[0] <= target <= DATA_TARGETS[1]:
        return True
    scored, lost, used = target - runs_needed, MAX_WICKETS - wickets_left, MAX_BALLS - balls_left
    if used == 0:
        return lost > 0
    over = (used - 1) // 6          # 0 = first over
    return not FEWEST_RUNS[over] <= scored <= MOST_RUNS[over] or lost > MOST_WICKETS[over]
