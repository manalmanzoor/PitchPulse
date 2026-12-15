# src/chat/tools.py
# The questions the chat assistant can ask our data and our model. Plain Python: no LLM here,
# so every answer can be tested.
#
# Every tool returns a small dictionary:
#   summary       the key numbers
#   table         at most 15 rows (only some tools)
#   filters_used  what was counted, so the answer can say so
#   sample_size   how many matches stand behind the numbers
#   chart         optional, for the page to draw (the LLM never sees it)
# When something is wrong it returns {"error": ..., "suggestions": [...]} instead of crashing.
import json
import re
from functools import lru_cache, wraps

import numpy as np
import pandas as pd

from src import predict
from src.chat import names
from src.features import FEATURES, add_rates_and_phase
from src.last_over import LAST_OVER, chase_probability
from src.paths import PROCESSED_DIR, REPORTS_DIR, ROOT
from src.validation import MAX_BALLS, validate_state
from src.what_if import FEATURE_GROUPS, explain_in_groups, next_ball, reasons_in_words

MAX_ROWS = 15
SMALL_SAMPLE = 5
DEFAULT_TARGET = 170          # the same starting value as the What-If page
PHASES = ("powerplay", "middle", "death")
CLEAN = "full 20-over chases only (no rain-affected, tied or abandoned matches)"
EVERY = "all matches with ball-by-ball data"


# --- Plumbing ---------------------------------------------------------------------------

class ToolError(Exception):
    """A problem the user can fix, explained in plain English."""

    def __init__(self, message, suggestions=()):
        super().__init__(message)
        self.suggestions = list(suggestions)


