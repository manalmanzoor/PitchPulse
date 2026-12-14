# src/build_artifacts.py
# Works out everything the app shows in advance, so pages open quickly.
# Run "python src/build_artifacts.py" again after changing the data or the model,
# otherwise the app keeps showing the old results.
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import predict
from src.features import build_matches
from src.parse import NOT_OUT_KINDS
from src.paths import PROCESSED_DIR, RAW_DIR

# Dismissals that count for the bowler. Run-outs, for example, do not.
BOWLER_WICKETS = {"caught", "bowled", "lbw", "caught and bowled", "stumped", "hit wicket"}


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


def _ball_details(path) -> list:
    """Who scored the runs and who got out, for every delivery of one raw match file."""
    innings = json.loads(path.read_text(encoding="utf-8"))["innings"]
    rows = []
    for inn in innings:
        if inn.get("super_over"):
            continue
        for over in inn.get("overs", []):
            for ball in over["deliveries"]:
                runs, extras = ball["runs"], ball.get("extras", {})
                out = [w for w in ball.get("wickets", []) if w["kind"] not in NOT_OUT_KINDS]
                kind = out[0]["kind"] if out else None
                rows.append({
                    "match_id": path.stem, "batter": ball["batter"], "runs_total": runs["total"],
                    "runs_batter": runs["batter"],
                    # Byes, leg-byes and penalty runs are not the bowler's fault.
                    "runs_bowler": runs["total"] - sum(extras.get(k, 0) for k in ("byes", "legbyes", "penalty")),
                    "is_wide": int("wides" in extras),
                    "is_boundary": int(runs["batter"] in (4, 6) and not runs.get("non_boundary", False)),
                    "wicket_kind": kind,
                    "player_out": out[0]["player_out"] if out else None,
                    "bowler_wicket": int(kind in BOWLER_WICKETS),
                })
    return rows


def build_chat_balls(balls, curves) -> pd.DataFrame:
    """balls.parquet plus the details the chat assistant needs for player statistics."""
    files = sorted((RAW_DIR / "psl_json").glob("*.json"))
    details = pd.DataFrame([row for path in files for row in _ball_details(path)])

    # Both tables are read from the same files in the same order, so row 1 goes with row 1.
    # Stop if that is ever not true (for example after downloading newer raw files).
    shared = ["match_id", "batter", "runs_total"]
    if not details[shared].reset_index(drop=True).equals(balls[shared].reset_index(drop=True).astype(details[shared].dtypes)):
        raise ValueError("The raw files don't match balls.parquet. Run python src/parse.py first.")
    df = pd.concat([balls.reset_index(drop=True), details.drop(columns=shared)], axis=1)

    df["bowling_team"] = df["team1"].where(df["batting_team"] != df["team1"], df["team2"])
    df["phase"] = pd.cut(df["over"], [-1, 5, 15, 99], labels=["powerplay", "middle", "death"]).astype(str)
    matches = build_matches(balls)
    df["is_clean"] = df["match_id"].isin(matches.loc[matches["is_clean"], "match_id"])

    # How far each ball moved the chase. Empty for first innings: the model only knows chases.
    df["delivery_idx"] = df.groupby(["match_id", "innings"]).cumcount()
    wpa = curves.loc[curves["batter"].notna(), ["match_id", "delivery_idx", "wpa"]].assign(innings=2)
    df = df.merge(wpa, on=["match_id", "innings", "delivery_idx"], how="left", validate="one_to_one")
    return df.drop(columns=["target", "target_overs", "method", "result", "legal_balls", "delivery_idx"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # the Windows console can't print "→" otherwise
    artifacts = build_all()
    if (RAW_DIR / "psl_json").exists():      # the raw files are not in git
        artifacts["chat_balls"] = build_chat_balls(
            pd.read_parquet(PROCESSED_DIR / "balls.parquet"), artifacts["all_curves"])
    else:
        print("No raw files found, so chat_balls.parquet was left as it is.\n")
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
