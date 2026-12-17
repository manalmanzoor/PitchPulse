# app/ui/replay_player.py
# The Python half of the replay player. It packs one match into plain data, hands it to the
# browser once, and listens for a single message: "open What-If at this ball".
# The moving parts are in replay_player.js, the look is in replay_player.css.
from functools import lru_cache
from pathlib import Path

import pandas as pd
import streamlit as st

from app.ui import art
from app.ui.teams import team_code, team_colour
from src.paths import PROCESSED_DIR

HERE = Path(__file__).parent
CALL_OVERS = (6, 12, 17)      # where "Make your call" pauses the match

# The fixed skeleton. Each data-el is a spot the JavaScript fills in.
HTML = """
<div class="frame"><div class="player">
  <h3>Replay controls</h3>
  <div class="card">
    <div class="stages" data-el="stages" role="group" aria-label="Innings"><button data-stage="first"></button><button data-stage="chase"></button></div>
    <div class="timeline">
      <div class="now"><b data-el="position"></b><span data-el="situation"></span></div>
      <div class="track"><input type="range" min="0" value="0" data-el="scrubber" aria-label="Jump to any ball">
        <div class="marks" data-el="marks" aria-hidden="true"></div></div>
      <div class="ticks" data-el="ticks" aria-hidden="true"></div>
    </div>
    <div class="controls">
      <span class="speeds" role="group" aria-label="Speed"><span class="label">Speed</span>
        <button data-speed="1">1×</button><button data-speed="2">2×</button><button data-speed="4">4×</button></span>
      <span class="transport">
        <button class="round" data-el="restart" aria-label="Restart" title="Restart"><svg viewBox="0 0 24 24"><path d="M12 5V1L7 6l5 5V7a5 5 0 1 1-5 5H5a7 7 0 1 0 7-7z"/></svg></button>
        <button class="round" data-el="back" aria-label="Back one ball" title="Back one ball (←)"><svg viewBox="0 0 24 24"><path d="M6 5h3v14H6zM20 5v14L10 12z"/></svg></button>
        <button data-el="play" class="play" title="Play or pause (Space)"><svg class="play-icon" viewBox="0 0 24 24"><path d="M7 4v16l13-8z"/></svg><svg class="pause-icon" viewBox="0 0 24 24"><path d="M6 4h4v16H6zM14 4h4v16h-4z"/></svg><span data-el="play-text">Play</span></button>
        <button class="round" data-el="forward" aria-label="Forward one ball" title="Forward one ball (→)"><svg viewBox="0 0 24 24"><path d="M15 5h3v14h-3zM4 5v14l10-7z"/></svg></button>
        <button data-el="instant" title="Jump to the end">Instant</button></span>
      <label class="switch" title="Pauses three times and asks who you think will win"><input type="checkbox" data-el="calls"> Make your call</label>
    </div>
    <p class="hint">Space = play or pause · ← → = one ball · drag the timeline to jump</p>
  </div>

  <div class="card question" data-el="question" hidden>
    <p data-el="question-text"></p>
    <div><button class="team" data-el="pick-chasing"></button><button class="team" data-el="pick-defending"></button><button data-el="pick-skip">Skip</button></div>
  </div>

  <h3>Match animation</h3>
  <div class="card scene-card">
    <div class="bc">
      <!-- The stadium, the ground and the players are drawn by replay_player.js (buildScene). -->
      <svg class="scene" data-el="scene" viewBox="0 0 960 420" role="img" aria-label="Animated view of each ball being bowled and played"></svg>
      <div class="hud" aria-live="polite">
        <div class="sb" data-el="sb">
          <span class="sb-badge" data-el="sb-badge"></span>
          <div class="sb-main"><div class="sb-line"><b data-el="sb-code"></b><strong data-el="sb-score"></strong><span data-el="sb-overs"></span></div>
            <div class="sb-sub" data-el="sb-sub"></div></div>
        </div>
        <div class="live-pill" data-el="live"><i></i>LIVE MATCH</div>
        <div class="wp" data-el="wp">
          <div class="wp-top"><span><b data-el="wp-left-code"></b> <em data-el="wp-left"></em></span>
            <span><em data-el="wp-right"></em> <b data-el="wp-right-code"></b></span></div>
          <div class="wp-bar"><div data-el="wp-fill"></div></div>
          <small class="wp-label">Win probability</small>
        </div>
        <div class="wp innings-tag" data-el="innings-tag"><small>First innings</small><b>Setting the target</b></div>
      </div>
      <div class="toast" data-el="toast"><b data-el="toast-big"></b><span data-el="toast-text"></span></div>
      <div class="flash" data-el="flash"></div>
    </div>
    <div class="plates">
      <div class="plate"><span class="plate-logo" data-el="bowl-logo"></span>
        <div><b data-el="name-bowler"></b><small>Bowler</small></div></div>
      <div class="plate-split" aria-hidden="true"></div>
      <div class="plate right"><div><b data-el="name-batter"></b><small>Batter</small></div>
        <span class="plate-logo" data-el="bat-logo"></span></div>
    </div>
    <div class="overlay" data-el="overlay" hidden></div>
  </div>

  <h3>What just happened</h3>
  <div class="card live">
    <div class="event" data-el="event"><b data-el="event-big"></b><span data-el="event-who"></span><em data-el="event-delta"></em></div>
    <div class="overbox"><span class="label" data-el="over-label"></span><div class="dots" data-el="dots"></div></div>
    <div class="progress">
      <div class="prow" data-el="runs-row"><span class="label">Runs scored</span><span data-el="runs-text"></span></div>
      <div class="ptrack" data-el="runs-track"><div data-el="runs-fill"></div></div>
      <div class="prow"><span class="label">Balls used</span><span data-el="balls-text"></span></div>
      <div class="ptrack"><div class="balls" data-el="balls-fill"></div></div>
      <p class="hint" data-el="prog-hint">If the runs bar is ahead of the balls bar, the chasing team is on track.</p>
    </div>
  </div>

  <h3 data-el="win-h">Win probability</h3>
  <div class="card" data-el="win-card">
    <div class="names">
      <div data-el="side-left"><b data-el="p-left"></b><span data-el="chasing"></span></div>
      <div data-el="side-right"><b data-el="p-right"></b><span data-el="defending"></span></div>
    </div>
    <div class="bar" data-el="bar"><div data-el="bar-left"></div></div>
    <div class="legend"><span><i></i>Chasing team's chance of winning</span><span><i class="dot"></i>Wicket</span><span><i class="key"></i>Key moment</span></div>
    <div class="chartbox" data-el="chartbox"><svg class="chart" data-el="chart" role="img" aria-label="Chance of winning through the chase"></svg><div class="tip" data-el="tip" hidden></div></div>
    <div class="under">
      <div class="chips"><span class="label">Jump to a key moment</span><span class="chips" data-el="chips"></span></div>
      <span class="actions"><button data-el="whatif">What if from here?</button>
      <button data-el="ask">Ask about this</button>
      <button data-el="share"><span data-el="share-text">Share moment</span></button></span>
    </div>
    <input class="link" data-el="link" readonly hidden aria-label="Link to this moment">
  </div>

  <div class="card result" data-el="result" hidden>
    <h4 data-el="result-text"></h4>
    <div data-el="call-card" hidden><table><thead><tr><th>Your calls</th><th>You said</th><th>The model said</th></tr></thead>
      <tbody data-el="call-list"></tbody></table></div>
  </div>

  <h3>Match statistics</h3>
  <div class="main">
    <div class="card">
      <div class="top"><div><div class="score" data-el="score"></div><div class="label" data-el="overs"></div></div>
        <span data-el="momentum"></span></div>
      <div class="stats">
        <div><span class="label">Target</span><b data-el="target"></b></div>
        <div><span class="label">Runs needed</span><b data-el="need"></b></div>
        <div><span class="label">Balls left</span><b data-el="left"></b></div>
        <div title="Runs per over so far"><span class="label">Current rate</span><b data-el="crr"></b></div>
        <div title="Runs per over needed from here"><span class="label">Required rate</span><b data-el="rrr"></b></div>
        <div><span class="label">Wickets left</span><b data-el="in-hand"></b></div>
      </div>
    </div>
    <div class="card"><span class="label">Last 5 balls</span><ul class="feed" data-el="feed"></ul></div>
  </div>
</div></div>
"""