def _plain(value):
    """Turn pandas and numpy values into ordinary Python ones, so json.dumps always works."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return round(value, 2) if np.isfinite(value) else None
    return value


def tool(function):
    """Wrap a tool: problems become an error message, results become plain data."""
    @wraps(function)
    def wrapper(*args, **kwargs):
        try:
            result = function(*args, **kwargs)
        except ToolError as problem:
            return {"error": str(problem), "suggestions": problem.suggestions}
        # Not for a single match that was asked for by its id: there one match is the answer.
        if result["sample_size"] < SMALL_SAMPLE and "match_id" not in result["filters_used"]:
            result["warning"] = "small sample"
        return _plain(result)
    return wrapper


def _rows(table) -> list:
    return table.head(MAX_ROWS).to_dict("records")


def _pct(part, whole):
    return round(100 * part / whole, 1) if whole else None


# --- Loading ----------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _balls() -> pd.DataFrame:
    balls = pd.read_parquet(PROCESSED_DIR / "chat_balls.parquet")
    return balls.assign(venue=balls["venue"].replace(predict.VENUE_ALIASES))


@lru_cache(maxsize=1)
def _matches() -> pd.DataFrame:
    """Clean matches, newest first, with the result in words and how close it was."""
    m = predict.list_matches()
    m = m.assign(venue=m["venue"].replace(predict.VENUE_ALIASES),
                 defending_team=m["team1"].where(m["team1"] != m["chasing_team"], m["team2"]))
    end = predict.all_curves().groupby("match_id").last()[["runs_so_far", "wkts_so_far", "balls_left"]]
    m = m.join(end, on="match_id")
    m["runs_short"] = m["target"] - 1 - m["runs_so_far"]

    def count(number, word):
        return f"{number} {word}{'' if number == 1 else 's'}"

    m["result"] = [
        f"{r.winner} won by {count(10 - r.wkts_so_far, 'wicket')} with {count(r.balls_left, 'ball')} left"
        if r.chase_won else f"{r.winner} won by {count(r.runs_short, 'run')}"
        for r in m.itertuples()
    ]
    m["close"] = np.where(m["chase_won"] == 1, m["balls_left"] <= 6, m["runs_short"] <= 10)
    return m


# --- Checking what was asked for ----------------------------------------------------------

def _name(kind, text):
    """The name used in the data, or a ToolError with suggestions. None means "no filter"."""
    if text is None or not str(text).strip():
        return None
    found = getattr(names, f"match_{kind}")(text)
    if found["match"] is None:
        label = "ground" if kind == "venue" else kind
        hint = " Did you mean one of these?" if found["suggestions"] else ""
        raise ToolError(f"No single {label} in the PSL data matches '{text}'.{hint}", found["suggestions"])
    return found["match"]


def _required(kind, text):
    name = _name(kind, text)
    if name is None:
        raise ToolError(f"Please give a {kind} name.")
    return name


def _one_of(value, allowed, label):
    if value is None:
        return None
    if str(value).lower() not in allowed:
        raise ToolError(f"{label} must be one of: {', '.join(allowed)}.", allowed)
    return str(value).lower()


def _whole(value, low, high, label):
    """A whole number between low and high. None stays None."""
    if value is None:
        return None
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not is_number or not low <= value <= high or value != int(value):
        raise ToolError(f"{label} must be a whole number from {low} to {high}.")
    return int(value)


def _in_seasons(table, season_from, season_to, used):
    """Keep the seasons asked for and note them in `used` (the filters_used dictionary)."""
    order = names.all_names("season")
    first, last = _name("season", season_from) or order[0], _name("season", season_to) or order[-1]
    if order.index(first) > order.index(last):
        raise ToolError(f"The first season ({first}) is later than the last one ({last}).")
    used["seasons"] = first if first == last else f"{first} to {last}"
    return table[table["season"].isin(order[order.index(first):order.index(last) + 1])]


def _need_data(table, what="matches"):
    if table.empty:
        raise ToolError(f"No {what} in the data fit these filters. Try fewer filters or other seasons.")
    return table


# --- Ask the data: teams and matches --------------------------------------------------------

@tool
def data_coverage():
    """What the data covers."""
    balls = _balls()
    matches = balls["match_id"].nunique()
    return {
        "summary": {
            "seasons": names.all_names("season"), "first_match": balls["date"].min(),
            "last_match": balls["date"].max(), "matches_with_ball_data": matches,
            "full_chases_used_for_chase_stats": len(_matches()), "players": len(names.all_names("player")),
            "teams": names.all_names("team"), "grounds": names.all_names("venue"),
            "season_note": "Seasons are named as Cricsheet does: 2023/24 is the PSL played in early 2024.",
        },
        "filters_used": {"matches": EVERY}, "sample_size": matches,
    }


@tool
def chase_stats(venue=None, team=None, season_from=None, season_to=None, min_target=None, max_target=None):
    """How often chases are won. `team` is the chasing side."""
    venue, team = _name("venue", venue), _name("team", team)
    low, high = _whole(min_target, 1, 300, "min_target"), _whole(max_target, 1, 300, "max_target")
    used = {"matches": CLEAN, "ground": venue or "all", "chasing_team": team or "any"}
    m = _in_seasons(_matches(), season_from, season_to, used)
    if venue:
        m = m[m["venue"] == venue]
    if team:
        m = m[m["chasing_team"] == team]
    if low is not None:
        m, used["min_target"] = m[m["target"] >= low], low
    if high is not None:
        m, used["max_target"] = m[m["target"] <= high], high
    _need_data(m, "chases")

    result = {
        "summary": {"matches": len(m), "chases_won": m["chase_won"].sum(),
                    "chase_win_pct": _pct(m["chase_won"].sum(), len(m)), "average_target": m["target"].mean()},
        "filters_used": used, "sample_size": len(m),
    }
    # Break the answer down by whatever was left open: ground first, otherwise team.
    by = "venue" if not venue else "chasing_team" if not team else None
    if by:
        split = m.groupby(by)["chase_won"].agg(matches="size", chases_won="sum").reset_index()
        split["chase_win_pct"] = (100 * split["chases_won"] / split["matches"]).round(1)
        split = split.sort_values(["chase_win_pct", "matches"], ascending=False)
        result["table"] = _rows(split)
        result["chart"] = {"type": "bar", "x": "chase_win_pct", "y": by, "title": "Chases won (%)",
                           "data": _rows(split)}
    return result


def _won(table, team):
    wins = (table["winner"] == team).sum()
    return {"matches": len(table), "wins": wins, "losses": len(table) - wins, "win_pct": _pct(wins, len(table))}


@tool
def team_record(team, season_from=None, season_to=None):
    """Wins and losses of one team, split into chasing and defending."""
    team = _required("team", team)
    used = {"matches": CLEAN, "team": team}
    m = _in_seasons(_matches(), season_from, season_to, used)
    m = _need_data(m[(m["team1"] == team) | (m["team2"] == team)])
    seasons = [{"season": s, **_won(m[m["season"] == s], team)}
               for s in names.all_names("season") if (m["season"] == s).any()]
    return {
        "summary": {"overall": _won(m, team), "chasing": _won(m[m["chasing_team"] == team], team),
                    "defending": _won(m[m["defending_team"] == team], team)},
        "table": seasons[-MAX_ROWS:], "filters_used": used, "sample_size": len(m),
    }


@tool
def head_to_head(team_a, team_b, season_from=None, season_to=None):
    """Two teams against each other."""
    a, b = _required("team", team_a), _required("team", team_b)
    if a == b:
        raise ToolError(f"Both names mean {a}. Please give two different teams.")
    used = {"matches": CLEAN, "teams": f"{a} v {b}"}
    m = _in_seasons(_matches(), season_from, season_to, used)
    m = _need_data(m[m["team1"].isin([a, b]) & m["team2"].isin([a, b])])
    won_chasing = m.loc[m["chase_won"] == 1, "winner"]
    return {
        "summary": {"matches": len(m),
                    **{f"{t} wins": (m["winner"] == t).sum() for t in (a, b)},
                    **{f"{t} wins when chasing": (won_chasing == t).sum() for t in (a, b)},
                    "latest_match": f"{m.iloc[0]['date']}: {m.iloc[0]['result']}"},
        "filters_used": used, "sample_size": len(m),
    }


@tool
def find_matches(team=None, opponent=None, season=None, venue=None, close_finish_only=False):
    """A list of matches, newest first, with the match_id other tools need."""
    team, opponent, venue = _name("team", team), _name("team", opponent), _name("venue", venue)
    season = _name("season", season)
    used = {"matches": CLEAN, "teams": " v ".join(t for t in (team, opponent) if t) or "any",
            "season": season or "all", "ground": venue or "all"}
    m = _matches()
    for side in (team, opponent):
        if side:
            m = m[(m["team1"] == side) | (m["team2"] == side)]
    if season:
        m = m[m["season"] == season]
    if venue:
        m = m[m["venue"] == venue]
    if close_finish_only:
        m = m[m["close"]]
        used["close_finish"] = "won by 10 runs or fewer, or with 6 balls or fewer left"
    _need_data(m)
    columns = ["match_id", "date", "team1", "team2", "venue", "target", "result"]
    return {"summary": {"matches_found": len(m), "matches_shown": min(len(m), MAX_ROWS)},
            "table": _rows(m[columns]), "filters_used": used, "sample_size": len(m)}


def _one_match(match_id):
    m = _matches()
    m = m[m["match_id"] == str(match_id).strip()]
    if m.empty:
        raise ToolError(f"No full 20-over chase has the match_id '{match_id}'. Use find_matches to look it up.")
    return m.iloc[0]


def _turning_points(match_id, n) -> list:
    points = predict.turning_points(match_id, n)
    return [{"over": p.ball, "what": p.event, "batter": p.batter, "bowler": p.bowler,
             "chase_win_pct_before": round(p.p_before * 100), "chase_win_pct_after": round(p.p_chase * 100)}
            for p in points.itertuples()]


def _match_facts(m) -> dict:
    return {"date": m["date"], "ground": m["venue"], "chasing_team": m["chasing_team"],
            "defending_team": m["defending_team"], "target": m["target"], "result": m["result"]}


@tool
def match_summary(match_id):
    """One match: teams, target, result and the balls that mattered most (biggest first)."""
    m = _one_match(match_id)
    return {"summary": _match_facts(m), "table": _turning_points(m["match_id"], 3),
            "filters_used": {"match_id": m["match_id"], "table": "biggest swings, largest first"},
            "sample_size": 1}


# --- Ask the data: batting and bowling --------------------------------------------------------

def _phase(table, phase, used):
    phase = _one_of(phase, PHASES, "phase")
    used["phase"] = phase or "all overs"
    return table[table["phase"] == phase] if phase else table


def _scoring(balls) -> dict:
    legal, faced = balls["is_legal"].sum(), (balls["is_wide"] == 0).sum()
    return {"run_rate": balls["runs_total"].sum() * 6 / max(legal, 1),
            "wickets_per_over": balls["is_wicket"].sum() * 6 / max(legal, 1),
            "boundary_pct": _pct(balls["is_boundary"].sum(), faced)}


@tool
def phase_stats(team=None, phase=None, innings="both", season_from=None, season_to=None):
    """How fast teams score, and how often they lose wickets, in each part of an innings."""
    team = _name("team", team)
    innings = _one_of(innings, ("chasing", "defending", "both"), "innings") or "both"
    used = {"matches": CLEAN, "batting_team": team or "all",
            "innings": {"chasing": "batting second (chasing)", "defending": "batting first (setting a target)",
                        "both": "both innings"}[innings]}
    balls = _in_seasons(_balls()[_balls()["is_clean"]], season_from, season_to, used)
    if team:
        balls = balls[balls["batting_team"] == team]
    if innings != "both":
        balls = balls[balls["innings"] == (2 if innings == "chasing" else 1)]
    balls = _need_data(_phase(balls, phase, used))
    result = {"summary": _scoring(balls), "filters_used": used, "sample_size": balls["match_id"].nunique()}
    if phase is None:
        result["table"] = [{"phase": p, **_scoring(balls[balls["phase"] == p])} for p in PHASES]
        result["chart"] = {"type": "bar", "x": "run_rate", "y": "phase", "title": "Runs per over",
                           "data": result["table"]}
    return result


def _player(text):
    """The player's name, and a note if Cricsheet lists somebody else with the same name."""
    name = _required("player", text)
    namesakes = names.match_player(text).get("also_listed")
    return name, {"note": f"Cricsheet also lists {', '.join(namesakes)} separately."} if namesakes else {}


