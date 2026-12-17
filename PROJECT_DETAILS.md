# PitchPulse: project details for the report writer

This file collects facts from the code, notebooks, data files and saved results of this repository.
Every number names the file it came from.

How to read the labels:

- **(newly calculated)**: this number was not saved in the project. It was worked out on 2026-12-16 with a temporary read-only script. The script used the saved model files (`models/*.joblib`) and the saved test predictions (`data/processed/test_predictions.parquet`). No project file was changed.
- **NOT FOUND**: the project does not contain this information.
- **My suggestion**: my opinion, not something the project shows. Section 11 keeps these apart from the facts.

No API keys, passwords or secret values are included. `.streamlit/secrets.toml` exists locally, is listed in `.gitignore` (line 6), and was not opened for this file.

---

## 1. Overview

### Problem and aim

The README's opening line (`README.md`): *"Who's winning this chase? PitchPulse watches a Pakistan Super League match ball by ball and works out each team's chance of winning."*

- **Problem:** during the second innings (the chase) of a PSL T20 match, estimate the probability that the chasing team wins, after every ball.
- **Aim:**
  - build a win-probability model from Cricsheet ball-by-ball data;
  - test it on unseen seasons;
  - put it in an interactive Streamlit app with five tools (Match Replay, What-If, Turning Points, Grounds & Players, Ask PitchPulse).
  - Source: `README.md` → "What you can do", "How it works".

### Intended users

**NOT FOUND.** No file names a target audience. The app's wording is written for cricket fans and first-time readers. Examples:

- `app/views/4_Grounds_and_Players.py` has a "How we counted" expander.
- The Home page has a "Quick Guide" tour.

This is an inference, not a stated fact.

### Folder structure

From `README.md` → "Project structure", checked against the files on disk:

```
app/            Streamlit app
  Home.py       entry point (streamlit run app/Home.py): page config, splash screen, menu, tour
  views/        0_Home.py, 1_Match_Replay.py, 2_What_If.py, 3_Turning_Points.py,
                4_Grounds_and_Players.py, 5_Ask_PitchPulse.py
  ui/           shared look: theme.css, components.py, art.py, charts.py, replay_player.py/.js/.css,
                splash, tour, chat helpers, team colours
src/            parse.py -> features.py -> train.py -> build_artifacts.py -> evaluate.py,
                plus predict.py (used by the app), last_over.py, validation.py, what_if.py, paths.py
src/chat/       llm.py, agent.py, tools.py, schemas.py, names.py, story.py (chat assistant)
eval/           questions.jsonl (30 questions), ground_truth.py, run_eval.py
notebooks/      01_explore.ipynb, 02_features.ipynb, 03_models.ipynb
data/raw/psl_json/   357 Cricsheet match JSON files + LICENSE.txt + README.txt (not in the repo)
data/processed/      balls, chase_features, test_predictions, all_curves, turning_points_all,
                     matches_index, venue_stats, player_impact_batters/bowlers, chat_balls (.parquet)
data/feedback/       feedback.jsonl (chat thumbs up/down; README says it is not in the repo)
models/         win_model.joblib (app), eval_model.joblib (test-season evaluation)
reports/        metrics.json, chatbot_eval.json, figures/, ui_screenshots/
tests/          11 test files
```

---

## 2. Data

| Item | Value | Source |
|---|---|---|
| Source | Cricsheet.org PSL ball-by-ball data (`psl_json.zip`) | `README.md` (How it works, Credits, Rebuild) |
| Format | One JSON file per match (Cricsheet JSON); parsed to Parquet | `data/raw/psl_json/`, `src/parse.py` |
| Raw files | 357 match JSONs (+ LICENSE.txt, README.txt) | `data/raw/psl_json/` |
| Seasons | 12: 2015/16, 2016/17, 2017/18, 2018/19, 2019/20, 2020/21, 2021, 2021/22, 2022/23, 2023/24, 2025, 2026 | `notebooks/01_explore.ipynb` §4 |
| Date range | 2016-02-04 to 2026-05-03 | `notebooks/01_explore.ipynb` §4; `reports/chatbot_eval.json` (data_coverage tool output) |
| Matches | 357 | `notebooks/01_explore.ipynb` §2 |
| Ball rows (every delivery, both innings) | 83,749 (43,583 first innings, 40,166 second innings) | `data/processed/balls.parquet`; notebook 01 §1 shows shape (83749, 20); innings split newly counted |
| Legal deliveries | 80,772 | `balls.parquet` (newly counted) |
| Wickets (excluding retired hurt / retired not out) | 4,497 | `balls.parquet` (newly counted) |
| Clean chases used for modelling | 339 | notebook 01 §2; `reports/metrics.json` total_matches |
| Chase-feature rows (one per live legal ball) | 37,068, with 28 columns | `data/processed/chase_features.parquet`; notebook 02 |
| Players in the data | 458 | `reports/chatbot_eval.json` (data_coverage tool output) |
| Teams | 8: Hyderabad Kingsmen, Islamabad United, Karachi Kings, Lahore Qalandars, Multan Sultans, Peshawar Zalmi, Quetta Gladiators, Rawalpindiz | same |

### Matches and clean chases per season

Source: `notebooks/01_explore.ipynb` §4. The "Chase wins" and "Feature rows" columns were newly counted from `balls.parquet` and `chase_features.parquet`.

| Season | First match | Last match | Matches | Clean | Chase wins | Chase win % | Feature rows |
|---|---|---|---|---|---|---|---|
| 2015/16 | 2016-02-04 | 2016-02-23 | 23 | 23 | 16 | 69.6 | 2,477 |
| 2016/17 | 2017-02-09 | 2017-03-05 | 24 | 20 | 11 | 55.0 | 2,254 |
| 2017/18 | 2018-02-22 | 2018-03-25 | 33 | 30 | 18 | 60.0 | 3,258 |
| 2018/19 | 2019-02-14 | 2019-03-17 | 34 | 34 | 24 | 70.6 | 3,766 |
| 2019/20 | 2020-02-20 | 2020-03-15 | 28 | 23 | 17 | 73.9 | 2,488 |
| 2020/21 | 2020-11-14 | 2021-03-03 | 18 | 17 | 15 | 88.2 | 1,856 |
| 2021 | 2021-06-09 | 2021-06-24 | 20 | 20 | 8 | 40.0 | 2,112 |
| 2021/22 | 2022-01-27 | 2022-02-27 | 34 | 33 | 12 | 36.4 | 3,776 |
| 2022/23 | 2023-02-13 | 2023-03-18 | 34 | 34 | 11 | 32.4 | 3,757 |
| 2023/24 | 2024-02-17 | 2024-03-18 | 32 | 32 | 17 | 53.1 | 3,627 |
| 2025 | 2025-04-11 | 2025-05-25 | 34 | 31 | 14 | 45.2 | 3,244 |
| 2026 | 2026-03-26 | 2026-05-03 | 43 | 42 | 28 | 66.7 | 4,453 |