_component = st.components.v2.component(
    "pitchpulse_replay",
    html=HTML,
    css=(HERE / "replay_player.css").read_text(encoding="utf-8"),
    js=(HERE / "replay_player.js").read_text(encoding="utf-8"),
)


# ---- Extra facts for the animation only: runs off the bat, wides and how a wicket fell ----
# They come from chat_balls.parquet, which lists every delivery in the order it was bowled.
# If anything is missing or does not line up, the animation simply uses the plain ball data.
@lru_cache(maxsize=1)
def _delivery_table():
    try:
        return pd.read_parquet(PROCESSED_DIR / "chat_balls.parquet",
                               columns=["match_id", "innings", "batter", "runs_total", "runs_batter",
                                        "is_wide", "wicket_kind", "player_out"])
    except Exception:
        return None


def _delivery_details(match_id, innings, batters) -> list:
    """One dict per delivery of this innings, or [] when the table does not match `batters`."""
    table = _delivery_table()
    if table is None:
        return []
    rows = table[(table["match_id"] == str(match_id)) & (table["innings"] == innings)]
    if len(rows) != len(batters) or list(rows["batter"]) != list(batters):
        return []
    text = lambda value: "" if pd.isna(value) else str(value)
    return [{"bat": int(r.runs_batter), "wide": bool(r.is_wide), "how": text(r.wicket_kind), "out": text(r.player_out)}
            for r in rows.itertuples()]