def _batting(balls, player) -> dict:
    """`balls` may include deliveries at the other end, because a batter can be run out there."""
    own = balls[balls["batter"] == player]
    faced, runs = (own["is_wide"] == 0).sum(), own["runs_batter"].sum()
    outs = (balls["player_out"] == player).sum()
    return {"balls": faced, "runs": runs, "strike_rate": _pct(runs, faced), "dismissals": outs,
            "runs_per_dismissal": runs / outs if outs else None, "total_wpa": own["wpa"].sum()}


def _bowling(own) -> dict:
    legal, conceded = own["is_legal"].sum(), own["runs_bowler"].sum()
    # wpa is the chasing team's gain, so the bowler gets the opposite.
    return {"balls": legal, "runs_conceded": conceded, "economy": conceded * 6 / max(legal, 1),
            "wickets": own["bowler_wicket"].sum(), "total_wpa": -own["wpa"].sum()}


WPA_NOTE = ("total_wpa = win probability added, in full 20-over chases only. 1.0 is worth one whole match; "
            "positive is good for this player.")


@tool
def batter_stats(player, phase=None, chasing_only=False, season_from=None, season_to=None):
    """One batter's record."""
    player, note = _player(player)
    used = {"matches": EVERY, "player": player, "innings": "chases only" if chasing_only else "both innings"}
    balls = _in_seasons(_balls(), season_from, season_to, used)
    if chasing_only:
        balls = balls[balls["innings"] == 2]
    balls = balls[(balls["batter"] == player) | (balls["player_out"] == player)]
    balls = _need_data(_phase(balls, phase, used), f"balls faced by {player}")
    result = {"summary": {"player": player, **_batting(balls, player), "wpa_meaning": WPA_NOTE, **note},
              "filters_used": used, "sample_size": balls["match_id"].nunique()}
    if phase is None:
        result["table"] = [{"phase": p, **_batting(balls[balls["phase"] == p], player)} for p in PHASES]
    return result


