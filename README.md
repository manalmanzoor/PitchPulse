# 🏏 PitchPulse

**Who's winning this chase? PitchPulse watches a Pakistan Super League match ball by ball and works out each team's chance of winning.**

Live app: *link coming soon*

![Match Replay page](reports/figures/app_match_replay.png)

## What you can do

- **Match Replay:** play back any full 20-over PSL chase since 2016 and watch the win chance move with every ball.
- **What-If:** type a situation like `need 35 off 18, 4 wickets left` and see who is ahead, and why.
- **Turning Points:** find the single balls that swung matches the most.
- **Grounds and Players:** see where chasing is easiest, and which players change results.

| Turning Points | What-If |
|---|---|
| ![Turning Points page](reports/figures/app_turning_points.png) | ![What-If page](reports/figures/app_what_if.png) |

## How it works

1. **Data.** 357 PSL matches from [Cricsheet](https://cricsheet.org), turned into 83,749 ball-by-ball rows. Rain-affected, tied and abandoned matches are left out, which leaves 339 full chases.
2. **Features.** Each legal ball of a chase becomes one row describing the match situation, 37,068 rows in total.
3. **Model.** Three models learned from matches up to 2023/24 and were tested on the 2025 and 2026 seasons. All balls of a match stay on the same side of the split, so the model is never tested on a match it has partly seen.
4. **Last over.** With six balls or fewer left, the app gradually switches to working out every way the over could go, using how often each outcome really happens in death overs.

### Features

| Feature | Meaning |
|---|---|
| `runs_needed`, `balls_left`, `wickets_left` | What the chasing team still has to do, and with what |
| `crr`, `rrr`, `rr_gap` | Current run rate, required run rate, and the gap between them |
| `runs_last12`, `wkts_last12` | Runs and wickets in the last 12 deliveries |
| `phase` | Powerplay, middle or death overs |
| `target` | The score to reach |

## Results

Tested on 73 matches from 2025 and 2026 that were not used for training. Lower log loss and Brier scores are better.

| Model | Log loss | Brier | ROC AUC | Accuracy |
|---|---|---|---|---|
| **Logistic Regression + last-over blend (used in the app)** | **0.361** | 0.117 | 0.932 | 82.9% |
| Logistic Regression | 0.361 | 0.117 | 0.932 | 82.9% |
| Logistic Regression, calibrated | 0.362 | 0.117 | 0.932 | 83.0% |
| Random Forest | 0.383 | 0.124 | 0.923 | 81.8% |
| XGBoost | 0.385 | 0.125 | 0.922 | 80.9% |
| *Always guessing the average* | 0.686 | 0.247 | – | 56.1% |

The simplest model won. With only 266 training matches, the more flexible models had little extra to learn and more room to pick up noise.

The last-over blend barely changes the overall score, because few balls are in the last over. It is there for realism: Logistic Regression alone gave "4 needed off the last ball" a 1% chance. The blend gives 24%, and real PSL teams won 3 of 8.

### Can you trust the percentages?

![Calibration chart](reports/figures/calibration.png)

Points above the dashed line mean chasing teams won more often than the model said. It is reliable when it is very sure, but too cautious about chases in the middle of the range.

## Limitations

- **No player information.** The model only knows the score, not who is batting or bowling, the pitch or the weather. That is a likely reason it misses some upsets.
- **It underrates recent chasing teams.** In 2026 it gave them 54% on average, but they were in winning chases on 65% of balls. The app uses a version retrained on every season, which may help, but only future matches can show that.
- **Small last-over sample.** Only 27 of the 73 test matches reached the last over. Accuracy there is 83%, down from about 91–93% in the overs just before it.
- **Recent form adds little.** Removing both "last 12 balls" features only moves log loss from 0.361 to 0.362.
- **The test seasons also helped choose the model,** so its score may be slightly flattering. Logistic Regression also came first in cross-validation on the older seasons.

## Run it yourself

You need Python 3.11. In PowerShell, from the project folder:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app/Home.py
```

The processed data and trained model are included, so the app works straight away.

<details>
<summary>Rebuild everything from the raw data</summary>

Download [psl_json.zip](https://cricsheet.org/downloads/psl_json.zip) and unzip it into `data/raw/psl_json/`. Then:

```powershell
pip install -r requirements-dev.txt
python src/parse.py             # raw files -> one row per ball
python src/features.py          # one row per match situation
python src/train.py             # compare models, save the best (about 15 minutes)
python src/build_artifacts.py   # precompute what the app shows
python src/evaluate.py          # charts and checks
pytest -q
```

Cricsheet adds new matches over time, so your numbers may differ from the ones above.

</details>

## Project structure

```
app/         Streamlit app: Home.py, views/ (one file per page) and ui/ (shared look and player)
src/         parse -> features -> train -> evaluate, plus predict.py, which the app uses
notebooks/   data exploration, features, and model evaluation, with explanations
tests/       checks for the features, the model, the prediction functions and every page
data/        processed tables (raw files are not included)
models/      trained models
reports/     metrics.json and charts
```

## Next steps

- Add a chatbot that answers questions using the model's numbers.
- Give the model player and ground information.
- Retest on the next PSL season.

## Credits

Ball-by-ball data from [Cricsheet.org](https://cricsheet.org). Built with pandas, scikit-learn, Plotly and Streamlit.
