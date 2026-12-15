# eval/ground_truth.py
# Works out the correct answer to every eval question straight from the data files and the model,
# WITHOUT the chat tools, and writes it into eval/questions.jsonl. No number is typed by hand.
# If a tool and this file disagree, one of them has a bug: tests/test_eval.py checks they agree.
#
#   python -m eval.ground_truth
import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from src import predict
from src.paths import PROCESSED_DIR, REPORTS_DIR

QUESTIONS = Path(__file__).with_name("questions.jsonl")
PCT, RATE = 0.6, 0.06            # an answer may round 43.3% to 43%, or 9.53 an over to 9.5


def value(what, number, tolerance=0.0):
    return {"what": what, "value": round(float(number), 2), "tolerance": tolerance}


# --- The data, read directly -------------------------------------------------------------------

@lru_cache(maxsize=1)
def chases() -> pd.DataFrame:
    """One row per full 20-over chase (the matches the model learned from): who chased, the target, the result."""
    balls = pd.read_parquet(PROCESSED_DIR / "chase_features.parquet")
    m = balls.groupby("match_id").first().reset_index()
    return m.assign(venue=m["venue"].replace(predict.VENUE_ALIASES))


@lru_cache(maxsize=1)
def deliveries() -> pd.DataFrame:
    """Every ball of every match, with the phase worked out here from the over number."""
    balls = pd.read_parquet(PROCESSED_DIR / "chat_balls.parquet")
    phase = pd.cut(balls["over"], [-1, 5, 15, 99], labels=["powerplay", "middle", "death"]).astype(str)
    return balls.assign(phase=phase)


def win_pct(chase_won) -> float:
    return 100 * chase_won.mean()


def record(team, matches):
    """Wins and matches for one team."""
    played = matches[(matches["team1"] == team) | (matches["team2"] == team)]
    return (played["winner"] == team).sum(), len(played)


# --- The model, asked directly -----------------------------------------------------------------

def chance(runs_needed, balls_left, wickets_left, target, **recent) -> float:
    return 100 * predict.win_prob_state(runs_needed, balls_left, wickets_left, target, **recent)


def fewest_runs(runs_needed, balls_left, wickets_left, target, overs, threshold, lost):
    """Smallest runs-per-over (0-20) that leaves the chance at `threshold` % or more after `overs` overs,
    losing `lost` wickets. The runs of the last 12 balls follow the same rule as the What-If page:
    two overs at that rate, or for a one-over plan, that over plus one at the current rate."""
    done_balls = 120 - balls_left
    current_rate = (target - runs_needed) * 6 / max(done_balls, 1)
    for runs in range(21):
        left = runs_needed - runs * overs
        recent = runs * 2.0 if overs >= 2 else runs + current_rate
        if chance(left, balls_left - 6 * overs, wickets_left - lost, target,
                  runs_last12=min(recent, target - left), wkts_last12=lost) >= threshold:
            return runs
    return None


def what_matters_most() -> list:
    """The model's average push from each group of inputs, over every ball it learned from, in %."""
    from src.features import FEATURES
    from src.what_if import FEATURE_GROUPS
    scaler, logreg = predict.load_bundle()["model"]
    balls = pd.read_parquet(PROCESSED_DIR / "chase_features.parquet", columns=FEATURES)
    pushes = pd.DataFrame(logreg.coef_[0] * scaler.transform(balls), columns=FEATURES)
    size = {name: pushes[cols].sum(axis=1).abs().mean() for name, cols in FEATURE_GROUPS.items()}
    total = sum(size.values())
    return sorted(((name, 100 * s / total) for name, s in size.items()), key=lambda item: -item[1])


# --- One function per question: returns (values, words that must appear) -----------------------------

def d01():
    return [value("matches in the data", deliveries()["match_id"].nunique())], []


def d02():
    return [value("chase win %", win_pct(chases()["chase_won"]), PCT)], []


def d03():
    big = chases()[chases()["target"] >= 180]
    return [value("chase win % at 180+", win_pct(big["chase_won"]), PCT), value("chases of 180+", len(big))], []


def d04():
    by_ground = chases().groupby("venue")["chase_won"].mean().sort_values(ascending=False)
    return [value("best ground's chase win %", 100 * by_ground.iloc[0], PCT)], [by_ground.index[0].split()[0]]