@tool
def bowler_stats(player, phase=None, season_from=None, season_to=None):
    """One bowler's record."""
    player, note = _player(player)
    used = {"matches": EVERY, "player": player}
    balls = _in_seasons(_balls(), season_from, season_to, used)
    balls = _need_data(_phase(balls[balls["bowler"] == player], phase, used), f"balls bowled by {player}")
    result = {"summary": {"player": player, **_bowling(balls), "wpa_meaning": WPA_NOTE, **note},
              "filters_used": used, "sample_size": balls["match_id"].nunique()}
    if phase is None:
        result["table"] = [{"phase": p, **_bowling(balls[balls["phase"] == p])} for p in PHASES]
    return result


METRICS = {"batter": ("wpa", "strike_rate", "runs"), "bowler": ("wpa", "economy", "wickets")}


@tool
def top_players(role, metric, phase=None, min_balls=60, season_from=None, season_to=None, top=10,
                chasing_only=False):
    """Players ranked by one number."""
    role = _one_of(role, tuple(METRICS), "role")
    if role is None:
        raise ToolError("role must be batter or bowler.", METRICS)
    metric = _one_of(metric, METRICS[role], f"For a {role}, metric")
    if metric is None:
        raise ToolError(f"For a {role}, metric must be one of: {', '.join(METRICS[role])}.", METRICS[role])
    min_balls = _whole(min_balls, 1, 5000, "min_balls") or 60
    top = _whole(top, 1, MAX_ROWS, "top") or 10

    used = {"matches": EVERY, "innings": "both innings", "min_balls": min_balls}
    balls = _in_seasons(_balls(), season_from, season_to, used)
    if metric == "wpa":                      # the model only knows chases
        balls, used["matches"], used["innings"] = balls[balls["wpa"].notna()], CLEAN, "chases only"
    elif chasing_only:
        balls, used["innings"] = balls[balls["innings"] == 2], "chases only"
    balls = _phase(balls, phase, used)

    table = balls.groupby(role).agg(
        matches=("match_id", "nunique"), legal=("is_legal", "sum"), wides=("is_wide", "sum"),
        deliveries=("is_legal", "size"), runs=("runs_batter" if role == "batter" else "runs_bowler", "sum"),
        wickets=("bowler_wicket", "sum"), wpa=("wpa", "sum"),
    ).reset_index(names="player")
    if role == "batter":
        table["balls"] = table["deliveries"] - table["wides"]
        table["strike_rate"] = (100 * table["runs"] / table["balls"].clip(lower=1)).round(1)
    else:
        table["balls"], table["wpa"] = table["legal"], -table["wpa"]
        table["economy"] = 6 * table["runs"] / table["balls"].clip(lower=1)
    table = _need_data(table[table["balls"] >= min_balls], f"{role}s with at least {min_balls} balls")
    summary = {"ranked_by": metric, "players_who_qualified": len(table)}
    if metric == "wpa":
        summary["wpa_meaning"] = WPA_NOTE
    table = table.sort_values(metric, ascending=(metric == "economy"), kind="stable").head(top)
    table = table[["player", "matches", "balls", metric]]
    return {"summary": summary, "table": _rows(table), "filters_used": used,
            "sample_size": balls["match_id"].nunique(),
            "chart": {"type": "bar", "x": metric, "y": "player",
                      "title": f"Top {role}s by {metric.replace('_', ' ')}", "data": _rows(table)}}


