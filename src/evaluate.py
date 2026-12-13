# src/evaluate.py
# Checks whether the model can be trusted, and explains what drives it.
# Uses the model trained on older seasons only, judged on the two test seasons.
# Run "python src/evaluate.py" from the project root (after src/train.py).
import sys
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")   # draw straight to a file, no window needed
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.features import FEATURES, LABEL, state_to_features
from src.last_over import LAST_OVER, chase_probability
from src.paths import FIGURES_DIR, MODELS_DIR, PROCESSED_DIR
from src.train import plot_calibration, split_by_season

BLUE, GRID, MUTED = "#2a78d6", "#e4e3df", "#6b6a66"


def load_model(name="eval_model"):
    """The saved bundle: the main model plus the last-over ball outcomes."""
    return joblib.load(MODELS_DIR / f"{name}.joblib")


def load_test():
    """Test-season balls with the model's probability in `p_chase`."""
    return pd.read_parquet(PROCESSED_DIR / "test_predictions.parquet")


def chance(model, *state) -> float:
    """Win probability for (runs_needed, balls_left, wickets_left, target)."""
    return float(chase_probability(model, state_to_features(*state))[0])


# --- Accuracy by stage of the innings -------------------------------------------------

def accuracy_by_over(test):
    """Share of balls where the model picked the eventual winner, by overs remaining."""
    return (
        test.assign(
            overs_left=np.ceil(test["balls_left"] / 6).astype(int),
            correct=(test["p_chase"] >= 0.5).astype(int) == test[LABEL],
        )
        .groupby("overs_left")["correct"].mean()
        .sort_index(ascending=False)
    )


def plot_accuracy_by_over(test, path):
    accuracy = accuracy_by_over(test)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(accuracy.index, accuracy * 100, "o-", color=BLUE, linewidth=2, markersize=6)
    ax.axhline(50, color=MUTED, linewidth=1, linestyle="--")
    ax.text(20, 51, "coin toss", color=MUTED, va="bottom")
    ax.set(title="The model picks the winner more often as the chase goes on",
           xlabel="Overs remaining", ylabel="Correct winner picked (%)", ylim=(40, 100))
    # Comfortable wins finish early, so far fewer matches are left in the last over.
    last_over = test.loc[test["balls_left"] <= 6, "match_id"].nunique()
    ax.annotate(f"only {last_over} of {test['match_id'].nunique()} matches\nreach the last over", (1, accuracy.loc[1] * 100), xytext=(1, 68),
                ha="right", color=MUTED, fontsize=9, arrowprops={"arrowstyle": "-", "color": MUTED})
    ax.set_xticks([20, 15, 10, 5, 1])
    ax.invert_xaxis()   # so time runs left to right
    ax.grid(axis="y", color=GRID)
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# --- Common-sense checks --------------------------------------------------------------

# (description, (runs needed, balls left, wickets left, target), lowest allowed, highest allowed)
# 60 off 60 goes up to 0.99 because real PSL chases in that position were won 16 times out of 17.
SANITY_CASES = [
    ("need 1 off 6, 5 wickets left", (1, 6, 5, 170), 0.95, 1.00),
    ("need 40 off 6, 2 wickets left", (40, 6, 2, 170), 0.00, 0.05),
    ("need 60 off 60, 8 wickets left", (60, 60, 8, 170), 0.60, 0.99),
]


def sanity_table(model):
    rows = []
    for text, state, low, high in SANITY_CASES:
        p = chance(model, *state)
        rows.append({"situation": text, "win_prob": round(p, 3), "allowed": f"{low:.2f} to {high:.2f}",
                     "ok": low <= p <= high})
    return pd.DataFrame(rows)


def runs_curve(model, balls_left, wickets_left, target=170):
    """Win probability as runs_needed grows (every 3rd value, for speed), all else fixed."""
    states = pd.concat([state_to_features(r, balls_left, wickets_left, target) for r in range(1, target + 1, 3)])
    return chase_probability(model, states)


def is_monotonic(model):
    """Needing more runs must never raise the chance of winning."""
    return all(
        (np.diff(runs_curve(model, balls, wickets)) <= 1e-9).all()
        for balls in (6, 30, 60, 100) for wickets in (2, 5, 9)
    )


# --- Smoothness -----------------------------------------------------------------------

def dot_ball_jumps(test):
    """How far the probability moves on each dot ball, in percentage points."""
    same_match = test["match_id"] == test["match_id"].shift()
    # delivery_idx must go up by 1: otherwise a wide came in between and added runs.
    no_extras_between = test["delivery_idx"] - test["delivery_idx"].shift() == 1
    dot = (test["runs_total"] == 0) & (test["is_wicket"] == 0)
    jumps = test.assign(p_before=test["p_chase"].shift(),
                        jump=(test["p_chase"] - test["p_chase"].shift()) * 100)
    return jumps[same_match & no_extras_between & dot]


def smoothness_table(test, n=3):
    ids = test["match_id"].drop_duplicates().sample(n, random_state=42)
    jumps = dot_ball_jumps(test)
    worst = jumps.loc[jumps["jump"].abs().groupby(jumps["match_id"]).idxmax()].set_index("match_id").loc[ids]
    return worst[["date", "batting_team", "runs_needed", "balls_left", "wickets_left", "p_before", "p_chase", "jump"]]