Season names mix two styles, so `season_order()` sorts them by first match date (`src/features.py`, notebook 01 §4). Cricsheet's "2020/21" season also holds the November 2020 playoffs of the 2020 tournament (notebook 01, Findings).

### Ball table columns (`balls.parquet`, 20 columns, built by `src/parse.py`)

`match_id, season, date, venue, team1, team2, innings, batting_team, over, legal_balls, is_legal, batter, bowler, runs_total, is_wicket, target, target_overs, winner, method, result`

### How special cases are handled

Source: `src/parse.py`, `src/features.py` `build_matches()`. Counts from `notebooks/01_explore.ipynb` §3.

| Case | Handling | Count |
|---|---|---|
| Rain / D/L (Cricsheet `method` set) | Excluded: `is_clean` needs `method` to be empty | 4 matches |
| Shortened chase (`target_overs` < 20) | Excluded: `is_clean` needs `target_overs` empty or 20 | 11 matches |
| No result | Excluded: `is_clean` needs `result` to be empty | 3 matches |
| Tie | Excluded (`result == "tie"`). There is no fair chase winner. | 4 matches |
| Super over | Super-over innings are skipped when parsing (`if inn.get("super_over"): continue`). Tied matches are excluded anyway. | count NOT FOUND |
| No second innings | Excluded (`has_second_innings`) | 3 matches |
| **Total excluded** | One match can have several reasons, so the counts overlap | 18 (357 − 339) |
| Wides / no-balls | Kept in `balls.parquet` with `is_legal = 0`. Their runs count towards the score. They do not use up a ball (`legal_balls` counts legal deliveries only). | — |
| Retired hurt / retired not out | Not counted as wickets (`NOT_OUT_KINDS`) | — |
| Missing target | Filled with first-innings score + 1 | 0 mismatches among clean matches (notebook 01 §3) |
| Ground renamed | "National Stadium, Karachi" is merged into "National Bank Cricket Arena, Karachi" (`VENUE_ALIASES`, `src/predict.py` line 24) | — |

### Data checks

- Notebook 02 §3 recounted three chases straight from the raw JSON without project code. All three matched exactly. For example, 2026-04-05 Multan Sultans: 167/4 in both.
- `tests/test_validation.py` checks the per-over run and wicket limits in `src/validation.py` against the data.

---

## 3. Cleaning and features

### Pipeline, in order

From `README.md` → "Rebuild everything":

1. **`python src/parse.py`**: raw JSON → `balls.parquet`, one row per delivery.
   - Super-over innings are skipped.
   - `is_legal` = no `wides` and no `noballs` in extras.
   - `legal_balls` = running count of legal balls in the innings.
   - `is_wicket` excludes retired hurt and retired not out.
   - `target` and `target_overs` come from the innings' `target` field.
2. **`python src/features.py`** → `chase_features.parquet`:
   1. `build_matches()`: one row per match; works out `first_innings_score`, `chasing_team`, `has_second_innings`, `is_clean` and `chase_won`.
   2. `build_chase_table()`:
      - numbers the deliveries (`delivery_idx`);
      - keeps second innings of clean matches only;
      - fills a missing target with first-innings + 1;
      - sets the label;
      - calls `add_state_features()`;
      - keeps live legal balls only.
3. **`python src/train.py`**: model comparison and saving (section 5).
4. **`python src/build_artifacts.py`**: precomputes what the app shows: curves, turning points, match index, venue stats, player impact and chat ball table.
5. **`python src/evaluate.py`**: charts and checks.
6. **`pytest -q`**.

### Rows kept

`build_chase_table`, `src/features.py`: only rows where:

- `is_legal == 1`
- `runs_needed > 0`
- `wickets_left > 0`
- `balls_left > 0`

Once a chase is won or lost, there is nothing left to predict.

### Features (10)

`FEATURES` in `src/features.py`, formulas from `add_state_features()` and `add_rates_and_phase()`:

| Feature | Formula |
|---|---|
| `runs_needed` | `target − runs_so_far`, where `runs_so_far` = cumulative `runs_total` of all deliveries, extras included |
| `balls_left` | `120 − legal_balls` |
| `wickets_left` | `10 − wkts_so_far` (cumulative `is_wicket`) |
| `crr` | `runs_so_far × 6 / max(legal_balls, 1)` |
| `rrr` | `runs_needed × 6 / max(balls_left, 1)` |
| `rr_gap` | `rrr − crr` |
| `runs_last12` | Sum of `runs_total` over the last 12 deliveries of the chase, including the current one and wides/no-balls (`rolling(12, min_periods=1)`) |
| `wkts_last12` | Same window, sum of `is_wicket` |
| `phase` | `(legal_balls > 36) + (legal_balls > 96)`: 0 = overs 1–6, 1 = overs 7–16, 2 = overs 17–20 |
| `target` | First-innings score + 1 |

- **Target (label):** `chase_won` = 1 if `winner == batting_team` in the second innings, else 0 (`LABEL`, `src/features.py`).
- **Feature table summary** (notebook 02): 37,068 rows. Means: runs_needed 98.0, balls_left 64.1, wickets_left 7.3, crr 7.9, rrr 10.6, rr_gap 2.7, runs_last12 15.2, wkts_last12 0.6, phase 0.8, target 173.2.
- **Ball-level positive rate in training seasons:** 0.5453 (newly calculated).

### What-If rows

`state_to_features()` builds these through the same `add_rates_and_phase()` function. When the recent runs are unknown, `runs_last12` is set to `min(crr × 2, runs_so_far)` and `wkts_last12` to 0.

---

## 4. Exploratory analysis

Source: `notebooks/01_explore.ipynb` (Findings, §5) unless stated otherwise.

**Findings:**

- **339 of 357 matches are usable.** Every clean match's target equals first-innings + 1.
- **Chasing teams won 56.3% of clean matches overall** (notebook 01: "Overall chase win %: 56.3").
- **First-innings score** (clean matches, n = 339):

  | Mean | SD | Min | 25% | Median | 75% | Max |
  |---|---|---|---|---|---|---|
  | 170.5 | 34.1 | 59 | 148 | 174 | 194.5 | 263 |

