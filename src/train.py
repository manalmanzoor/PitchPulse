# src/train.py
# Trains three models on older seasons, tests them on the two newest seasons,
# then retrains the winner on every clean match for the app.
# Run "python src/train.py" from the project root (takes about 15 minutes).
# "python src/train.py --blend-only" redoes just the quick last-over step.
import json
import sys
import time
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")   # draw straight to a file, no window needed
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold, RandomizedSearchCV, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.features import FEATURES, LABEL, season_order
from src.last_over import LAST_OVER, ball_outcomes, chase_probability
from src.paths import FIGURES_DIR, MODELS_DIR, PROCESSED_DIR, REPORTS_DIR

SEED = 42
N_TEST_SEASONS = 2
PHASES = {0: "powerplay", 1: "middle", 2: "death"}

# Cricket logic the model must respect, in FEATURES order: more runs needed can only
# hurt the chase (-1); more balls or wickets left can only help (+1); 0 = learn freely.
MONOTONE = (-1, 1, 1, 0, 0, 0, 0, 0, 0, 0)


def group_folds(df):
    """5 folds where all balls of a match stay together.

    Balls from one match are near-copies of each other. Splitting them would let the
    model "remember" the match and make the score look better than it really is.
    """
    return list(GroupKFold(n_splits=5).split(df, df[LABEL], groups=df["match_id"]))


def split_by_season(df):
    """Newest seasons are the test set: predict the future from the past."""
    test_seasons = season_order(df)[-N_TEST_SEASONS:]
    is_test = df["season"].isin(test_seasons)
    return df[~is_test].reset_index(drop=True), df[is_test].reset_index(drop=True), test_seasons


def score(y, p, df):
    """All metrics for one set of predictions. Lower log loss and Brier are better."""
    result = {
        "log_loss": log_loss(y, p),
        "brier": brier_score_loss(y, p),
        "roc_auc": roc_auc_score(y, p),
        "accuracy": accuracy_score(y, p >= 0.5),
    }
    for number, name in PHASES.items():
        mask = (df["phase"] == number).to_numpy()
        result[f"accuracy_{name}"] = accuracy_score(y[mask], p[mask] >= 0.5)
    last5 = (df["balls_left"] <= 30).to_numpy()
    result["accuracy_last_5_overs"] = accuracy_score(y[last5], p[last5] >= 0.5)
    return {k: round(float(v), 4) for k, v in result.items()}


def tune(estimator, grid, n_iter, train, folds):
    """Try random settings and keep the one with the best log loss across the folds."""
    search = RandomizedSearchCV(
        estimator, grid, n_iter=n_iter, scoring="neg_log_loss", cv=folds,
        n_jobs=-1, random_state=SEED,
    )
    search.fit(train[FEATURES], train[LABEL])
    return search.best_estimator_, search.best_params_, -search.best_score_


def fit_candidates(train, folds):
    """Fit the three models on the training seasons. Returns {name: (model, params, cv_log_loss)}."""
    candidates = {}

    logreg = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, random_state=SEED))
    cv_loss = -cross_val_score(logreg, train[FEATURES], train[LABEL], cv=folds, scoring="neg_log_loss").mean()
    candidates["Logistic Regression"] = (logreg.fit(train[FEATURES], train[LABEL]), {}, cv_loss)

    # Inside the search each model uses one core, because the search itself uses them all.
    candidates["Random Forest"] = tune(
        RandomForestClassifier(n_estimators=400, min_samples_leaf=50, n_jobs=1, random_state=SEED),
        {"min_samples_leaf": [20, 50, 100, 200, 400], "max_depth": [4, 6, 8, 12, None]},
        15, train, folds,
    )
    candidates["XGBoost"] = tune(
        XGBClassifier(eval_metric="logloss", monotone_constraints=MONOTONE, n_jobs=1, random_state=SEED),
        {
            "max_depth": [3, 4, 5, 6],
            "learning_rate": [0.01, 0.02, 0.03, 0.05, 0.1],
            "n_estimators": [200, 300, 400, 600, 800],
            "min_child_weight": [1, 5, 10, 20],
            "subsample": [0.7, 0.8, 0.9, 1.0],
            "colsample_bytree": [0.7, 0.8, 0.9, 1.0],
        },
        25, train, folds,
    )
    return candidates


def calibrated(model, df):
    """Wrap a model so "70%" really means 70%, learning the correction from held-out matches."""
    wrapper = CalibratedClassifierCV(clone(model), method="isotonic", cv=group_folds(df))
    return wrapper.fit(df[FEATURES], df[LABEL])