# --- Explain the model ------------------------------------------------------------------------

def _win_pct(p):
    """One decimal, but never exactly 0 or 100 while the match is still open."""
    return p * 100 if p in (0.0, 1.0) else min(max(round(p * 100, 1), 0.1), 99.9)


def _situation(runs_needed, balls_left, wickets_left, target):
    """Check a situation. Returns (state, notes); the notes belong in the answer."""
    assumed = target is None
    if assumed:
        # "62 off 36" can be part of any target, but the model needs one.
        is_number = isinstance(runs_needed, (int, float)) and not isinstance(runs_needed, bool)
        runs = runs_needed if is_number else 0
        target = runs if balls_left == MAX_BALLS else max(DEFAULT_TARGET, runs)
    ok, errors, warnings = validate_state(target, runs_needed, balls_left, wickets_left)
    if not ok:
        raise ToolError(" ".join(errors.values()))
    state = tuple(int(v) for v in (runs_needed, balls_left, wickets_left, target))

    notes = {"warnings": warnings} if warnings else {}
    if assumed and state[1] != MAX_BALLS:      # with all 120 balls left, runs needed IS the target
        notes["target_note"] = f"No target was given, so {state[3]} was assumed. Say this in the answer."
        notes["chase_win_pct_if_target_is"] = {
            t: _win_pct(predict.win_prob_state(*state[:3], t)) for t in (140, 160, 180, 200, 220) if t >= state[0]}
    return state, notes