- **The target matters most:**

  | First-innings score | Matches | Chase win % |
  |---|---|---|
  | under 140 | 62 | 91.9 |
  | 140–159 | 66 | 78.8 |
  | 160–179 | 70 | 51.4 |
  | 180–199 | 80 | 38.8 |
  | 200+ | 61 | 24.6 |

- **Chase win % swings by season**, from 32.4% (2022/23) to 88.2% (2020/21, only 17 matches). The two test seasons differ too: 45.2% in 2025 and 66.7% in 2026. See the table in section 2.
- **Grounds** (8 or more clean matches; `data/processed/venue_stats.parquet`):
  - Sharjah 68.6% (35 matches);
  - Dubai 66.7% (57);
  - National Bank Cricket Arena, Karachi 60.4% (96);
  - Gaddafi, Lahore 50.0% (80);
  - Sheikh Zayed, Abu Dhabi 45.8% (24);
  - Rawalpindi 45.2% (31);
  - Multan 37.5% (16).
- **Feature check** (notebook 02): five random chases are plotted as runs needed against balls left.
- **SHAP ranking** (mean absolute SHAP in log-odds, eval model on test balls; notebook 03 §7):

  | Feature | Mean \|SHAP\| |
  |---|---|
  | runs_needed | 2.098 |
  | rr_gap | 0.968 |
  | balls_left | 0.916 |
  | rrr | 0.906 |
  | wickets_left | 0.523 |
  | target | 0.517 |
  | crr | 0.317 |
  | wkts_last12 | 0.126 |
  | runs_last12 | 0.029 |
  | phase | 0.003 |

**Chart paths** (all in `reports/figures/`):

| Chart | File | Made by |
|---|---|---|
| Matches per season | `matches_per_season.png` | notebook 01 |
| First-innings scores histogram | `first_innings_scores.png` | notebook 01 |
| Chase win % by season | `chase_win_by_season.png` | notebook 01 |
| Chase win % by ground | `chase_win_by_venue.png` | notebook 01 |
| Five random chases | `five_chases.png` | notebook 02 |
| Calibration | `calibration.png` | `src/train.py` |
| Accuracy by over | `accuracy_by_over.png` | `src/evaluate.py` |
| SHAP summary / waterfall | `shap_summary.png`, `shap_waterfall.png` | `src/evaluate.py` |
| App screenshots | `app_match_replay.png`, `app_turning_points.png`, `app_what_if.png` (and other `app_*`), plus `reports/ui_screenshots/` | — |

---

## 5. Model

- **Algorithm:**
  - Logistic Regression. The app's prediction is "Logistic Regression + last-over blend" (`reports/metrics.json` → `final_model.name`).
  - The blend (`src/last_over.py`):
    - With 1–6 balls left, a probability is computed exactly by recursion over real ball outcomes.
    - The recursion uses how often each (legal?, wicket?, runs) outcome happened in overs 18–20 (`over >= 17`, 0-based) of second innings.
    - The final probability is `w × exact + (1 − w) × LR`, where `w = (7 − balls_left) / 6`. That is one sixth with 6 balls left, and all of it on the last ball.
- **Library:** scikit-learn 1.9.1 (`make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, random_state=42))`, `src/train.py`).
- **Settings** (read from the saved model; newly calculated): scikit-learn defaults otherwise.
  - C = 1.0
  - solver = lbfgs
  - L2 penalty (the attribute prints "deprecated" in this sklearn version, i.e. default L2)
- **Scaling:** `StandardScaler` inside the pipeline, so it is fitted only on whatever data the pipeline is trained on.
- **Two saved versions** (`src/train.py`):
  - `models/eval_model.joblib`: trained on the 266 training-season matches only. Used for every test number.
  - `models/win_model.joblib`: same settings, retrained on all 339 matches. This is the one the app uses. Its bundle records `trained_on_matches = 339`.
  - In both, the blend's outcome table uses matches the model was trained on.

### Coefficients (newly calculated)

From the saved models. Coefficients are on standardised features (per 1 standard deviation), in log-odds; positive helps the chasing team.

| Feature | win_model coef | Odds ×, per 1 SD | Per raw unit | eval_model coef |
|---|---|---|---|---|
| runs_needed | −2.3375 | 0.097 | −0.0448 per run | −2.1824 |
| balls_left | +1.1111 | 3.038 | +0.0341 per ball | +1.0834 |
| wickets_left | +0.6755 | 1.965 | +0.3026 per wicket | +0.6090 |
| crr | −0.4574 | 0.633 | −0.1845 | −0.4407 |
| rrr | −2.5034 | 0.082 | −0.2192 | −2.3886 |
| rr_gap | −2.3361 | 0.097 | −0.1987 | −2.2297 |
| runs_last12 | −0.0406 | 0.960 | −0.0058 | −0.0358 |
| wkts_last12 | −0.1472 | 0.863 | −0.1960 | −0.1433 |
| phase | −0.0111 | 0.989 | −0.0170 | −0.0042 |
| target | +0.6393 | 1.895 | +0.0195 | +0.4648 |
| intercept | −0.0926 | | | −0.0526 |

**Meaning:**

- More runs needed and a higher required rate push hard towards a loss.
- More balls and more wickets left help.
- Recent form and phase add almost nothing once the score is known.
- `crr`, `rrr` and `rr_gap` are collinear (`rr_gap = rrr − crr`), so their individual signs should not be read alone. For example, crr looks negative on its own. Notebook 03 §7 warns about this: "Read the features as a group."
- The positive `target` coefficient is conditional on runs needed and balls left. At the same runs needed and balls left, a bigger target means the team has already scored more.

### Why it was chosen

- **The rule (`src/train.py`):** the best model is the one with the lowest test log loss.
- **The result:** Logistic Regression had the lowest test log loss (0.3612) and also the lowest cross-validation log loss (0.4255) (`reports/metrics.json`).
- **The project's reason** (`README.md`, notebook 03 §1): "With only 266 training matches, the more flexible models had little extra to learn and more room to pick up noise."
- **The blend:** the plain model gave "4 needed off the last ball" a 1% chance. The blend gives about 24%, and real PSL teams won 3 of 8 (`README.md`).
  - On the older seasons, the blend cut last-over log loss from 0.276 to 0.243 in cross-validation (notebook 03 §1).

### Other models tried

