# Checks the chat tools: right numbers, safe inputs, small answers. No LLM and no API key needed.
import inspect
import json
import re

import pandas as pd
import pytest

from src import predict
from src.chat import tools
from src.chat.schemas import TOOL_REGISTRY, TOOL_SCHEMAS
from src.features import build_matches
from src.paths import PROCESSED_DIR

SITUATION = {"runs_needed": 62, "balls_left": 36, "wickets_left": 6, "target": 180}
GOOD_CALLS = [
    ("data_coverage", {}),
    ("chase_stats", {}), ("chase_stats", {"venue": "Gaddafi", "team": "Lahore", "min_target": 150}),
    ("team_record", {"team": "Karachi"}),
    ("head_to_head", {"team_a": "Lahore", "team_b": "Karachi", "season_from": "2019"}),
    ("phase_stats", {}), ("phase_stats", {"team": "Multan", "phase": "death", "innings": "chasing"}),
    ("batter_stats", {"player": "Babar", "chasing_only": True}), ("batter_stats", {"player": "Rizwan", "phase": "middle"}),
    ("bowler_stats", {"player": "Shaheen"}),
    ("top_players", {"role": "batter", "metric": "strike_rate", "phase": "death", "top": 15}),
    ("top_players", {"role": "bowler", "metric": "economy", "min_balls": 300}),
    ("find_matches", {}), ("find_matches", {"team": "Quetta", "close_finish_only": True}),
    ("match_summary", {"match_id": "1475271"}),
    ("win_probability", SITUATION), ("explain_situation", SITUATION), ("next_ball_outcomes", SITUATION),
    ("plan_chase", SITUATION),
    *[("project_info", {"topic": topic}) for topic in tools.TOPICS],
]


@pytest.mark.parametrize("name, inputs", GOOD_CALLS)
def test_every_tool_returns_small_plain_data(name, inputs):
    result = TOOL_REGISTRY[name](**inputs)
    assert "error" not in result
    json.dumps(result, allow_nan=False)
    assert result["sample_size"] > 0 and result["filters_used"] and result["summary"]
    assert len(result.get("table", [])) <= tools.MAX_ROWS
    chart = result.get("chart")
    if chart:
        assert chart["type"] in ("bar", "line") and {chart["x"], chart["y"]} <= set(chart["data"][0])


def test_every_tool_is_covered_above():
    assert {name for name, _ in GOOD_CALLS} == set(TOOL_REGISTRY)


@pytest.mark.parametrize("name, inputs, words", [
    ("chase_stats", {"venue": "Lord's"}, "No single ground"),
    ("chase_stats", {"season_from": "2025", "season_to": "2019"}, "later than"),
    ("chase_stats", {"min_target": -5}, "whole number"), ("chase_stats", {"min_target": "lots"}, "whole number"),
    ("chase_stats", {"min_target": 299}, "No chases"),
    ("team_record", {"team": ""}, "Please give a team"),
    ("head_to_head", {"team_a": "Lahore", "team_b": "Qalandars"}, "two different teams"),
    ("phase_stats", {"phase": "overtime"}, "phase must be one of"),
    ("batter_stats", {"player": "Virat Kohli"}, "No single player"),
    ("top_players", {"role": "batter", "metric": "economy"}, "metric must be one of"),
    ("top_players", {"role": "keeper", "metric": "runs"}, "role must be one of"),
    ("top_players", {"role": "batter", "metric": "runs", "top": 50}, "from 1 to 15"),
    ("find_matches", {"season": "2020"}, "No single season"),
    ("match_summary", {"match_id": "nonsense"}, "find_matches"),
    ("win_probability", {**SITUATION, "wickets_left": 11}, "Wickets left"),
    ("win_probability", {**SITUATION, "runs_needed": "many"}, "whole number"),
    ("win_probability", {**SITUATION, "runs_needed": "many", "target": None}, "whole number"),
    ("explain_situation", {**SITUATION, "target": 50}, "more than the target"),
    ("plan_chase", {**SITUATION, "balls_left": 4}, "next_ball_outcomes"),
    ("plan_chase", {**SITUATION, "threshold": 150}, "threshold"),
    ("project_info", {"topic": "secrets"}, "topic must be one of"),
])
def test_bad_inputs_get_a_message(name, inputs, words):
    result = TOOL_REGISTRY[name](**inputs)
    assert words in result["error"]
    json.dumps(result)


def test_schemas_match_the_functions():
    for schema in TOOL_SCHEMAS:
        arguments = inspect.signature(TOOL_REGISTRY[schema["name"]]).parameters
        assert set(schema["parameters"]["properties"]) == set(arguments), schema["name"]
        required = {name for name, p in arguments.items() if p.default is inspect.Parameter.empty}
        assert set(schema["parameters"]["required"]) == required, schema["name"]


# --- The numbers, worked out a second way ------------------------------------------------

@pytest.fixture(scope="module")
def balls():
    return pd.read_parquet(PROCESSED_DIR / "balls.parquet")


@pytest.fixture(scope="module")
def chat_balls():
    return pd.read_parquet(PROCESSED_DIR / "chat_balls.parquet")