def _with_details(ball, details, k):
    """Add the animation facts for delivery number k (counted from 0) to one ball of the payload."""
    found = details[k] if 0 <= k < len(details) else None
    ball.update(found or {"bat": ball["runs"] if ball["legal"] else 0, "wide": False, "how": "", "out": ""})
    return ball


def describe_ball(ball) -> tuple[str, str]:
    """What happened in a word or two, and whether it was good or bad for the chase."""
    if pd.isna(ball.batter):
        return "End of the innings", "plain"
    if ball.is_wicket:
        return "WICKET", "bad"
    if not ball.is_legal:
        return f"Wide or no-ball, {ball.runs_total} run{'' if ball.runs_total == 1 else 's'}", "plain"
    if ball.runs_total in (4, 6):
        return {4: "FOUR", 6: "SIX"}[ball.runs_total], "good"
    if ball.runs_total == 0:
        return "dot ball", "plain"
    return f"{ball.runs_total} run{'' if ball.runs_total == 1 else 's'}", "plain"


def match_payload(curve, result, start=0, highlight=None, n_moments=5, first_innings=None) -> dict:
    """Everything the browser needs for one match, as plain numbers and text."""
    first = curve.iloc[0]
    chasing = first["batting_team"]
    defending = first["team2"] if chasing == first["team1"] else first["team1"]

    played_rows = curve[curve["delivery_idx"] >= 0] if "delivery_idx" in curve else curve.iloc[0:0]
    chase_details = _delivery_details(first["match_id"], 2, played_rows["batter"].tolist())
    balls = []
    for b in curve.itertuples():
        event, tone = describe_ball(b)
        balls.append(_with_details({
            "ball": b.ball, "x": round(b.over_ball, 4), "p": round(float(b.p_chase), 4),
            "overs": f"{b.legal_balls // 6}.{b.legal_balls % 6}",
            "who": "" if pd.isna(b.batter) else f"{b.bowler} to {b.batter}",
            "bowler": "" if pd.isna(b.bowler) else str(b.bowler), "batter": "" if pd.isna(b.batter) else str(b.batter),
            "event": event, "tone": tone, "wicket": bool(b.is_wicket),
            "ovn": -1 if pd.isna(b.over) else int(b.over), "runs": int(b.runs_total), "legal": bool(b.is_legal),
            "score": int(b.runs_so_far), "wickets": int(b.wkts_so_far),
            "need": int(b.runs_needed), "left": int(b.balls_left),
            "crr": round(float(b.crr), 2), "rrr": round(float(b.rrr), 2),
            "over": b.stage == "end",
            # What-If needs a live situation with at least one proper ball bowled.
            "canAsk": b.stage == "live" and b.legal_balls > 0,
        }, chase_details, int(getattr(b, "delivery_idx", -1))))

    # Key moments: the balls that moved the chance most, shown in match order.
    played = curve[curve["batter"].notna()]
    top = sorted(played["wpa"].abs().nlargest(n_moments).index)
    moments = []
    for i in top:
        event, _ = describe_ball(curve.iloc[i])
        change = float(curve["wpa"].iloc[i])
        moments.append({"i": int(i), "change": round(change, 4), "tone": "good" if change > 0 else "bad",
                        "label": event.capitalize()})

    calls = []
    live = curve[curve["stage"] == "live"]
    for over in CALL_OVERS:
        reached = live.index[live["legal_balls"] >= over * 6]
        if len(reached):                       # short chases never get to the later questions
            calls.append({"i": int(reached[0]), "over": over})

    side = lambda team: {"name": team, "code": team_code(team), "colour": team_colour(team), "logo": art.team_logo(team_code(team))}

    # The first innings is only played as an animation: the same fields, but no win chance.
    first_block = None
    if first_innings is not None:
        first_team, rows = first_innings
        first_details = _delivery_details(first["match_id"], 1, rows["batter"].iloc[1:].tolist())
        plain = []
        for k, b in enumerate(rows.itertuples()):
            event, tone = describe_ball(b)
            plain.append(_with_details({
                "ball": b.ball, "x": round(float(b.over_ball), 4), "p": 0.5,
                "overs": f"{b.legal_balls // 6}.{b.legal_balls % 6}",
                "who": "" if pd.isna(b.batter) else f"{b.bowler} to {b.batter}",
                "bowler": "" if pd.isna(b.bowler) else str(b.bowler), "batter": "" if pd.isna(b.batter) else str(b.batter),
                "ovn": int(b.over), "runs": int(b.runs_total), "legal": bool(b.is_legal),
                "event": event, "tone": tone, "wicket": bool(b.is_wicket),
                "score": int(b.runs_so_far), "wickets": int(b.wkts_so_far), "need": 0, "left": int(b.balls_left),
                "crr": round(float(b.crr), 2), "rrr": 0.0, "over": False, "canAsk": False,
            }, first_details, k - 1))
        end = rows.iloc[-1]
        first_block = {"team": side(first_team), "balls": plain, "final": f"{int(end['runs_so_far'])}/{int(end['wkts_so_far'])}"}
    return {
        "id": str(first["match_id"]), "chasing": side(chasing), "defending": side(defending),
        "target": int(first["target"]), "result": result, "chaseWon": bool(curve["p_chase"].iloc[-1] == 1),
        "start": int(start), "highlight": highlight, "balls": balls, "moments": moments, "calls": calls,
        "first": first_block,
    }


def replay_player(payload):
    """Show the player. The reply's `what_if` or `ask` holds the ball number when that button is pressed."""
    reply = _component(
        data=payload, key=f"replay_{payload['id']}_{payload['start']}",
        on_what_if_change=lambda: None, on_ask_change=lambda: None,
    )
    return reply