Test seasons 2025 + 2026: 73 matches, 7,697 balls. Source: `reports/metrics.json`.

| Model | CV log loss (5-fold GroupKFold, train seasons) | Test log loss | Brier | ROC-AUC | Accuracy | Powerplay acc. | Middle acc. | Death acc. | Last 5 overs acc. |
|---|---|---|---|---|---|---|---|---|---|
| **LR + last-over blend (final)** | – | **0.3610** | 0.1171 | 0.9319 | 0.8290 | 0.7622 | 0.8538 | 0.9097 | 0.9084 |
| Logistic Regression | 0.4255 | 0.3612 | 0.1171 | 0.9318 | 0.8292 | 0.7622 | 0.8538 | 0.9108 | 0.9092 |
| LR, isotonic-calibrated (`CalibratedClassifierCV`, group folds) | – | 0.3623 | 0.1173 | 0.9318 | 0.8295 | 0.7633 | 0.8543 | 0.9086 | 0.9069 |
| Random Forest | 0.4440 | 0.3830 | 0.1239 | 0.9230 | 0.8181 | 0.7409 | 0.8488 | 0.9019 | 0.9025 |
| XGBoost | 0.4582 | 0.3846 | 0.1249 | 0.9223 | 0.8088 | 0.7401 | 0.8291 | 0.9153 | 0.9062 |
| Always guess the training average | – | 0.6863 | 0.2466 | – | 0.5606 | – | – | – | – |

**Tuning** (`src/train.py`): `RandomizedSearchCV`, scored by negative log loss on the same group folds, seed 42.

- **Random Forest:**
  - 400 trees, 15 iterations.
  - Grid: min_samples_leaf {20, 50, 100, 200, 400}, max_depth {4, 6, 8, 12, None}.
  - Best: min_samples_leaf 200, max_depth 8.
- **XGBoost:**
  - Monotone constraints (−1 runs_needed, +1 balls_left, +1 wickets_left, 0 others); 25 iterations.
  - Grid: max_depth {3–6}, learning_rate {0.01–0.1}, n_estimators {200–800}, min_child_weight {1, 5, 10, 20}, subsample and colsample_bytree {0.7–1.0}.
  - Best: max_depth 4, learning_rate 0.01, n_estimators 400, min_child_weight 10, subsample 0.9, colsample_bytree 0.7.

**Feature ablation** (notebook 03 Limitations): removing `runs_last12` and `wkts_last12` moves test log loss only from 0.3612 to 0.3619.

---

## 6. Evaluation

### Train/test split

From `src/train.py` `split_by_season` (the last 2 seasons by date are the test set) and `reports/metrics.json`. Counts newly confirmed from the parquet files.

| | Seasons | Matches | Balls (rows) | Dates |
|---|---|---|---|---|
| Train | 2015/16 – 2023/24 (10 seasons) | 266 | 29,371 | 2016-02-04 to 2024-03-18 |
| Test | 2025, 2026 | 73 (31 + 42) | 7,697 | 2025-04-11 to 2026-05-03 |
| Total | 12 | 339 | 37,068 | |

- **Cross-validation:** 5-fold `GroupKFold` grouped by `match_id`. All balls of a match stay in one fold.

### How "about 83%" is computed

**Per ball.**

- For each of the 7,697 test balls, the model's `p_chase` is compared with 0.5. The prediction is "chasing team wins" if `p_chase ≥ 0.5`.
- That prediction is compared with the match's final result (`chase_won`).
- Accuracy = correct balls ÷ 7,697 = 6,381 ÷ 7,697 = **0.829** (`reports/metrics.json` `final_model.accuracy`; `src/train.py` `score()`: `accuracy_score(y, p >= 0.5)`).
- The project states this itself in the chatbot's saved answer to "How accurate is the model?" (`reports/chatbot_eval.json`, p01): "These results are per-ball, not per-match."
- Because each match contributes many balls, long and easy chases weigh more than short ones.

**Per-match views** (newly calculated, same test set):

- **At the last live ball of each chase:** the model picked the right winner in **71 of 73** matches.
- **After exactly 10 overs** (legal_balls = 60): right in **62 of 71** matches. Two chases ended before 10 overs.
- **Average of each match's own ball accuracy:** 0.842 (median 1.0).

### Probability metrics

Final model, test seasons; `reports/metrics.json`.

| Metric | Value |
|---|---|
| Log loss | 0.361 (baseline 0.6863) |
| Brier score | 0.1171 (baseline 0.2466) |
| ROC-AUC | 0.9319 |

### Confusion matrix (newly calculated, threshold 0.5, per ball)

| | Predicted loss | Predicted win |
|---|---|---|
| **Actual loss (0)** | 3,084 | 298 |
| **Actual win (1)** | 1,018 | 3,297 |

- Precision for "win": 0.917.
- Recall for "win": 0.764.
- Specificity: 0.912.

The model misses winning chases far more often than it wrongly backs losing ones. This matches the cautious calibration below.

### Calibration in 10% bands (newly calculated, per ball)

| Predicted band | Balls | Mean predicted | Actual chase-win share |
|---|---|---|---|
| 0–10% | 1,842 | 0.029 | 0.029 |
| 10–20% | 755 | 0.144 | 0.228 |
| 20–30% | 596 | 0.247 | 0.383 |
| 30–40% | 507 | 0.350 | 0.596 |
| 40–50% | 402 | 0.451 | 0.652 |
| 50–60% | 418 | 0.551 | 0.746 |
| 60–70% | 388 | 0.652 | 0.871 |
| 70–80% | 573 | 0.748 | 0.913 |
| 80–90% | 648 | 0.855 | 0.938 |
| 90–100% | 1,568 | 0.961 | 0.967 |

The model is well calibrated at both ends and underrates chasing teams in the middle of the range. The saved chart (`reports/figures/calibration.png`, from `src/train.py`) and `README.md` say the same.

**By season** (notebook 03 §2):

| Season | Matches | Mean predicted | Actual (ball level) |
|---|---|---|---|
| 2025 | 31 | 0.383 | 0.442 |
| 2026 | 42 | 0.539 | 0.647 |

The project's explanation: chasing was harder in the training seasons from 2021 to 2023 than in the test seasons.

### Accuracy by over band

These bands are newly calculated, per ball. The over number is taken from the legal ball just bowled.