# --- Where the model was badly wrong --------------------------------------------------

def worst_mistakes(test, n=10):
    """Most confident wrong calls, one per match.

    Neighbouring balls look alike, so without "one per match" a single
    surprising finish would fill the whole table.
    """
    table = test.assign(
        confidence=test["p_chase"].where(test["p_chase"] >= 0.5, 1 - test["p_chase"]),
        wrong=(test["p_chase"] >= 0.5).astype(int) != test[LABEL],
        defending_team=test["team1"].where(test["team1"] != test["batting_team"], test["team2"]),
    )
    table = table[table["wrong"]].sort_values("confidence", ascending=False).drop_duplicates("match_id")
    return table[["date", "batting_team", "defending_team", "target", "runs_needed", "balls_left",
                  "wickets_left", "p_chase", "winner"]].head(n).reset_index(drop=True)


# --- SHAP: which inputs push the prediction up or down --------------------------------

def shap_values(bundle, background, rows):
    """SHAP values in log-odds: positive pushes towards a chase win, negative towards a loss.

    Works for the scaled logistic regression and for tree models. Explains the main model
    only, not the last-over blend.
    """
    model = bundle["model"]
    if hasattr(model, "named_steps"):
        scaler, logreg = model[0], model[-1]
        explainer = shap.LinearExplainer(logreg, scaler.transform(background[FEATURES]))
        values = explainer(scaler.transform(rows[FEATURES]))
    else:
        values = shap.TreeExplainer(model)(rows[FEATURES])
        if values.values.ndim == 3:   # random forests return one set per class
            values = values[:, :, 1]
    # Show real cricket numbers (e.g. 45 runs) in the plots, not scaled ones.
    values.data = rows[FEATURES].to_numpy()
    values.feature_names = FEATURES
    return values


def shap_ranking(values):
    """Average size of each feature's push, biggest first."""
    return pd.Series(np.abs(values.values).mean(axis=0), index=FEATURES).sort_values(ascending=False)


def plot_shap(values, path, kind):
    if kind == "summary":
        shap.plots.beeswarm(values, max_display=len(FEATURES), show=False)
        # A few hopeless last-ball situations reach -80 and would squash everything else.
        plt.gca().set_xlim(-8, 6)
        plt.gca().set_xlabel("Push on the prediction (log-odds): left = towards a loss, right = towards a win\n"
                             "Axis cut at -8; a few hopeless last-over situations lie further left")
    else:
        shap.plots.waterfall(values, max_display=len(FEATURES), show=False)
    plt.gcf().savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close("all")


def biggest_swing(test):
    """Row number of the test ball that moved the probability most, before the last over.

    The last over is left out because SHAP can't explain the blended part.
    """
    change = test.groupby("match_id")["p_chase"].diff().abs()
    return int(change[test["balls_left"] > LAST_OVER].idxmax())


def main():
    model, test = load_model(), load_test()
    train, _, _ = split_by_season(pd.read_parquet(PROCESSED_DIR / "chase_features.parquet"))

    plot_calibration(test[LABEL], test["p_chase"], "PitchPulse", FIGURES_DIR / "calibration.png")
    accuracy = accuracy_by_over(test)
    plot_accuracy_by_over(test, FIGURES_DIR / "accuracy_by_over.png")
    print("Accuracy by overs remaining:", (accuracy.loc[[20, 15, 10, 5, 1]] * 100).round(1).to_dict())

    for name in ("eval_model", "win_model"):
        m = load_model(name)
        table = sanity_table(m)
        print(f"\nSanity cases ({name}):\n{table.to_string(index=False)}")
        assert table["ok"].all(), "A common-sense case failed"
        assert is_monotonic(m), "Needing more runs raised the win probability"
        print("More runs needed never raises the probability: True")

    print("\nLargest dot-ball jump in 3 matches (percentage points):")
    print(smoothness_table(test).round(3).to_string(index=False))
    jumps = dot_ball_jumps(test)
    print(f"All {test['match_id'].nunique()} test matches: typical {jumps['jump'].abs().median():.1f}, "
          f"largest {jumps['jump'].abs().max():.1f}, above 10 points: {(jumps['jump'].abs() > 10).mean():.2%} of dot balls")
    print(jumps.loc[jumps["jump"].abs().nlargest(5).index,
                    ["date", "batting_team", "runs_needed", "balls_left", "wickets_left", "p_before", "p_chase"]].round(3).to_string(index=False))

    print("\nMost confident wrong calls (one per match):")
    print(worst_mistakes(test).round(3).to_string(index=False))

    values = shap_values(model, train, test)
    print("\nMean |SHAP| per feature:\n" + shap_ranking(values).round(3).to_string())
    plot_shap(values, FIGURES_DIR / "shap_summary.png", "summary")
    row = biggest_swing(test)
    print("\nBiggest single-ball swing:\n" + test.loc[[row - 1, row], ["date", "batting_team", "batter", "bowler",
          "runs_total", "is_wicket", "runs_needed", "balls_left", "wickets_left", "p_chase", "winner"]].to_string(index=False))
    plot_shap(values[row], FIGURES_DIR / "shap_waterfall.png", "waterfall")


if __name__ == "__main__":
    main()
