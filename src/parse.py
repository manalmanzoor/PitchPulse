# src/parse.py
# Reads every PSL match JSON file and builds one ball-by-ball table.
import json
import sys
from pathlib import Path

import pandas as pd

# "python src/parse.py" only puts src/ on the import path, so add the project root too.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.paths import PROCESSED_DIR, RAW_DIR

NOT_OUT_KINDS = {"retired hurt", "retired not out"}   # these don't count as wickets

def parse_match(path):
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    info = m["info"]
    outcome = info.get("outcome", {})
    match_id = Path(path).stem
    rows = []
    for inn_no, inn in enumerate(m["innings"], start=1):
        if inn.get("super_over"):
            continue
        legal = 0
        for over in inn.get("overs", []):
            for d in over["deliveries"]:
                extras = d.get("extras", {})
                is_legal = "wides" not in extras and "noballs" not in extras
                legal += is_legal
                wkts = [w for w in d.get("wickets", []) if w["kind"] not in NOT_OUT_KINDS]
                rows.append({
                    "match_id": match_id,
                    "season": str(info.get("season")),
                    "date": info["dates"][0],
                    "venue": info.get("venue"),
                    "team1": info["teams"][0], "team2": info["teams"][1],
                    "innings": inn_no,
                    "batting_team": inn["team"],
                    "over": over["over"],
                    "legal_balls": legal,
                    "is_legal": int(is_legal),
                    "batter": d["batter"], "bowler": d["bowler"],
                    "runs_total": d["runs"]["total"],
                    "is_wicket": int(len(wkts) > 0),
                    "target": inn.get("target", {}).get("runs"),
                    "target_overs": inn.get("target", {}).get("overs"),
                    "winner": outcome.get("winner"),
                    "method": outcome.get("method"),
                    "result": outcome.get("result"),
                })
    return rows

if __name__ == "__main__":
    files = sorted((RAW_DIR / "psl_json").glob("*.json"))
    print("Files found:", len(files))
    rows = [r for f in files for r in parse_match(f)]
    balls = pd.DataFrame(rows)
    balls.to_parquet(PROCESSED_DIR / "balls.parquet", index=False)
    print("Table shape:", balls.shape)
    print("Matches:", balls["match_id"].nunique())
    print(balls.head())
