# Checks the data sent to the replay player: it must match our tables and be safe to send.
import json

import pytest

from app.ui.replay_player import match_payload
from src import predict


@pytest.fixture(scope="module")
def curve():
    return predict.match_curve("1475271")


def test_payload_matches_the_curve(curve):
    payload = json.loads(json.dumps(match_payload(curve, "result")))     # must be plain data
    balls = payload["balls"]
    assert len(balls) == len(curve)
    assert [b["p"] for b in balls] == pytest.approx(curve["p_chase"].tolist(), abs=1e-4)
    assert balls[0]["need"] == payload["target"] and balls[0]["left"] == 120
    assert balls[-1]["over"] and payload["chaseWon"] == (balls[-1]["p"] == 1)
    assert {payload["chasing"]["name"], payload["defending"]["name"]} == set(curve.iloc[0][["team1", "team2"]])


def test_key_moments_are_the_biggest_swings(curve):
    moments = match_payload(curve, "result", n_moments=5)["moments"]
    expected = predict.turning_points("1475271", 5)["swing"].tolist()
    assert sorted((abs(m["change"]) for m in moments), reverse=True) == pytest.approx(expected, abs=1e-4)
    assert [m["i"] for m in moments] == sorted(m["i"] for m in moments)


def test_calls_come_after_6_12_and_17_overs(curve):
    payload = match_payload(curve, "result")
    assert [(c["over"], payload["balls"][c["i"]]["overs"]) for c in payload["calls"]] == [
        (6, "6.0"), (12, "12.0"), (17, "17.0")]


def test_what_if_is_only_offered_during_the_chase(curve):
    balls = match_payload(curve, "result")["balls"]
    assert not balls[0]["canAsk"] and not balls[-1]["canAsk"] and balls[50]["canAsk"]


def test_every_match_can_be_sent():
    for _, curve in predict.all_curves().groupby("match_id"):
        json.dumps(match_payload(curve.reset_index(drop=True), "result"), allow_nan=False)