def test_chat_balls_agrees_with_balls(balls, chat_balls):
    shared = [c for c in balls.columns if c in chat_balls.columns]
    pd.testing.assert_frame_equal(balls[shared], chat_balls[shared])
    assert (chat_balls["runs_batter"] <= chat_balls["runs_total"]).all()
    assert (chat_balls["player_out"].notna() == (chat_balls["is_wicket"] == 1)).all()


def test_chase_stats_agrees_with_pandas(balls):
    m = build_matches(balls)
    m = m[m["is_clean"] & (m["venue"] == "Gaddafi Stadium, Lahore") & (m["first_innings_score"] >= 179)]
    summary = tools.chase_stats(venue="Gaddafi", min_target=180)["summary"]
    assert (summary["matches"], summary["chases_won"]) == (len(m), m["chase_won"].sum())
    assert summary["chase_win_pct"] == pytest.approx(m["chase_won"].mean() * 100, abs=0.1)


def test_karachi_is_one_ground():
    assert tools.chase_stats(venue="Karachi")["sample_size"] == 96


def test_wpa_agrees_with_the_players_page():
    page = predict.player_impact(top=3)
    for role, column in [("batter", "batters"), ("bowler", "bowlers")]:
        chat = tools.top_players(role=role, metric="wpa", min_balls=120, top=3)["table"]
        assert [row["player"] for row in chat] == page[column]["player"].tolist()
        assert [row["wpa"] for row in chat] == pytest.approx(page[column]["total_wpa"].tolist(), abs=0.01)


def test_wins_add_up():
    record = tools.team_record("Lahore")["summary"]
    assert record["chasing"]["wins"] + record["defending"]["wins"] == record["overall"]["wins"]
    match = tools.head_to_head("Lahore", "Karachi")["summary"]
    assert match["Lahore Qalandars wins"] + match["Karachi Kings wins"] == match["matches"]


def test_phases_add_up_to_the_whole_career():
    result = tools.batter_stats("Babar")
    for number in ("balls", "runs", "dismissals"):
        assert sum(row[number] for row in result["table"]) == result["summary"][number]


def test_small_samples_are_flagged():
    assert tools.chase_stats(venue="Gaddafi", team="Hyderabad", min_target=180)["warning"] == "small sample"
    assert "warning" not in tools.match_summary("1475271")      # one match is all that was asked for


# --- The model tools -----------------------------------------------------------------------

def test_win_probability_is_the_models_answer():
    expected = predict.win_prob_state(62, 36, 6, 180) * 100
    assert tools.win_probability(**SITUATION)["summary"]["chase_win_pct"] == pytest.approx(expected, abs=0.06)


def test_a_missing_target_is_admitted():
    summary = tools.win_probability(62, 36, 6)["summary"]
    assert "170 was assumed" in summary["target_note"] and len(summary["chase_win_pct_if_target_is"]) == 5
    assert "target_note" not in tools.win_probability(180, 120, 10)["summary"]     # runs needed is the target


def plan_lines(**inputs):
    """{wickets lost: [win % for 0, 1, 2 ... 20 runs an over]}"""
    lines = {}
    for point in tools.plan_chase(**inputs)["chart"]["data"]:
        lines.setdefault(point["wickets_lost"], []).append(point["win_pct"])
    return list(lines.values())


@pytest.mark.parametrize("inputs", [
    SITUATION, {**SITUATION, "overs_ahead": 1}, {**SITUATION, "overs_ahead": 6}, {**SITUATION, "wickets_left": 2},
    {"runs_needed": 180, "balls_left": 120, "wickets_left": 10, "target": 180},
])
def test_losing_wickets_never_helps_a_plan(inputs):
    lines = plan_lines(**inputs)
    for fewer_lost, more_lost in zip(lines, lines[1:]):
        assert all(a >= b for a, b in zip(fewer_lost, more_lost))
    for line in lines:
        assert line == sorted(line)          # and scoring faster never hurts


def test_plan_uses_the_same_model_as_the_app():
    # 10 an over for 3 overs, losing 1 wicket: 32 off 18 with 5 left.
    expected = predict.win_prob_state(32, 18, 5, 180, runs_last12=20, wkts_last12=1) * 100
    assert plan_lines(**SITUATION)[1][10] == pytest.approx(expected, abs=0.06)


def test_plan_finds_the_smallest_rate():
    plan = tools.plan_chase(**SITUATION)["summary"]["plan"]
    rates = [int(re.search(r"at least (\d+) runs", sentence)[1]) for sentence in plan]
    assert len(rates) == 4
    for line, rate in zip(plan_lines(**SITUATION), rates):
        assert line[rate] >= 50 > line[rate - 1]


def test_plan_never_counts_on_being_all_out():
    plan = tools.plan_chase(12, 6, 2, 170)["summary"]["plan"]
    assert [sentence.split(" in ")[0] for sentence in plan] == ["If 0 wickets lost", "If 1 wicket lost"]


def test_plan_stops_at_the_last_ball():
    summary = tools.plan_chase(30, 15, 5, 170, overs_ahead=5)["summary"]
    assert summary["overs_planned"] == 2 and "overs_note" in summary


def test_match_story_data():
    result = tools.match_story_data("1475271")
    json.dumps(result, allow_nan=False)
    assert len(result["table"]) == 5 and result["stages"][-1]["chase_win_pct"] == 100
    assert result["summary"]["times_the_favourite_changed"] == 13