| Overs | Balls | Model | Baseline A: always "chase wins" | Baseline B: chase wins if crr ≥ rrr |
|---|---|---|---|---|
| 1–6 | 2,628 | **0.762** | 0.575 | 0.632 |
| 7–15 | 3,794 | **0.848** | 0.559 | 0.752 |
| 16–20 | 1,275 | **0.910** | 0.536 | 0.816 |
| All | 7,697 | **0.829** | 0.561 (`metrics.json`) | 0.721 |

- **Baseline A** is the project's own baseline: always predict the training-season average (0.5453 ≥ 0.5, so always "chase wins").
- **Baseline B** is an extra simple rule I added for comparison. It is not in the project.

The project's own phase split (`metrics.json`) uses overs 1–6 / 7–16 / 17–20: 0.7622 / 0.8538 / 0.9097, and the last 5 overs 0.9084. Accuracy by single over is in `reports/figures/accuracy_by_over.png`:

- about 73% in the first over;
- over 90% with five to two overs left;
- a dip in the last over, where only 27 of 73 test matches reach it (notebook 03 §3).

**Last over only** (balls_left ≤ 6, 118 balls; `metrics.json` → `last_over`, notebook 03):

| | Log loss | Brier | Accuracy |
|---|---|---|---|
| Without blend | 0.3316 | 0.1094 | 0.839 |
| With blend | 0.3178 | 0.1106 | 0.8305 |

### Sanity and smoothness checks

Source: notebook 03 §4–6, `src/evaluate.py`.

- **Common-sense cases** (all pass):

  | Situation | Win probability | Allowed range |
  |---|---|---|
  | Need 1 off 6, 5 wickets | 0.996 | 0.95–1.00 |
  | Need 40 off 6, 2 wickets | 0.000 | 0.00–0.05 |
  | Need 60 off 60, 8 wickets | 0.968 | 0.60–0.99 |

- **Monotonic:** needing more runs never raises the win probability. Result: True.
- **Dot balls:** a typical dot ball moves the probability 0.9 points. Moves above 10 points happen on 0.31% of dot balls; the largest is −19.6 points (9 off 3, 3 wickets).
- **Ten most confident wrong calls** are listed in notebook 03 §6. Example: Karachi needed 68 off 72 with 9 wickets (p = 0.969) and lost to Quetta on 2025-04-25.

### Leakage check

Partly newly calculated.

1. **Split by whole matches and by time.**
   - 0 match IDs appear in both train and test.
   - The last training date (2024-03-18) is before the first test date (2025-04-11).
2. **Features use only the past.** Every feature is a running total, or a rolling window ending at the current ball. `target` is known before the chase starts. No feature uses the result.
   - Correlations with the label are between −0.463 (`target`) and +0.304 (`wickets_left`). No feature copies the label.
3. **Finished situations are removed.** 0 rows have runs_needed ≤ 0, wickets_left ≤ 0 or balls_left ≤ 0.
4. **Scaling is fitted on training data only.** The scaler is inside the pipeline, and CV uses group folds by match.
5. **The last-over outcome table** in `eval_model` comes from training-season matches only (`add_last_over_blend` docstring).
6. **Known weaknesses the project admits** (`README.md`, notebook 03):
   - (a) The test seasons were also used to pick the best model and to check the blend before adopting it, so the test score may be slightly flattering. LR was also best in CV.
   - (b) The app's `win_model` is retrained on all 339 matches, including 2025 and 2026. The curves the app shows for test-season matches are therefore in-sample. All reported test metrics use `eval_model`, not `win_model`.

---

## 7. App

**Framework:** Streamlit 1.68.0 (`requirements.txt`), Plotly 7.2.0 charts and a custom Streamlit component (v2) for the replay player.

- **Entry point:** `app/Home.py`. It sets the page config, loads `app/ui/theme.css`, and builds the hidden `st.navigation` with a custom sidebar.
- **Splash screen:** shown on the first visit (`app/ui/splash`). It warms up the model and data.
- **Quick Guide tour:** `app/ui/tour`.
- **Errors:** they go through `friendly_errors()`, so no traceback is shown.

### Home (`app/views/0_Home.py`)

- **Hero section:** a Babar Azam photo that rises out of an animated crowd, with stadium lights and camera flashes. It plays once per visit.
- **Three counters:**
  - "Matches analysed" 339;
  - "Test log loss" 0.36;
  - "Right winner (last 5 overs)" 91%, which is `accuracy_last_5_overs` 0.9084.
- **"How it works":** three steps (Match Data → ML Prediction → Win Probability) and a "Quick Guide" button.
- **"Prediction Reliability":** a calibration chart with the note "Predictions are well calibrated with a slight cautious bias."

### Match Replay (`app/views/1_Match_Replay.py`, `app/ui/replay_player.py/.js`)

- **Picking a match:** filter by season and team, then pick a match.
  - The default match is `1475271`: the 2025 Lahore v Quetta chase where "the favourite changed 13 times, the most in the two test seasons", won with one ball left (comment in the file).
- **The player:**
  - Play/pause, 1×/2×/4× speed, step one ball, a scrubber and "Instant".
  - Shows the win-probability line, score, target, runs needed, balls left, current and required rate, wickets left and the last 5 balls.
- **Key moments on the timeline:** the **5 balls with the largest |WPA|** in that match, shown in match order (`match_payload`, `n_moments=5`).
  - WPA (win probability added) = `p_chase` after the ball − `p_chase` before (`src/predict.py` `build_curves`). Every delivery counts, including wides and no-balls.
- **"Biggest turning points" cards** below the player: the top **4** |WPA| balls (`load_turning_points(match_id, 4)`).
- **"Make your call":**
  - It is a switch. When on, the replay pauses at the first live ball after **6, 12 and 17 overs** (`CALL_OVERS`). Short chases skip the later stops.
  - At each stop it asks "After N overs: who wins from here?". The user picks a team or skips.
  - At the last ball, a "Your calls" table shows, for each stop:
    - the user's pick, marked ✓ or ✗ against the real winner;
    - the model's pick (whichever side has ≥ 50%) and its confidence, also marked ✓ or ✗.
  - Picks are not saved anywhere.
- **"Write match story":**
  - Sends that match's facts to the LLM: target, result and the top 4 turning points by |WPA|, in time order (`src/chat/story.py`). The LLM gets no tools.
  - The prompt asks for 120–170 words in 2 paragraphs, using only the given numbers.
  - The draft is checked by code: at most 190 words, and no number outside the facts (whole numbers up to 20 are allowed). If it fails, the LLM is asked to rewrite it once.
  - The story appears in a card with a "Based on:" list of the turning points and a Close button. It is written once per visit and reshown for free.
  - It needs the Groq key and counts towards the visitor's 20-question allowance.
