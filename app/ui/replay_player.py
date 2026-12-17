# app/ui/replay_player.py
# The Python half of the replay player. It packs one match into plain data, hands it to the
# browser once, and listens for a single message: "open What-If at this ball".
# The moving parts are in replay_player.js, the look is in replay_player.css.
from pathlib import Path

import pandas as pd
import streamlit as st

from app.ui import art
from app.ui.teams import team_code, team_colour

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
    <svg class="scene" viewBox="0 0 800 300" role="img" aria-label="Animated view of the ball being bowled and played">
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0C1411"/><stop offset="1" stop-color="#1B2F25"/></linearGradient>
        <linearGradient id="grass" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2E7A52"/><stop offset="1" stop-color="#1B4D36"/></linearGradient>
      </defs>
      <rect width="800" height="300" fill="url(#sky)"/>
      <g data-el="crowd"></g>
      <rect x="0" y="92" width="800" height="22" fill="#10201A"/>
      <rect x="0" y="114" width="800" height="186" fill="url(#grass)"/>
      <rect x="110" y="214" width="640" height="18" rx="4" fill="#C9B57A" opacity=".85"/>
      <path d="M52 124 Q36 215 56 295" fill="none" stroke="#fff" stroke-width="3" stroke-dasharray="7 7" opacity=".7"/>
      <g stroke="#EBDDA8" stroke-width="4" stroke-linecap="round"><line x1="660" y1="222" x2="660" y2="176"/><line x1="670" y1="222" x2="670" y2="176"/><line x1="680" y1="222" x2="680" y2="176"/></g>
      <g stroke="#EBDDA8" stroke-width="3" stroke-linecap="round"><line x1="657" y1="175" x2="666" y2="175"/><line x1="674" y1="175" x2="683" y2="175"/></g>

      <g stroke="#EBDDA8" stroke-width="4" stroke-linecap="round"><line x1="205" y1="222" x2="205" y2="176"/><line x1="215" y1="222" x2="215" y2="176"/><line x1="225" y1="222" x2="225" y2="176"/></g>
      <g stroke="#EBDDA8" stroke-width="3" stroke-linecap="round"><line x1="202" y1="175" x2="211" y2="175"/><line x1="219" y1="175" x2="228" y2="175"/></g>
      <g transform="translate(262 222)"><g data-el="runner">
        <g stroke="#F4F4F0" stroke-width="7" stroke-linecap="round"><line x1="-3" y1="-35" x2="-10" y2="0"/><line x1="3" y1="-35" x2="12" y2="0"/></g>
        <rect x="-15" y="-31" width="9" height="30" rx="4" fill="#fff" opacity=".9"/><rect x="7" y="-31" width="9" height="30" rx="4" fill="#fff" opacity=".9"/>
        <rect x="-11" y="-78" width="22" height="46" rx="9" class="jersey-c"/>
        <circle cx="0" cy="-90" r="12" class="jersey-c"/><path d="M-12 -88 L-18 -85" stroke="#222" stroke-width="3" stroke-linecap="round"/>
        <path d="M-10 -86 h-9" stroke="#ddd" stroke-width="3" stroke-linecap="round"/>
        <g transform="translate(-4 -68) rotate(8)">
          <line x1="0" y1="0" x2="0" y2="22" stroke="#E0AC82" stroke-width="7" stroke-linecap="round"/>
          <rect x="-5" y="18" width="10" height="50" rx="3" fill="#D9B06A" stroke="#8A6A32" stroke-width="1.5"/></g>
      </g></g>
      <text class="role" x="262" y="276" text-anchor="middle">NON-STRIKER</text>

      <g transform="translate(735 222)"><g class="keeper">
        <path d="M-4 -4 L0 -30 L12 -30 L16 -4" fill="none" stroke="#F4F4F0" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
        <rect x="-8" y="-52" width="22" height="26" rx="8" class="jersey-d"/><circle cx="2" cy="-60" r="9" fill="#E0AC82"/>
        <path d="M-7 -62 a9 9 0 0 1 18 0z" class="jersey-d"/><circle cx="-12" cy="-40" r="5" fill="#F0F0F0"/></g></g>

      <g transform="translate(140 222)"><g data-el="bowler-run">
        <g stroke="#F4F4F0" stroke-width="7" stroke-linecap="round"><line x1="-3" y1="-35" x2="-12" y2="0"/><line x1="3" y1="-35" x2="12" y2="0"/></g>
        <rect x="-11" y="-78" width="22" height="46" rx="9" class="jersey-d"/>
        <circle cx="0" cy="-90" r="11" fill="#E0AC82"/><path d="M-11 -92 a11 11 0 0 1 22 0z" class="jersey-d"/><rect x="2" y="-93" width="14" height="4" rx="2" class="jersey-d"/>
        <g transform="translate(0 -70)"><g data-el="bowl-arm" class="rot">
          <line x1="0" y1="0" x2="0" y2="36" stroke="#E0AC82" stroke-width="7" stroke-linecap="round"/><circle cx="0" cy="38" r="5" fill="#E0AC82"/></g></g>
      </g></g>

      <g transform="translate(610 222)"><g data-el="batter-run"><g data-el="batter-body" class="rot">
        <g stroke="#F4F4F0" stroke-width="7" stroke-linecap="round"><line x1="-3" y1="-35" x2="-10" y2="0"/><line x1="3" y1="-35" x2="12" y2="0"/></g>
        <rect x="-15" y="-31" width="9" height="30" rx="4" fill="#fff" opacity=".9"/><rect x="7" y="-31" width="9" height="30" rx="4" fill="#fff" opacity=".9"/>
        <rect x="-11" y="-78" width="22" height="46" rx="9" class="jersey-c"/>
        <circle cx="0" cy="-90" r="12" class="jersey-c"/><path d="M-12 -88 L-18 -85" stroke="#222" stroke-width="3" stroke-linecap="round"/>
        <path d="M-10 -86 h-9" stroke="#ddd" stroke-width="3" stroke-linecap="round"/>
        <g transform="translate(-4 -68)"><g data-el="bat-swing" class="rot">
          <line x1="0" y1="0" x2="0" y2="22" stroke="#E0AC82" stroke-width="7" stroke-linecap="round"/>
          <rect x="-5" y="18" width="10" height="50" rx="3" fill="#D9B06A" stroke="#8A6A32" stroke-width="1.5"/></g></g>
      </g></g></g>

      <text data-el="name-bowler" class="who" x="140" y="258" text-anchor="middle"></text>
      <text class="role" x="140" y="276" text-anchor="middle">BOWLER</text>
      <text data-el="name-batter" class="who" x="610" y="258" text-anchor="middle"></text>
      <text class="role" x="610" y="276" text-anchor="middle">BATTER</text>

      <circle data-el="burst" class="burst" cx="586" cy="160" r="14"/>
      <circle data-el="ball" class="ball" cx="0" cy="0" r="7"/>
      <text data-el="scene-pop" class="pop" x="500" y="120" text-anchor="middle"></text>
    </svg>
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

    balls = []
    for b in curve.itertuples():
        event, tone = describe_ball(b)
        balls.append({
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
        })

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
        plain = []
        for b in rows.itertuples():
            event, tone = describe_ball(b)
            plain.append({
                "ball": b.ball, "x": round(float(b.over_ball), 4), "p": 0.5,
                "overs": f"{b.legal_balls // 6}.{b.legal_balls % 6}",
                "who": "" if pd.isna(b.batter) else f"{b.bowler} to {b.batter}",
                "bowler": "" if pd.isna(b.bowler) else str(b.bowler), "batter": "" if pd.isna(b.batter) else str(b.batter),
                "ovn": int(b.over), "runs": int(b.runs_total), "legal": bool(b.is_legal),
                "event": event, "tone": tone, "wicket": bool(b.is_wicket),
                "score": int(b.runs_so_far), "wickets": int(b.wkts_so_far), "need": 0, "left": int(b.balls_left),
                "crr": round(float(b.crr), 2), "rrr": 0.0, "over": False, "canAsk": False,
            })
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
