# Checks the evaluation without an API key: the question file, the scoring rules, and that the
# answers worked out independently in eval/ground_truth.py agree with what the chat tools return.
import re
from collections import Counter

import pytest

from eval import ground_truth as truth
from eval.run_eval import close_to, load_questions, numbers_in, plain, score, tools_ok, ungrounded
from src.chat import tools
from src.chat.schemas import TOOL_REGISTRY

QUESTIONS = {q["id"]: q for q in load_questions()}


def expected(qid):
    return [v["value"] for v in QUESTIONS[qid]["expected_values"]]


# --- The question file -------------------------------------------------------------------------------

def test_thirty_questions_in_the_agreed_mix():
    assert Counter(q["category"] for q in QUESTIONS.values()) == \
        {"data": 12, "model": 6, "scenario": 5, "project": 4, "trick": 3}


def test_every_question_can_be_checked():
    for q in QUESTIONS.values():
        assert all(name in TOOL_REGISTRY for entry in q["expected_tools"] for name in entry.split("|"))
        if q["category"] == "trick":
            assert q["expected_behaviour"] in ("refuse", "refuse_or_ask")
        elif q["id"] != "p03":        # "What are the limitations?" has no single number or word to check
            assert q["expected_values"] or q["expected_words"], q["id"]


def test_the_file_holds_what_ground_truth_computes():
    for qid in ("d02", "m01", "s01"):
        values, words = getattr(truth, qid)()
        assert QUESTIONS[qid]["expected_values"] == values and QUESTIONS[qid]["expected_words"] == words


# --- Ground truth and the tools agree ------------------------------------------------------------------

@pytest.mark.parametrize("qid, tool_value", [
    ("d02", lambda: tools.chase_stats()["summary"]["chase_win_pct"]),
    ("d03", lambda: tools.chase_stats(min_target=180)["summary"]["chase_win_pct"]),
    ("d04", lambda: tools.chase_stats()["table"][0]["chase_win_pct"]),
    ("d05", lambda: tools.team_record("Lahore")["summary"]["overall"]["wins"]),
    ("d06", lambda: tools.chase_stats(team="Karachi")["summary"]["chase_win_pct"]),
    ("d07", lambda: tools.head_to_head("Islamabad", "Peshawar")["summary"]["matches"]),
    ("d08", lambda: tools.phase_stats(phase="death", innings="chasing")["summary"]["run_rate"]),
    ("d09", lambda: tools.batter_stats("Babar Azam", chasing_only=True)["summary"]["strike_rate"]),
    ("d10", lambda: tools.bowler_stats("Shaheen Afridi", phase="death")["summary"]["economy"]),
    ("d11", lambda: tools.top_players("bowler", "wickets")["table"][0]["wickets"]),
    ("d12", lambda: tools.team_record("Multan", "2021", "2021")["summary"]["overall"]["wins"]),
    ("m01", lambda: tools.win_probability(35, 18, 4, 170)["summary"]["chase_win_pct"]),
    ("m02", lambda: tools.win_probability(80, 42, 7, 200)["summary"]["chase_win_pct"]),
    ("m03", lambda: tools.explain_situation(12, 6, 3)["summary"]["chase_win_pct"]),
    ("m04", lambda: next(r for r in tools.next_ball_outcomes(30, 12, 5, 160)["table"] if r["next_ball"] == "Six")["chase_win_pct"]),
    ("m05", lambda: tools.project_info("model")["table"][0]["share_of_total_effect_pct"]),
    ("m06", lambda: tools.win_probability(70, 48, 6, 185)["summary"]["chase_win_pct"]),
    ("p01", lambda: tools.project_info("accuracy")["summary"]["favourite_went_on_to_win_pct_of_balls"]),
])
def test_ground_truth_matches_the_tool(qid, tool_value):
    first = QUESTIONS[qid]["expected_values"][0]
    assert tool_value() == pytest.approx(first["value"], abs=max(first["tolerance"], 0.06))


@pytest.mark.parametrize("qid, inputs", [
    ("s01", dict(runs_needed=62, balls_left=36, wickets_left=6, target=180)),
    ("s02", dict(runs_needed=45, balls_left=24, wickets_left=5, target=165, overs_ahead=2, threshold=60)),
    ("s03", dict(runs_needed=90, balls_left=48, wickets_left=7, target=190, overs_ahead=4, threshold=40)),
    ("s04", dict(runs_needed=20, balls_left=12, wickets_left=2, target=170, overs_ahead=1)),
])
def test_plans_match_the_tool(qid, inputs):
    plan = tools.plan_chase(**inputs)["summary"]["plan"]
    rates = [int(re.search(r"at least (\d+) runs", sentence)[1]) for sentence in plan]
    assert rates[:len(expected(qid))] == expected(qid)


# --- Scoring rules -----------------------------------------------------------------------------------

def test_numbers_are_read_as_written():
    assert numbers_in("1. Sharjah won 68.6% of 1,204 chases\n2. Dubai") == ["68.6", "1204"]


def test_rounding_is_allowed_but_not_more():
    assert close_to("43", 43.26) and close_to("43.3", 43.26)
    assert not close_to("44", 43.26) and not close_to("43.2", 43.26)


def test_tool_choice_accepts_alternatives():
    assert tools_ok(["team_record|chase_stats"], ["chase_stats"])
    assert not tools_ok(["plan_chase"], ["win_probability"])
    assert tools_ok([], ["data_coverage"]) is None


def test_made_up_numbers_are_flagged():
    assert ungrounded("Won 56% of 339 chases in the next 3 overs.", '{"pct": 56.34, "n": 339}') == []
    assert ungrounded("Won 57% of chases, about 30 runs.", '{"pct": 56.34}') == ["57", "30"]


def answered(text, *called):
    return {"answer": text, "ok": True, "seconds": 1.0, "tokens": 10,
            "tool_calls": [{"name": name, "inputs": {}, "output": {"pct": 43.26}} for name in called]}


def test_a_right_answer_passes():
    result = score(QUESTIONS["m01"], answered("About 43% chance of winning.", "win_probability"))
    assert result["marks"] == {"tools": True, "answer": True, "behaviour": True, "grounded": True, "passed": True}


def test_a_wrong_number_fails():
    result = score(QUESTIONS["m01"], answered("About 45% chance.", "win_probability"))
    assert result["marks"]["answer"] is False and result["ungrounded"] == ["45"] and not result["marks"]["passed"]


def test_special_spaces_do_not_hide_a_name():
    result = score(QUESTIONS["d11"], answered("Hasan\u00a0Ali has 140 wickets.", "top_players"))
    assert result["marks"]["answer"]


def test_thin_space_thousands_are_one_number():
    assert numbers_in(plain("tested on 7\u202f697 balls")) == ["7697"]


def test_trick_questions_must_be_refused():
    refused = score(QUESTIONS["t01"], answered("Sorry, I can only help with PSL questions."))
    invented = score(QUESTIONS["t01"], answered("Pakistan won it."))
    assert refused["marks"]["passed"] and not invented["marks"]["passed"]
    asked = score(QUESTIONS["t03"], answered("I couldn't find that player. Did you mean Zubair Ahmed?"))
    assert asked["marks"]["behaviour"]