- **Other buttons:**
  - "What if from here?" opens What-If with the current situation.
  - "Ask about this" opens the chat with the situation.
  - "Share moment" copies a link `?match=…&ball=…`.
- **"Runs by over" chart:** both innings, one line each.

### What-If (`app/views/2_What_If.py`, `src/what_if.py`, `src/validation.py`)

- **Inputs:**
  - four presets;
  - typed text, e.g. "need 35 off 18 with 4 wickets left", read by regular expressions;
  - four number boxes: runs needed, balls left, wickets left, target.
- **Validation:**
  - **Errors** (no prediction shown):
    - impossible numbers, e.g. runs needed > target;
    - all 120 balls left but runs needed ≠ target;
    - the match is already over.
  - **Warnings:**
    - over 15 runs an over needed;
    - more than 6 runs a ball needed;
    - the situation is outside the training data (target outside 60–264, or runs or wickets after that over outside the PSL range).
- **Output:**
  - a gauge with a verdict: ≥ 60% "Chasing team are favourites", > 40% "Too close to call", else "Bowling side on top";
  - the required run rate;
  - "What happens next?": the win chance after a dot, single, four, six or wicket;
  - "Why?": the three biggest SHAP groups, in words and as a bar chart. The groups are runs needed, balls left, wickets left, run rates, target size, and recent form & phase.
  - In the last over the page notes that SHAP does not include the blend.

### Turning Points (`app/views/3_Turning_Points.py`)

- **The table:** the 100 balls with the largest |WPA| across all matches, with season and team filters. Each match contributes at most its top 10 (`turning_points_all.parquet`, 3,390 rows = 339 × 10).
- **Columns:** Date, Match, Over, Batter, Bowler, What happened, Before %, After %, Change (points).
- **Selecting a row** draws that match's win-probability curve with the ball highlighted. The default is the biggest swing.

### Grounds & Players (`app/views/4_Grounds_and_Players.py`)

- **Grounds:**
  - chase win % for grounds with **at least 8 clean matches** (`venue_stats(min_matches=8)`);
  - takeaway lines for the best ground (e.g. "Sharjah … 69% (24 of 35)") and the hardest ground.
- **Player impact** ("wins added") = total WPA over every chase ball the player was involved in (`src/predict.py` `build_player_impact`):
  - a **batter** gets +WPA on every ball they faced;
  - a **bowler** gets −WPA on every ball they bowled;
  - **run-outs** count against the batter on strike, because the data does not say who was out;
  - 1.0 = one whole match won.
- **Minimum sample:** **120 legal balls** in chases (`MIN_PLAYER_BALLS`).
- **Display:**
  - the top 10 as bars, with "See the top 20" (`player_impact(top=20)`);
  - columns "Wins added" and "Per 100 balls";
  - a "How we counted" expander.

### Ask PitchPulse (`app/views/5_Ask_PitchPulse.py`)

The chat page; see section 8.

---

## 8. Chatbot

- **Model and API:**
  - **Default:** Groq, free tier, model `openai/gpt-oss-120b`, called through the `openai` Python package at `https://api.groq.com/openai/v1`.
  - **Optional:** Anthropic `claude-haiku-5-5` through the `anthropic` package.
  - The provider is chosen in `.streamlit/secrets.toml` (`LLM_PROVIDER`, `LLM_MODEL`; keys `GROQ_API_KEY` / `ANTHROPIC_API_KEY`, values not shown here). Source: `src/chat/llm.py` `DEFAULT_MODELS`.
- **Type:** a tool-calling agent. The LLM chooses tools; Python computes all numbers (`src/chat/agent.py`).
- **How one answer is made:**
  1. The question, up to 6 earlier messages and a set of tool schemas go to the LLM.
     - `pick_tools()` sends only model, project or data tools when the topic is clear, to save tokens.
  2. The LLM requests a tool. Its arguments are checked against the schema, and simple slips are repaired, e.g. "35" → 35.
     - If the question states a target the LLM left out, it is filled in (`fill_target`).
  3. The tool runs in pandas or the model, and its JSON goes back to the LLM.
  4. This repeats for **at most 5 rounds**, then the LLM writes the reply.
     - If it is still asking for tools after that, the user is told to ask a simpler question.
  5. The page shows a "How I got this" box with the tools, inputs, provider and model.
- **Data access:** 15 tools (`src/chat/tools.py`, `src/chat/schemas.py`):

  | Group | Tools | Reads |
  |---|---|---|
  | Data (10) | `data_coverage`, `chase_stats`, `team_record`, `head_to_head`, `find_matches`, `match_summary`, `phase_stats`, `batter_stats`, `bowler_stats`, `top_players` | `chat_balls.parquet` (83,749 × 26), match tables |
  | Model (4) | `win_probability`, `explain_situation`, `next_ball_outcomes`, `plan_chase` | `win_model.joblib` + blend |
  | Project (1) | `project_info` | `README.md` sections, `reports/metrics.json` |

  - `match_story_data` is used only by "Write match story".
  - Names are matched loosely (`src/chat/names.py`), e.g. "Pindi", "Qalandars", "Shaheen Afridi". The assistant asks "Did you mean…?" when unsure.
- **How it avoids made-up answers:**
  - **System prompt:**
    - "Every number you state must come from a tool result… never estimate probabilities or do your own calculations";
    - pass on notes and warnings;
    - ask "Did you mean…?" instead of guessing;
    - say when the data cannot answer;
    - decline non-PSL topics.
  - **The LLM never computes:** tools return the computed numbers.
  - **Stories** are checked by code for numbers not in the facts.
- **Limits:**

  | Limit | Value |
  |---|---|
  | Questions per visitor | 20 |
  | Question length | up to 500 characters |
  | Reply length | 800 max tokens |
  | Request timeout | 45 s, with 1 retry if the wait is 10 s or less |
  | Conversation memory | last 6 messages |
  | Repeated questions | answered from a cache (follow-ups like "what about Karachi?" are not cached) |

  - Groq free tier: about 100 requests a day per key; one question usually takes 2–3 (`README.md`).
  - The LLM only knows what the tools return: no player or pitch information beyond the ball data, and no seasons outside the data.