def _model_result(state, notes, summary, **more) -> dict:
    situation = dict(zip(("runs_needed", "balls_left", "wickets_left", "target"), state))
    return {"summary": {**summary, "required_run_rate": state[0] * 6 / state[1], **notes},
            "filters_used": {**situation, "source": "PitchPulse model estimate"},
            "sample_size": predict.load_bundle()["trained_on_matches"], **more}


@tool
def win_probability(runs_needed, balls_left, wickets_left, target=None):
    """The model's chance that the chasing team wins from here."""
    state, notes = _situation(runs_needed, balls_left, wickets_left, target)
    return _model_result(state, notes, {"chase_win_pct": _win_pct(predict.win_prob_state(*state))})


@tool
def explain_situation(runs_needed, balls_left, wickets_left, target=None):
    """Why the model gives this chance: what helps the chase and what hurts it."""
    state, notes = _situation(runs_needed, balls_left, wickets_left, target)
    pushes = explain_in_groups(*state)
    everything = sum(abs(push) for push in pushes.values())
    reasons = [{"reason": name, "fact": fact, "effect": "helps the chase" if helps else "hurts the chase",
                "share_of_total_effect_pct": _pct(abs(pushes[name]), everything)}
               for name, helps, fact in reasons_in_words(pushes, *state)]
    notes["how_to_read"] = ("Compared with an average moment in a PSL chase. The shares say how strong a reason "
                            "is next to the others. They are not percentage points of win chance.")
    if state[1] <= LAST_OVER:
        notes["last_over_note"] = ("In the last over a ball-by-ball calculation is blended in, "
                                   "which these reasons leave out.")
    chart = {"type": "bar", "x": "push", "y": "reason", "title": "Hurts the chase (left) or helps it (right)",
             "data": [{"reason": name, "push": push} for name, push in pushes.items()]}
    return _model_result(state, notes, {"chase_win_pct": _win_pct(predict.win_prob_state(*state))},
                         table=reasons, chart=chart)


@tool
def next_ball_outcomes(runs_needed, balls_left, wickets_left, target=None):
    """The chance of winning after each thing the next ball could bring."""
    state, notes = _situation(runs_needed, balls_left, wickets_left, target)
    now = _win_pct(predict.win_prob_state(*state))
    rows = [{"next_ball": name, "chase_win_pct": _win_pct(p), "change_in_points": _win_pct(p) - now}
            for name, p in next_ball(*state).items()]
    return _model_result(state, notes, {"chase_win_pct_now": now}, table=rows,
                         chart={"type": "bar", "x": "chase_win_pct", "y": "next_ball", "data": rows,
                                "title": "Chance of winning after the next ball (%)"})


# --- Plan a chase -------------------------------------------------------------------------------

MOST_RUNS_PER_OVER = 20
MOST_WICKETS_LOST = 3


def _chances(states: pd.DataFrame) -> np.ndarray:
    """predict.win_prob_state for many situations at once: one model call instead of 84.
    A test checks that both give the same answers."""
    states = states.assign(legal_balls=MAX_BALLS - states["balls_left"],
                           runs_so_far=states["target"] - states["runs_needed"])
    chance = np.where(states["runs_needed"] <= 0, 1.0, 0.0)      # correct once the match is over
    live = (states["runs_needed"] > 0) & (states["balls_left"] > 0) & (states["wickets_left"] > 0)
    if live.any():
        rows = add_rates_and_phase(states[live].reset_index(drop=True))
        chance[live.to_numpy()] = chase_probability(predict.load_bundle(), rows)
    return chance


