# src/build_artifacts.py
# Works out everything the app shows in advance, so pages open quickly.
# Run "python src/build_artifacts.py" again after changing the data or the model,
# otherwise the app keeps showing the old results.
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import predict
from src.paths import PROCESSED_DIR


def build_all() -> dict:
    """Always compute from the raw table and the model, never from older saved files."""
    balls = pd.read_parquet(PROCESSED_DIR / "balls.parquet")
    curves = predict.build_curves(balls)
    matches = predict.build_match_index(balls)
    players = predict.build_player_impact(curves)
    return {
        "all_curves": curves,
        "turning_points_all": predict.rank_turning_points(curves, per_match=10),
        "matches_index": matches,
        "venue_stats": predict.build_venue_stats(matches),
        "player_impact_batters": players["batters"],
        "player_impact_bowlers": players["bowlers"],
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # the Windows console can't print "→" otherwise
    artifacts = build_all()
    for name, table in artifacts.items():
        path = PROCESSED_DIR / f"{name}.parquet"
        table.to_parquet(path, index=False)
        print(f"{name:24} {len(table):6} rows  {path.stat().st_size / 1024:6.0f} KB")

    print("\nBiggest turning points in PSL chases:")
    for t in artifacts["turning_points_all"].head(5).itertuples():
        print(f"  {t.date} {t.team1} vs {t.team2} | {t.description} | won by {t.winner}")
    for role in ("batters", "bowlers"):
        print(f"\nTop 5 {role} by total WPA (chases only):")
        print(artifacts[f"player_impact_{role}"].head(5).round(2).to_string(index=False))
