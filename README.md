# 🏏 PitchPulse

**Who's winning this chase? PitchPulse watches a Pakistan Super League match ball by ball and works out each team's chance of winning.**

Live app: *link coming soon*

![Match Replay page](reports/figures/app_match_replay.png)

## What you can do

- **Match Replay:** play back any full 20-over PSL chase since 2016 and watch the win chance move with every ball.
- **What-If:** type a situation like `need 35 off 18, 4 wickets left` and see who is ahead, and why.
- **Turning Points:** find the single balls that swung matches the most.
- **Grounds and Players:** see where chasing is easiest, and which players change results.
- **Ask PitchPulse:** ask questions in plain words, such as `Which ground is best for chasing?` or `Why is 35 off 18 only 43%?`, and get answers taken from the data and the model. See [Chat Assistant](#chat-assistant).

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

## Chat Assistant

The **Ask PitchPulse** page answers questions about PSL chases, the model and this project. A large language model (LLM) understands the question and writes the reply, but **it never makes up a number**: the data and the model do all the counting, and the LLM only chooses what to look up and explains the result.

It can do five things:

| Job | Example question | What it uses |
|---|---|---|
| Ask the data | *How often do teams win chasing 180+?* | 10 data tools: chase records, teams, head to head, phases, batters, bowlers, matches |
| Explain the model | *Why is 35 off 18 with 4 wickets only 43%?* | the model's win chance, the reasons behind it (SHAP), the next ball |
| Plan a chase | *Need 62 off 36 — what per over keeps it above 50%?* | the model, asked about every mix of runs and wickets in the next overs |
| Write a match story | the **Write match story** button on Match Replay | the match's real turning points |
| Explain the project | *How accurate is the model?* | this README and `reports/metrics.json` |

**How one answer is made** (`src/chat/agent.py`):

1. The question and a list of tools (`src/chat/schemas.py`) go to the LLM.
2. The LLM asks for a tool, for example `chase_stats(min_target=180)`.
3. The tool (`src/chat/tools.py`) counts the answer with pandas or asks the model, and the result goes back to the LLM.
4. Steps 2 and 3 repeat (at most 5 rounds) until the LLM writes the reply.

Every answer has a **How I got this** box showing the tools used, their inputs, and the provider and model that answered. Names are matched loosely (`Pindi`, `Qalandars`, `Shaheen Afridi`), and the assistant asks "Did you mean…?" when it isn't sure.

The match story gets only the facts of that match, and is checked before it is shown: if it is too long or contains a number that is not in the facts, it is rewritten once.

**Limits**, to keep the free plan working for everyone: 20 questions per visit, questions up to 500 characters, replies up to about 800 tokens, only the last 6 messages remembered, and repeated questions answered from memory. Questions are sent to the AI provider (Groq or Anthropic). Ratings (👍/👎) are saved on the server in `data/feedback/feedback.jsonl`, which is not part of the repository.

### How to set up the API key

The rest of the app works without a key. The chat page and the match story need one.

**Free: Groq (default).** Groq runs open models such as `openai/gpt-oss-120b` on a free plan: about 100 requests a day for each key, and one question usually takes 2–3. On a public app, every visitor shares that allowance.

1. Make a free account at [console.groq.com](https://console.groq.com) and create a key under **API Keys**.
2. **On your computer:** copy `.streamlit/secrets.example.toml` to `.streamlit/secrets.toml` and paste the key between the quotes:
   ```toml
   GROQ_API_KEY = "gsk_..."
   ```
   `secrets.toml` is listed in `.gitignore`, so the key never goes to GitHub. Restart `streamlit run app/Home.py`.
3. **On Streamlit Community Cloud:** open your app → **Settings → Secrets**, paste the same line, and save. The app restarts with the key.

**Paid: Anthropic (Claude).** Get a key at [console.anthropic.com](https://console.anthropic.com) (needs credit), then set these in the same places:

```toml
LLM_PROVIDER = "anthropic"
ANTHROPIC_API_KEY = "sk-ant-..."
LLM_MODEL = "claude-haiku-5-5"     # optional: empty means this default
```

Leave `LLM_MODEL` empty to use the provider's default model. Never put a key in code, in a commit or in a screenshot. If one leaks, delete it in the provider's console and make a new one.

### Evaluation results

EVAL_RESULTS_PLACEHOLDER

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
src/chat/    the chat assistant: llm.py (Groq or Anthropic), agent.py (the tool loop), tools.py,
             schemas.py, names.py (loose name matching) and story.py (match stories)
eval/        30 test questions for the assistant, their correct answers, and the scoring script
tests/       checks for the features, the model, the prediction functions, the chat and every page
data/        processed tables (raw files are not included)
models/      trained models
reports/     metrics.json and charts
```

## Next steps

- Run the chat evaluation with Claude as well and compare it with the free model.
- Give the model player and ground information.
- Retest on the next PSL season.

## Credits

Ball-by-ball data from [Cricsheet.org](https://cricsheet.org). Built with pandas, scikit-learn, Plotly and Streamlit. The chat assistant uses [Groq](https://groq.com) (free) or [Anthropic](https://www.anthropic.com) (paid).
