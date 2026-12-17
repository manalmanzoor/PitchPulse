# app/ui/charts.py
# The Plotly charts and the win bar, all in the same style.
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.ui.art import as_url
from app.ui.mode import is_light, palette
from app.ui.teams import GREY, team_colour

GRID, MUTED, TEXT = "#23322B", "#97A69E", "#E9EFEB"
PRIMARY, DANGER = "#4FB286", "#E07070"
LIME = "#A8DB5C"                   # kept for the one thing on a chart that matters most
HELPS, HURTS = PRIMARY, DANGER     # good or bad for the chase; always shown with + or - too


def percent(p):
    """Whole percentages, but never "100%" or "0%" while the match is still open."""
    if 0.995 <= p < 1:
        return ">99%"
    if 0 < p < 0.005:
        return "<1%"
    return f"{p:.0%}"


def style(fig, height=380):
    pal = palette()
    GRID, MUTED, TEXT = pal["grid"], pal["muted"], pal["text"]
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=30, b=10), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font_color=TEXT,
        legend=dict(orientation="h", y=1.08, x=0, font_color=TEXT), hoverlabel_align="left",
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED, title_font_color=MUTED)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED, title_font_color=MUTED)
    return fig


def show(fig, key=None):
    st.plotly_chart(fig, key=key, config={"displayModeBar": False})


def win_bar(chasing, defending, p, colours=None):
    """Two-colour bar: chasing side on the left, defending side on the right."""
    left, right = colours or (team_colour(chasing), team_colour(defending))
    side = "flex:{w};background:{c};height:26px;border-radius:{r}"
    chasing_style = side.format(w=round(p, 4), c=left, r="6px 0 0 6px")
    defending_style = side.format(w=round(1 - p, 4), c=right, r="0 6px 6px 0")
    st.html(
        f"""<div style="display:flex;justify-content:space-between;font-weight:600;margin-bottom:4px">
        <span>{escape(chasing)} {escape(percent(p))}</span>
        <span>{escape(percent(1 - p))} {escape(defending)}</span></div>
        <div style="display:flex;gap:2px">
        <div style="{chasing_style}"></div><div style="{defending_style}"></div></div>"""
    )


def gauge(p, verdict):
    """Half-circle dial with the chance of winning in the middle."""
    # The arc is 100 units long (pathLength), so the lime part is simply p x 100 units.
    GRID, LIME = palette()["grid"], palette()["lime"]
    arc = '<path d="M12 100 A88 88 0 0 1 188 100" pathLength="100" fill="none" stroke-width="18"'
    dial = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 110">{arc} stroke="{GRID}"/>'
            f'{arc} stroke="{LIME}" stroke-dasharray="{p * 100:.1f} 200"/></svg>')
    st.html(f"""<div class="pp-gauge"><img src="{as_url(dial)}" alt="">
        <b>{escape(percent(p))}</b><small>chasing team's chance of winning</small>
        <strong>{escape(verdict)}</strong></div>""")


def curve_chart(curve, upto=None, highlight=None, height=380):
    """Win-probability line. `upto` = last row to draw, `highlight` = delivery_idx to circle."""
    TEXT = palette()["text"]
    shown = curve if upto is None else curve.iloc[: upto + 1]
    team = curve["batting_team"].iloc[0]
    hover = []
    for b in shown.itertuples():
        if b.stage == "start":
            hover.append("Before the first ball")
        elif pd.isna(b.batter):
            hover.append("End of the innings")
        else:
            wicket = "WICKET, " if b.is_wicket else ""
            hover.append(f"Over {b.ball}<br>{b.bowler} to {b.batter}<br>{wicket}runs: {b.runs_total}"
                         f"<br>{max(b.runs_needed, 0)} needed off {b.balls_left}")

    fig = go.Figure()
    fig.add_hline(y=50, line_dash="dash", line_color=GREY, line_width=1)
    fig.add_scatter(
        x=shown["over_ball"], y=shown["p_chase"] * 100, mode="lines", name=f"{team} win chance",
        line=dict(color=team_colour(team), width=2.5), text=hover,
        hovertemplate="<b>%{y:.0f}%</b><br>%{text}<extra></extra>",
    )
    wickets = shown[shown["is_wicket"] == 1]
    fig.add_scatter(
        x=wickets["over_ball"], y=wickets["p_chase"] * 100, mode="markers", name="Wicket",
        marker=dict(color=TEXT, size=9, symbol="x"), hoverinfo="skip",
    )
    if highlight is not None:
        ball = curve[curve["delivery_idx"] == highlight]
        fig.add_scatter(
            x=ball["over_ball"], y=ball["p_chase"] * 100, mode="markers", name="This ball",
            marker=dict(color="rgba(0,0,0,0)", size=20, line=dict(color=TEXT, width=3)), hoverinfo="skip",
        )
    fig.update_xaxes(title="Overs", range=[-0.2, 20.4], dtick=2)
    fig.update_yaxes(title=f"{team} win chance (%)", range=[-3, 103], dtick=25)
    return style(fig, height)


def bar_chart(names, values, labels, colours, x_title, height=None, x_range=None):
    """Horizontal bars with the first name on top and a label at the end of each bar."""
    fig = go.Figure(go.Bar(
        x=list(values), y=list(names), orientation="h", text=list(labels), textposition="outside",
        cliponaxis=False, marker=dict(color=colours, cornerradius=4),
        hovertemplate="%{y}: %{text}<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(title=x_title, range=x_range)
    return style(fig, height or 70 + 38 * len(names))


def calibration_chart(test):
    """Predicted chance against how often chases were really won, in ten groups."""
    # Group the balls by predicted chance (0-10%, 10-20%, ...) and average each group.
    MUTED, LIME = palette()["muted"], palette()["lime"]
    tenth = (test["p_chase"] * 10).astype(int).clip(upper=9)
    groups = test.groupby(tenth)[["p_chase", "chase_won"]].mean()
    predicted, actual = groups["p_chase"], groups["chase_won"]
    fig = go.Figure()
    fig.add_scatter(x=[0, 100], y=[0, 100], mode="lines", name="Perfect",
                    line=dict(color=MUTED, dash="dash", width=1), hoverinfo="skip")
    fig.add_scatter(x=predicted * 100, y=actual * 100, mode="lines+markers", name="PitchPulse",
                    line=dict(color=LIME, width=3), marker_size=8,
                    hovertemplate="Predicted: %{x:.0f}%<br>Really won: %{y:.0f}%<extra></extra>")
    fig.update_xaxes(title="Predicted chance of winning (%)", range=[0, 102])
    fig.update_yaxes(title="Chases really won (%)", range=[0, 102])
    return style(fig, 300)