def d05():
    wins, played = record("Lahore Qalandars", chases())
    return [value("wins", wins), value("matches", played)], []


def d06():
    theirs = chases()[chases()["batting_team"] == "Karachi Kings"]
    return [value("chase win %", win_pct(theirs["chase_won"]), PCT)], []


def d07():
    m = chases()
    both = m[m["team1"].isin(["Islamabad United", "Peshawar Zalmi"]) & m["team2"].isin(["Islamabad United", "Peshawar Zalmi"])]
    return [value("matches", len(both)), value("Islamabad wins", (both["winner"] == "Islamabad United").sum()),
            value("Peshawar wins", (both["winner"] == "Peshawar Zalmi").sum())], []


def d08():
    b = deliveries()
    b = b[b["is_clean"] & (b["innings"] == 2) & (b["phase"] == "death")]
    return [value("run rate", b["runs_total"].sum() * 6 / b["is_legal"].sum(), RATE)], []


def d09():
    b = deliveries()
    own = b[(b["innings"] == 2) & (b["batter"] == "Babar Azam")]
    return [value("strike rate", 100 * own["runs_batter"].sum() / (own["is_wide"] == 0).sum(), PCT)], []


def d10():
    b = deliveries()
    own = b[(b["bowler"] == "Shaheen Shah Afridi") & (b["phase"] == "death")]
    return [value("economy", own["runs_bowler"].sum() * 6 / own["is_legal"].sum(), RATE)], []


def d11():
    wickets = deliveries().groupby("bowler")["bowler_wicket"].sum().sort_values(ascending=False)
    return [value("wickets", wickets.iloc[0])], [wickets.index[0]]


def d12():
    wins, _ = record("Multan Sultans", chases()[chases()["season"] == "2021"])
    return [value("wins", wins)], []


def m01():
    return [value("win %", chance(35, 18, 4, 170), PCT)], []


def m02():
    return [value("win %", chance(80, 42, 7, 200), PCT)], []


def m03():
    return [value("win %", chance(12, 6, 3, 170), PCT)], []     # no target given: the app assumes 170


def m04():
    from src.what_if import next_ball
    return [value("win % after a six", 100 * next_ball(30, 12, 5, 160)["Six"], PCT)], []


def m05():
    top = what_matters_most()[0]
    return [value("share of the biggest input", top[1], PCT)], [top[0].split()[0]]


def m06():
    return [value("win %", chance(70, 48, 6, 185), PCT)], []


def plan(runs_needed, balls_left, wickets_left, target, overs, threshold, lost=(0, 1, 2)):
    return [value(f"runs per over, {w} wickets lost",
                  fewest_runs(runs_needed, balls_left, wickets_left, target, overs, threshold, w)) for w in lost]


def s01():
    return plan(62, 36, 6, 180, 3, 50), []


def s02():
    return plan(45, 24, 5, 165, 2, 60), []


def s03():
    return plan(90, 48, 7, 190, 4, 40), []


def s04():
    return plan(20, 12, 2, 170, 1, 50, lost=(0,)), []


def s05():
    return [value("win % now", chance(160, 84, 9, 210), PCT), *plan(160, 84, 9, 210, 3, 50, lost=(0,))], []


def metrics():
    return json.loads((REPORTS_DIR / "metrics.json").read_text(encoding="utf-8"))


def p01():
    final = metrics()["final_model"]
    return [value("accuracy %", 100 * final["accuracy"], PCT)], []


def p02():
    return [value("test matches", metrics()["test_matches"])], metrics()["test_seasons"]


def p03():
    return [], []


def p04():
    return [], ["Cricsheet"]


# --- Write the answers into the questions file ----------------------------------------------------

def main():
    lines = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]
    for q in lines:
        if q["category"] == "trick":
            continue
        values, words = globals()[q["id"]]()
        q["expected_values"], q["expected_words"] = values, words
        print(f"{q['id']}: " + ", ".join(f"{v['what']} = {v['value']}" for v in values) + (f"  words {words}" if words else ""))
    QUESTIONS.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in lines), encoding="utf-8")
    print(f"Wrote the expected answers for {len(lines)} questions to {QUESTIONS.name}.")


if __name__ == "__main__":
    main()
