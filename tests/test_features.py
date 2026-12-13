# Checks the feature maths on a tiny made-up match where every answer is known.
import pandas as pd
import pytest

from src.features import FEATURES, build_chase_table, season_order, state_to_features


def make_innings(innings, team, deliveries, target=None, **overrides):
    """deliveries = list of (runs, is_legal, is_wicket)."""
    rows, legal = [], 0
    for runs, is_legal, is_wicket in deliveries:
        legal += is_legal
        rows.append({
            "match_id": "m1", "season": "2020", "date": "2020-01-01", "venue": "Test Ground",
            "team1": "A", "team2": "B", "innings": innings, "batting_team": team,
            "over": max(legal - 1, 0) // 6, "legal_balls": legal, "is_legal": is_legal,
            "batter": "bat", "bowler": "bowl", "runs_total": runs, "is_wicket": is_wicket,
            "target": target, "target_overs": 20.0 if target else None,
            "winner": "B", "method": None, "result": None, **overrides,
        })
    return rows


FIRST_INNINGS = [(6, 1, 0), (6, 1, 0), (6, 1, 0), (1, 1, 0)]   # 19 runs, so the target is 20
CHASE = [
    (4, 1, 0),   # legal four
    (1, 0, 0),   # wide: a run, but not a legal ball
    (0, 1, 1),   # wicket
    (6, 1, 0),   # six
    (2, 0, 1),   # wide with a stumping: runs and a wicket, but not a legal ball
    (1, 1, 0),   # single
    (6, 1, 0),   # winning hit: the score reaches 20, so this row must be dropped
]


def make_match(target=20, **overrides):
    rows = make_innings(1, "A", FIRST_INNINGS, **overrides)
    rows += make_innings(2, "B", CHASE, target=target, **overrides)
    return pd.DataFrame(rows)


@pytest.fixture
def chase():
    return build_chase_table(make_match())


def test_exact_match_situation(chase):
    assert chase["runs_needed"].tolist() == [16, 15, 9, 6]
    assert chase["balls_left"].tolist() == [119, 118, 117, 116]
    assert chase["wickets_left"].tolist() == [10, 9, 9, 8]
    assert chase["runs_last12"].tolist() == [4, 5, 11, 14]
    assert chase["wkts_last12"].tolist() == [0, 1, 1, 2]


def test_wide_adds_runs_but_does_not_use_a_ball(chase):
    # Between the first two rows: one wide (+1 run) and one legal dot-ball wicket.
    assert chase["runs_needed"].iloc[0] - chase["runs_needed"].iloc[1] == 1
    assert chase["balls_left"].iloc[0] - chase["balls_left"].iloc[1] == 1


def test_run_rates(chase):
    first = chase.iloc[0]   # 4 off 1 ball, 16 needed off 119
    assert first["crr"] == pytest.approx(24)
    assert first["rrr"] == pytest.approx(16 * 6 / 119)
    assert first["rr_gap"] == pytest.approx(first["rrr"] - first["crr"])


def test_no_finished_states(chase):
    assert (chase[["runs_needed", "balls_left", "wickets_left"]] > 0).all().all()


def test_all_out_state_is_dropped():
    rows = make_innings(1, "A", FIRST_INNINGS) + make_innings(2, "B", [(0, 1, 1)] * 10, target=20)
    chase = build_chase_table(pd.DataFrame(rows).assign(winner="A"))
    assert chase["wickets_left"].min() == 1
    assert (chase["chase_won"] == 0).all()


def test_last_ball_state_is_dropped():
    rows = make_innings(1, "A", [(6, 1, 0)] * 30) + make_innings(2, "B", [(1, 1, 0)] * 120, target=181)
    chase = build_chase_table(pd.DataFrame(rows).assign(winner="A"))
    assert chase["balls_left"].min() == 1
    # The phase changes after 36 and 96 legal balls.
    assert chase.set_index("legal_balls")["phase"].loc[[36, 37, 96, 97]].tolist() == [0, 1, 1, 2]
    # Recent form covers 12 deliveries, not the whole innings.
    assert chase["runs_last12"].iloc[-1] == 12


def test_missing_target_is_filled_from_first_innings():
    assert (build_chase_table(make_match(target=None))["target"] == 20).all()


@pytest.mark.parametrize("bad", [{"method": "D/L"}, {"result": "tie"}, {"target_overs": 15.0}])
def test_unusual_matches_are_excluded(bad):
    assert build_chase_table(make_match(**bad)).empty


def test_rolling_window_does_not_leak_between_matches():
    two = pd.concat([make_match(), make_match(match_id="m2")], ignore_index=True)
    chase = build_chase_table(two)
    assert chase.loc[chase["match_id"] == "m2", "runs_last12"].tolist() == [4, 5, 11, 14]


def test_state_to_features_order_and_default_pace():
    row = state_to_features(runs_needed=60, balls_left=60, wickets_left=8, target=150)
    assert row.columns.tolist() == FEATURES
    assert len(row) == 1
    assert row["crr"].iloc[0] == pytest.approx(9)             # 90 runs off 60 balls
    assert row["runs_last12"].iloc[0] == pytest.approx(18)    # same pace over two overs


def test_state_to_features_matches_training_rows(chase):
    last = chase.iloc[-1]
    row = state_to_features(last["runs_needed"], last["balls_left"], last["wickets_left"],
                            last["target"], last["runs_last12"], last["wkts_last12"])
    assert row.iloc[0].tolist() == pytest.approx(last[FEATURES].astype(float).tolist())


def test_season_order_uses_dates():
    balls = pd.DataFrame({"season": ["2021", "2020/21", "2019/20"],
                          "date": ["2021-06-09", "2020-11-14", "2020-02-20"]})
    assert season_order(balls) == ["2019/20", "2020/21", "2021"]