@tool
def plan_chase(runs_needed, balls_left, wickets_left, target=None, overs_ahead=3, threshold=50):
    """What the chasing team must score in the next overs to keep its chance above `threshold` %."""
    state, notes = _situation(runs_needed, balls_left, wickets_left, target)
    runs_needed, balls_left, wickets_left, target = state
    threshold = _whole(threshold, 1, 99, "threshold") or 50
    asked = _whole(overs_ahead, 1, 20, "overs_ahead") or 3
    if balls_left < 6:
        raise ToolError("Less than one over is left, so there is no over to plan. Use next_ball_outcomes instead.")
    overs = min(asked, balls_left // 6)

    # Every mix of 0-20 runs an over and 0-3 wickets lost (never all out), and the situation it leads to.
    grid = pd.DataFrame([(runs, lost) for lost in range(min(MOST_WICKETS_LOST, wickets_left - 1) + 1)
                         for runs in range(MOST_RUNS_PER_OVER + 1)], columns=["runs_per_over", "lost"])
    grid = grid.assign(
        runs_needed=runs_needed - grid["runs_per_over"] * overs, balls_left=balls_left - 6 * overs,
        wickets_left=wickets_left - grid["lost"], target=target, wkts_last12=grid["lost"])
    # The model also looks at the runs from the last 12 balls. When only one over is planned,
    # the over before it is taken as an average one.
    if overs >= 2:
        recent = grid["runs_per_over"] * 2.0
    else:
        recent = grid["runs_per_over"] + (target - runs_needed) * 6 / max(MAX_BALLS - balls_left, 1)
    grid["runs_last12"] = np.minimum(recent, target - grid["runs_needed"])
    grid["win_pct"] = [_win_pct(p) for p in _chances(grid)]
    grid["wickets_lost"] = [f"{w} wicket{'' if w == 1 else 's'} lost" for w in grid["lost"]]

    wide = grid.pivot(index="runs_per_over", columns="wickets_lost", values="win_pct")
    # One plain sentence per number of wickets lost: a nested table was easy for the LLM to misread.
    plan = []
    for lost in wide.columns:
        enough = wide.index[wide[lost] >= threshold]
        need = (f"at least {int(enough[0])} runs an over" if len(enough)
                else f"not reachable, even with {MOST_RUNS_PER_OVER} runs an over")
        plan.append(f"If {lost} in the next {overs} over(s): {need} to stay at {threshold}% or more.")

    summary = {
        "chase_win_pct_now": _win_pct(predict.win_prob_state(*state)), "overs_planned": overs,
        "plan": plan,
        "meaning": f"The model's estimate of the position AFTER the next {overs} over(s), not a guarantee.",
    }
    if overs < asked:
        summary["overs_note"] = f"Only {overs} full over(s) are left, so fewer overs were planned than asked."
    # Every second row keeps the table short. The chart has all of them.
    return _model_result(
        state, notes, summary, table=_rows(wide.iloc[::2].reset_index()),
        chart={"type": "line", "x": "runs_per_over", "y": "win_pct", "colour": "wickets_lost",
               "title": f"Win % after {overs} over(s), by runs per over and wickets lost",
               "data": grid[["runs_per_over", "wickets_lost", "win_pct"]].to_dict("records")})


# --- Ask about this project -----------------------------------------------------------------------

TOPICS = ("data", "features", "model", "accuracy", "limitations", "how_to_use")


def _readme(heading) -> str:
    """One section of README.md as plain text, without pictures or markup."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    found = re.search(rf"^#+ {re.escape(heading)}\n(.*?)(?=^#+ |\Z)", text, re.S | re.M)
    if not found:
        raise ToolError(f"The README has no section called '{heading}'.")
    # The picture table on the front page holds no words worth sending.
    lines = [line for line in found[1].splitlines()
             if "![" not in line and not re.fullmatch(r"\|[-| ]+\|", line) and line != "| Turning Points | What-If |"]
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", "\n".join(lines))      # [words](link) -> words
    return re.sub(r"\n{2,}", "\n", re.sub(r"[*`]", "", text)).strip()


@lru_cache(maxsize=1)
def _what_matters_most() -> list:
    """Average size of each group's push over every ball the model learned from."""
    chase = pd.read_parquet(PROCESSED_DIR / "chase_features.parquet", columns=FEATURES)
    scaler, logreg = predict.load_bundle()["model"]
    pushes = pd.DataFrame(logreg.coef_[0] * scaler.transform(chase), columns=FEATURES)
    size = {name: pushes[features].sum(axis=1).abs().mean() for name, features in FEATURE_GROUPS.items()}
    return [{"input": name, "share_of_total_effect_pct": _pct(value, sum(size.values()))}
            for name, value in sorted(size.items(), key=lambda item: -item[1])]


@tool
def project_info(topic):
    """How PitchPulse was built, how good it is and where it falls short."""
    topic = _one_of(topic, TOPICS, "topic")
    if topic is None:
        raise ToolError(f"topic must be one of: {', '.join(TOPICS)}.", TOPICS)
    metrics = json.loads((REPORTS_DIR / "metrics.json").read_text(encoding="utf-8"))
    used, more, size = {"source": "README.md"}, {}, metrics["total_matches"]
    if topic == "data":
        summary = {"text": _readme("How it works").split("\n")[0], "credit": _readme("Credits")}
    elif topic in ("features", "model"):
        summary = {"text": _readme("Features")}
        if topic == "model":
            bundle = predict.load_bundle()
            summary = {"model_name": bundle["model_name"], "trained_on_matches": bundle["trained_on_matches"],
                       "text": "\n".join(_readme("How it works").split("\n")[2:])}
        more["table"] = _what_matters_most()
        used = {"source": "README.md and the saved model",
                "table": "what matters most to the model, averaged over every ball it learned from"}
    elif topic == "accuracy":
        final = metrics["final_model"]
        # Accuracy is counted per ball: after each ball, did the team the model favoured go on to win?
        summary = {"model": final["name"], "tested_on_matches": metrics["test_matches"],
                   "tested_on_balls": metrics["test_balls"], "test_seasons": metrics["test_seasons"],
                   "favourite_went_on_to_win_pct_of_balls": final["accuracy"] * 100,
                   "same_in_last_5_overs_pct": final["accuracy_last_5_overs"] * 100,
                   "log_loss": f"{final['log_loss']:.3f}",
                   "log_loss_if_always_guessing_average": f"{metrics['always_guess_average']['log_loss']:.3f}",
                   "note": "Accuracy is per ball, not per match: after each test ball, the team the model "
                           "gave the higher chance went on to win this often. Lower log loss is better. "
                           "The test matches were not used for training."}
        used, size = {"source": "reports/metrics.json"}, metrics["test_matches"]
    else:
        summary = {"text": _readme({"limitations": "Limitations", "how_to_use": "What you can do"}[topic])}
    return {"summary": summary, "filters_used": used, "sample_size": size, **more}


# --- Match story (used by story.py only, the LLM can't call it) -------------------------------------

@tool
def match_story_data(match_id):
    """Everything needed to write a short report about one match."""
    m = _one_match(match_id)
    curve = predict.match_curve(m["match_id"])
    stages = []
    for over in (6, 12, 16, 20):
        reached = curve[curve["legal_balls"] <= over * 6].iloc[-1]
        finished = reached["stage"] == "end"
        stages.append({"moment": f"end of the chase ({reached['ball']})" if finished else f"after {over} overs",
                       "score": f"{reached['runs_so_far']}/{reached['wkts_so_far']}",
                       "chase_win_pct": round(reached["p_chase"] * 100)})
        if finished:
            break
    favourite = (curve["p_chase"] >= 0.5).astype(int)
    by_over = curve[curve["batter"].notna()].groupby("over")["wpa"].sum() * 100
    return {
        "summary": {
            **_match_facts(m), "chase_win_pct_at_start": round(curve["p_chase"].iloc[0] * 100),
            "times_the_favourite_changed": int(favourite.diff().abs().sum()),
            "best_over_for_the_chase": {"over": by_over.idxmax() + 1, "points_gained": round(by_over.max())},
            "worst_over_for_the_chase": {"over": by_over.idxmin() + 1, "points_lost": -round(by_over.min())},
        },
        "stages": stages, "table": _turning_points(m["match_id"], 5),
        "filters_used": {"match_id": m["match_id"]}, "sample_size": 1,
    }