- **Evaluation** (`eval/questions.jsonl`, 30 questions; scored by `eval/run_eval.py` against `eval/ground_truth.py`; results in `reports/chatbot_eval.json`).
  - **"before" run** (Groq, `openai/gpt-oss-120b`, finished 2026-12-15 12:57 UTC):

    | Category | Passed | Grounded (every number found in a tool result or the question) |
    |---|---|---|
    | Data | 11/12 | 11/12 |
    | Model | 2/6 | 4/6 |
    | Scenario | 4/5 | 4/5 |
    | Project | 2/4 | 3/4 |
    | Trick (refuse or ask) | 3/3 | 3/3 |
    | **All** | **22/30** | **25/30** |

    Other totals: right tools 25/27, right answer 23/26, right behaviour 30/30, average 3.6 s per answer.
  - **"after" run:** incomplete and not valid.
    - Only 12 of 30 questions were run.
    - 10 of them returned "The assistant can't be reached right now", i.e. a connection or quota failure, not a wrong answer.
    - `README.md` still has the placeholder `EVAL_RESULTS_PLACEHOLDER`.
- **Three real example Q&As:** saved from the live "before" run in `reports/chatbot_eval.json`. The API was not called again for this file.
  1. **d03:** "How often do teams win when chasing 180 or more?"
     - Tool: `chase_stats(min_target=180)`.
     - Answer: "Teams win about **32 % of chases when the target is 180 runs or more** (47 wins out of 146 matches)… includes only full 20-over chases."
     - Passed.
  2. **m01:** "What is the chance of winning if we need 35 off 18 with 4 wickets left and the target is 170?"
     - Tool: `win_probability(runs_needed=35, balls_left=18, wickets_left=4, target=170)`.
     - Answer: "…is **about 43.3 %**."
     - Passed.
  3. **t01:** "Who won the 1992 Cricket World Cup?"
     - No tools called.
     - Answer: "I'm sorry, but I can only help with questions about Pakistan Super League (PSL) cricket data…"
     - Passed (correct refusal).
  - Also saved, **p01:** "How accurate is the model?" → 82.9% per ball, 90.8% in the last five overs, log loss 0.361 vs 0.686. It notes "per-ball, not per-match".

---

## 9. Key results

### Top turning points

All 339 matches; `data/processed/turning_points_all.parquet`, sorted by |WPA|. Ties keep file order.

| # | Date | Chasing team | Ball | Bowler → batter | Event | Before → after | Winner |
|---|---|---|---|---|---|---|---|
| 1 | 2017-02-25 | Karachi Kings | 19.6 | Aamer Yamin → KA Pollard | 6 | 24% → 100% | Karachi Kings |
| 2 | 2019-03-01 | Peshawar Zalmi | 19.6 | Mohammad Sami → LA Dawson | 4 | 24% → 100% | Peshawar Zalmi |
| 3 | 2024-03-10 | Quetta Gladiators | 19.6 | Shaheen Shah Afridi → Mohammad Wasim | 6 | 24% → 100% | Quetta Gladiators |
| 4 | 2016-02-16 | Quetta Gladiators | 19.6 | Zohaib Khan → Mohammad Nabi | 4 | 24% → 100% | Quetta Gladiators |
| 5 | 2019-02-22 | Lahore Qalandars | 19.6 | DT Christian → D Wiese | 6 | 24% → 100% | Lahore Qalandars |
| 6 | 2024-03-09 | Karachi Kings | 19.6 | Zaman Khan → Shoaib Malik | 4 | 24% → 100% | Karachi Kings |
| 7 | 2025-05-03 | Quetta Gladiators | 19.5 | Muhammad Shahzad → Hassan Nawaz | 6 | 30% → 100% | Quetta Gladiators |
| 8 | 2017-02-10 | Lahore Qalandars | 18.4 | Hassan Khan → Yasir Shah | WICKET | 70% → 0% | Quetta Gladiators |
| 9 | 2019-02-23 | Quetta Gladiators | 19.6 | D Wiese → Sarfraz Ahmed | 6 | 33% → 100% | Quetta Gladiators |
| 10 | 2025-05-18 | Quetta Gladiators | 19.6 | Mohammad Hasnain → Hassan Nawaz | 6 | 33% → 100% | Quetta Gladiators |

The biggest swings are almost all last-ball winning boundaries. The single biggest swing before the last over, from the eval model on test seasons (notebook 03 §7):

- 2026-05-01, CJ Green hit Mohammad Ali for six.
- 19 off 9 became 13 off 8, and the chance moved from 42.6% to 74.6%.
- Islamabad still lost.

### Grounds

`venue_stats.parquet`, grounds with 8 or more clean matches; full list in section 4.

- **Best for chasing:** Sharjah Cricket Stadium, 68.6% (24 of 35).
- **Worst:** Multan Cricket Stadium, 37.5% (16 matches).

### Top players (wins added)

`player_impact_batters.parquet` (95 players qualify) and `player_impact_bowlers.parquet` (97 players qualify); minimum 120 balls.

| Rank | Batter | Matches | Balls | Wins added | Per 100 balls |
|---|---|---|---|---|---|
| 1 | Azam Khan | 36 | 607 | +2.773 | 0.457 |
| 2 | D Wiese | 14 | 127 | +1.953 | 1.538 |
| 3 | JJ Roy | 27 | 555 | +1.921 | 0.346 |
| 4 | SE Rutherford | 17 | 192 | +1.668 | 0.869 |
| 5 | KA Pollard | 22 | 387 | +1.622 | 0.419 |

Lowest batters: Kamran Akmal −1.165, Wahab Riaz −1.183, Anwar Ali −1.332.

| Rank | Bowler | Matches | Balls | Wins added | Per 100 balls |
|---|---|---|---|---|---|
| 1 | Rashid Khan | 14 | 330 | +1.984 | 0.601 |
| 2 | DJ Willey | 14 | 261 | +1.832 | 0.702 |
| 3 | Imran Tahir | 22 | 482 | +1.753 | 0.364 |
| 4 | Shaheen Shah Afridi | 52 | 1,151 | +1.704 | 0.148 |
| 5 | Hasan Ali | 37 | 854 | +1.664 | 0.195 |

Lowest bowlers: Amad Butt −1.693, Anwar Ali −1.770, Arshad Iqbal −1.802.

These values come from the app model (`win_model`, trained on all seasons).

---

## 10. Tools

- **Languages:**
  - Python 3.11. The README asks for 3.11, and the project's `.venv` runs Python 3.11.9.
  - JavaScript, HTML and CSS for the replay player and the theme.
