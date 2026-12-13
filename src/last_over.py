# src/last_over.py
# A better estimate for the last over, and the one function that turns a match
# situation into a win probability.
#
# Why it exists: logistic regression draws one smooth curve for the whole chase, and that
# curve is too harsh at the very end. It gave "4 needed off the last ball" a 1% chance,
# although any boundary wins. With so few balls left we don't need a curve: we can work
# out every way the over could go, using how often each outcome really happens at the death.
from functools import lru_cache

import numpy as np
import pandas as pd

from src.features import FEATURES

LAST_OVER = 6          # the blend is used when this many balls or fewer are left
DEATH_OVERS_FROM = 17  # overs are numbered from 0, so this means overs 18-20


def ball_outcomes(balls: pd.DataFrame, match_ids) -> tuple:
    """How often each kind of ball happens in overs 18-20 of a chase.

    Returns ((is_legal, is_wicket, runs, share), ...).
    """
    death = balls[(balls["innings"] == 2) & (balls["over"] >= DEATH_OVERS_FROM)
                  & balls["match_id"].isin(match_ids)]
    shares = death.groupby(["is_legal", "is_wicket", "runs_total"]).size() / len(death)
    return tuple((int(l), int(w), int(r), float(s)) for (l, w, r), s in shares.items()
                 # a "ball" that changes nothing would make the calculation loop for ever
                 if (l, w, r) != (0, 0, 0))


@lru_cache(maxsize=None)
def chance_by_outcomes(runs_needed: int, balls_left: int, wickets_left: int, outcomes: tuple) -> float:
    """Exact win chance if every remaining ball is an average death-over ball.

    Try each possible next ball, and ask the same question again for what is left.
    """
    if runs_needed <= 0:
        return 1.0
    if balls_left == 0 or wickets_left == 0:
        return 0.0
    total = sum(share for *_, share in outcomes)
    return sum(
        share * chance_by_outcomes(runs_needed - runs, balls_left - legal, wickets_left - wicket, outcomes)
        for legal, wicket, runs, share in outcomes
    ) / total


def chase_probability(bundle: dict, states: pd.DataFrame) -> np.ndarray:
    """Win probability for each row of `states` (needs the FEATURES columns).

    The main model decides until the last over. Then the ball-by-ball estimate takes over
    gradually: one sixth of the answer with 6 balls left, all of it on the last ball.
    Fading it in avoids a sudden jump between the two methods.
    """
    p = bundle["model"].predict_proba(states[FEATURES])[:, 1]
    late = states["balls_left"].between(1, LAST_OVER).to_numpy()
    if late.any():
        rows = states.loc[late, ["runs_needed", "balls_left", "wickets_left"]].astype(int)
        by_outcomes = np.array([
            chance_by_outcomes(runs, balls, wickets, bundle["ball_outcomes"])
            for runs, balls, wickets in rows.itertuples(index=False)
        ])
        weight = (LAST_OVER + 1 - rows["balls_left"].to_numpy()) / LAST_OVER
        p[late] = weight * by_outcomes + (1 - weight) * p[late]
    return p