def plot_calibration(y, p, name, path):
    actual, predicted = calibration_curve(y, p, n_bins=10)
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.plot([0, 1], [0, 1], "--", color="#6b6a66", linewidth=1, label="Perfect")
    ax.plot(predicted, actual, "o-", color="#2a78d6", linewidth=2, markersize=7, label=name)
    ax.set(title="When the model says X%, how often does the chase win?",
           xlabel="Predicted win probability", ylabel="Actual share of chases won", xlim=(0, 1), ylim=(0, 1))
    ax.title.set_fontsize(10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def add_last_over_blend():
    """Add the last-over estimate (src/last_over.py) to the saved models and score it.

    The test version only counts ball outcomes from the training seasons, so the
    test matches stay unseen.
    """
    chase = pd.read_parquet(PROCESSED_DIR / "chase_features.parquet")
    balls = pd.read_parquet(PROCESSED_DIR / "balls.parquet")
    train, test, _ = split_by_season(chase)

    bundles = {}
    for name, seen in [("eval_model", train), ("win_model", chase)]:
        path = MODELS_DIR / f"{name}.joblib"
        bundles[name] = joblib.load(path)
        bundles[name]["ball_outcomes"] = ball_outcomes(balls, seen["match_id"].unique())
    y = test[LABEL].to_numpy()
    before = bundles["eval_model"]["model"].predict_proba(test[FEATURES])[:, 1]
    after = chase_probability(bundles["eval_model"], test)
    late = (test["balls_left"] <= LAST_OVER).to_numpy()

    metrics_path = REPORTS_DIR / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    metrics["final_model"] = {"name": f"{metrics['best_model']} + last-over blend", **score(y, after, test)}
    metrics["last_over"] = {
        label: {"log_loss": round(float(log_loss(y[late], p[late])), 4),
                "brier": round(float(brier_score_loss(y[late], p[late])), 4),
                "accuracy": round(float(accuracy_score(y[late], p[late] >= 0.5)), 4)}
        for label, p in [("without_blend", before), ("with_blend", after)]
    }
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    bundles["win_model"]["test_metrics"] = metrics["final_model"]
    for name, bundle in bundles.items():
        joblib.dump(bundle, MODELS_DIR / f"{name}.joblib", compress=3)
    test.assign(p_chase=after).to_parquet(PROCESSED_DIR / "test_predictions.parquet", index=False)
    print("\nFinal model on the test seasons:", metrics["final_model"])
    print("Last over only:", metrics["last_over"])


def main():
    start = time.time()
    chase = pd.read_parquet(PROCESSED_DIR / "chase_features.parquet")
    train, test, test_seasons = split_by_season(chase)
    assert set(train["match_id"]).isdisjoint(test["match_id"])
    print(f"Train: {train['match_id'].nunique()} matches | Test: {test['match_id'].nunique()} matches {test_seasons}")

    y_test = test[LABEL].to_numpy()
    candidates = fit_candidates(train, group_folds(train))

    results, probabilities, models = {}, {}, {}
    for name, (model, params, cv_loss) in candidates.items():
        models[name] = model
        probabilities[name] = model.predict_proba(test[FEATURES])[:, 1]
        results[name] = {"cv_log_loss": round(float(cv_loss), 4),
                         **score(y_test, probabilities[name], test), "params": params}

    # Calibrate only the best raw model, and keep it only if it wins on the test seasons.
    best_raw = min(results, key=lambda n: results[n]["log_loss"])
    cal_name = f"{best_raw} (calibrated)"
    models[cal_name] = calibrated(models[best_raw], train)
    probabilities[cal_name] = models[cal_name].predict_proba(test[FEATURES])[:, 1]
    results[cal_name] = {"cv_log_loss": None, **score(y_test, probabilities[cal_name], test),
                         "params": results[best_raw]["params"]}

    best = min(results, key=lambda n: results[n]["log_loss"])

    # Reference point: always predicting the average chase win rate, ignoring the match.
    constant = np.full(len(test), train[LABEL].mean())
    baseline = {"log_loss": round(float(log_loss(y_test, constant)), 4),
                "brier": round(float(brier_score_loss(y_test, constant)), 4),
                "accuracy": round(float(accuracy_score(y_test, constant >= 0.5)), 4)}

    metrics = {
        "best_model": best,
        "test_seasons": test_seasons,
        "train_matches": int(train["match_id"].nunique()),
        "test_matches": int(test["match_id"].nunique()),
        "total_matches": int(chase["match_id"].nunique()),
        "test_balls": len(test),
        "always_guess_average": baseline,
        "models": results,
    }
    (REPORTS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    table = pd.DataFrame(results).T.drop(columns="params").sort_values("log_loss")
    print("\nTest-season results (sorted by log loss, lower is better):")
    print(table.to_string())
    print("\nAlways guessing the average:", baseline)
    print("Best settings:", results[best]["params"])
    print("Chosen model:", best)

    plot_calibration(y_test, probabilities[best], best, FIGURES_DIR / "calibration.png")

    # Phase 4 judges the model on seasons it has never seen, so keep the version
    # trained on the training seasons only, separate from the final app model.
    joblib.dump({"model": models[best], "features": FEATURES, "model_name": best},
                MODELS_DIR / "eval_model.joblib", compress=3)

    # Final app model: same settings, but learning from every clean match.
    if best == cal_name:
        final = calibrated(models[best_raw], chase)
    else:
        final = clone(models[best]).fit(chase[FEATURES], chase[LABEL])
    joblib.dump({
        "model": final, "features": FEATURES, "model_name": best,
        "trained_on_matches": int(chase["match_id"].nunique()),
        "test_metrics": {k: v for k, v in results[best].items() if k != "params"},
        "sklearn_version": sklearn.__version__, "xgboost_version": xgboost.__version__,
    }, MODELS_DIR / "win_model.joblib", compress=3)
    add_last_over_blend()
    print(f"Saved models/win_model.joblib ({time.time() - start:.0f}s)")


if __name__ == "__main__":
    if "--blend-only" in sys.argv:
        add_last_over_blend()
    else:
        main()