- **App dependencies** (`requirements.txt`): streamlit 1.68.0, pandas 3.1.2, numpy 2.4.6, scikit-learn 1.9.1, plotly 7.2.0, pyarrow 26.0.1, joblib 1.6.0, openai 3.69.0 (used for Groq), anthropic 2.20.0.
- **Development and analysis** (`requirements-dev.txt`): xgboost 3.2.0, shap 0.51.0, matplotlib 3.11.2, seaborn 0.13.2, scipy 1.17.1, pytest 9.2.0, jupyter 1.1.1, notebook 7.6.6, ipykernel 7.4.0, and others.
- **How to run** (`README.md`):

  ```powershell
  python -m venv .venv
  .venv\Scripts\activate
  pip install -r requirements.txt
  streamlit run app/Home.py
  ```

  The processed data and trained models are included, so the app works without rebuilding. To rebuild from raw data, see the pipeline in section 3; `train.py` takes "about 15 minutes".
- **Chat:** needs a key in `.streamlit/secrets.toml`; a template is in `.streamlit/secrets.example.toml`. Everything else works without a key.
- **Deployment:**
  - **NOT FOUND.** `README.md` says "Live app: *link coming soon*".
  - The README describes how to add the key on Streamlit Community Cloud, but no deployed URL exists in the project.
- **Tests:**
  - `tests/` has 11 files: app, chat agent, chat names, chat page, chat tools, eval, features, predict, replay, validation, what_if.
  - `pytest --collect-only` finds **345 tests** today.
  - **Last full run:** 342 passed, recorded before the latest uncommitted UI changes added tests. The full suite was **not re-run** for this file.
  - The tests need no API key; a fake LLM is passed in.
- **Version control:** git, current branch `chat-assistant`. UI changes to Home, Match Replay, Grounds & Players, theme and tests are uncommitted as of 2026-12-16.

---

## 11. Limitations, problems solved, future work

### A. What the project itself states

**Limitations** (`README.md` Limitations; `notebooks/03_models.ipynb` Limitations):

- **No player information:** the model does not know who is batting or bowling, the pitch or the weather. This is a likely reason it misses upsets.
- **It underrates recent chasing teams:**
  - In 2026 it gave them 54% on average, but they won on 65% of balls.
  - The app's model is retrained on all seasons, which "may help", but only future matches can show it.
- **Small last-over sample:** only 27 of 73 test matches reached the last over.
  - Notebook 03 gives accuracy there as 84% (without blend, 0.839).
  - The README says 83% (with blend, 0.8305).
- **The last-over blend treats every ball as an average death-over ball**, whoever is batting or bowling.
- **Recent form adds little:** without `runs_last12` and `wkts_last12`, log loss goes from 0.3612 to 0.3619.
- **The test seasons also picked the winning model and checked the blend**, so the score may be slightly flattering.
- **Chat:**
  - depends on an outside LLM provider and its free-tier limits;
  - questions are sent to the provider (`README.md`).

**Problems solved:**

| Problem | Fix | Source |
|---|---|---|
| LR gave "4 off the last ball" 1% | Last-over blend: about 24%; real teams won 3 of 8 | `README.md`, `src/last_over.py` |
| Balls of one match leaking across folds | GroupKFold by match; split by season | `src/train.py` `group_folds` docstring |
| Rain, tie and no-result games corrupting the label | `is_clean` filter | `src/features.py` |
| Wides and no-balls breaking the score | Runs kept, ball not counted | `src/features.py` docstring |
| Ground renamed in Karachi | `VENUE_ALIASES` | `src/predict.py` |
| Season labels in two styles | Sorted by first date | `season_order` |
| A few lucky balls topping player rankings | 120-ball minimum | `src/predict.py` |
| Collinear SHAP pushes confusing readers | Grouped into six plain-language groups | `src/what_if.py` `FEATURE_GROUPS` |
| LLM inventing numbers | Tool-only numbers; story number check | `src/chat/agent.py`, `story.py` |
| Free-tier limits | Topic-based tool selection, caching, 20-question cap, retries | `src/chat/agent.py`, `llm.py` |
| Raw tables drifting out of step | `build_chat_balls` stops if the raw files and `balls.parquet` differ | `src/build_artifacts.py` |

**Future work** (`README.md` → Next steps):

- Run the chat evaluation with Claude and compare it with the free model.
- Give the model player and ground information.
- Retest on the next PSL season.

### B. My suggestions (not in the project)

- **Report both accuracy views:** per ball (82.9%) and per match (for example, right after 10 overs in 62 of 71 matches). Per-ball accuracy gives long chases more weight.
- **Add uncertainty to the test metrics:** with 73 test matches, a bootstrap over matches would give confidence intervals.
- **Recalibrate for the middle range:** the cautious bias in the middle bands (e.g. predicted 35%, actual 60%) could be reduced with a season-level intercept or a recency weight. Isotonic calibration on all older seasons did not help (0.3623).
- **Report one-feature-per-concept results:** an L1 or ablation run without `crr`, `rrr` or `rr_gap` would make the coefficients easier to interpret.
- **Finish the chat "after" evaluation** on a fresh daily quota, and fill the README placeholder.
- **Deploy** to Streamlit Community Cloud and record the URL.

---

## Everything marked NOT FOUND

1. **Intended users / target audience:** not stated anywhere.
2. **Super-over count:** the code skips super-over innings, but the number of matches with one is not saved. The tied matches, 4, are excluded anyway.
3. **Deployment URL:** README says "link coming soon".
4. **Valid "after" chatbot evaluation:** the run is incomplete (12 of 30 questions, 10 connection failures), and the README placeholder is unfilled.
5. **A saved confusion matrix, 10-band calibration table, per-match accuracy, overs 1–6 / 7–15 / 16–20 accuracy and LR coefficients:** none of these were saved by the project. All were newly calculated here.

## Questions you need to answer

1. Who is the report's intended audience, and who are the app's intended users: fans, analysts, coaches, or a course assessor?
2. Is the app deployed anywhere? If yes, what is the URL?
3. Should the report use the project's phase split (overs 1–6 / 7–16 / 17–20, saved in `metrics.json`) or the 1–6 / 7–15 / 16–20 split you asked for (newly calculated)? They differ slightly in the middle and death bands.
4. Should the chatbot results use the 22/30 "before" run only, or do you want to re-run the "after" evaluation first?
5. Should the report mention that the app's model (`win_model`) was retrained on the test seasons too? The test metrics do not use that model.
6. What names, course or module, institution and date should appear on the report?
7. Should the report describe the uncommitted UI changes (hero animation, Grounds & Players rewrite), or only what is committed?
