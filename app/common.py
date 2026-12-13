# app/common.py
# Everything the pages share: page setup, cached data, team colours and charts.
import json
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import predict
from src.paths import PROCESSED_DIR, REPORTS_DIR

TEAM_COLOURS = {
    "Islamabad United": "#eb6263",
    "Karachi Kings": "#338ced",
    "Lahore Qalandars": "#0aac23",
    "Multan Sultans": "#00a888",
    "Peshawar Zalmi": "#d28e05",
    "Quetta Gladiators": "#9887ef",
    "Hyderabad Kingsmen": "#e24d8b",
    "Rawalpindiz": "#e76624",
}
GREY, GRID, MUTED, TEXT = "#7a827d", "#2c3530", "#a3aaa6", "#efefef"
HELPS, HURTS = "#338ced", "#eb6263"   # blue = good for the chase, red = bad


def team_colour(team):
    return TEAM_COLOURS.get(team, GREY)


def setup_page(title):
    st.set_page_config(page_title="PitchPulse", page_icon="🏏", layout="wide")
    load_model()
    st.title(title)


def footer():
    st.divider()
    st.caption("Data: Cricsheet.org")


# --- Cached data: Streamlit reruns the whole page on every click, so load things once. ---

@st.cache_resource
def load_model():
    return predict.load_bundle()


@st.cache_data
def load_metrics():
    return json.loads((REPORTS_DIR / "metrics.json").read_text(encoding="utf-8"))


@st.cache_data
def load_matches():
    return predict.list_matches()


@st.cache_data
def load_curve(match_id):
    return predict.match_curve(match_id)


@st.cache_data
def load_turning_points(match_id, n):
    return predict.turning_points(match_id, n)


@st.cache_data
def load_test_predictions():
    return pd.read_parquet(PROCESSED_DIR / "test_predictions.parquet", columns=["p_chase", "chase_won"])


@st.cache_data
def load_worm(match_id):
    """Cumulative runs at the end of each over, for both innings."""
    balls = pd.read_parquet(PROCESSED_DIR / "balls.parquet", filters=[("match_id", "==", match_id)],
                            columns=["innings", "batting_team", "over", "runs_total"])
    worm = balls.groupby(["innings", "batting_team", "over"], as_index=False)["runs_total"].sum()
    worm["runs"] = worm.groupby("innings")["runs_total"].cumsum()
    worm["overs_bowled"] = worm["over"] + 1
    return worm


def season_team_filters():
    """Two dropdowns side by side. Returns None for "all", which predict.py understands."""
    matches = load_matches()
    seasons = matches["season"].drop_duplicates().tolist()      # already newest first
    teams = sorted(set(matches["team1"]) | set(matches["team2"]))
    left, right = st.columns(2)
    season = left.selectbox("Season", ["All seasons"] + seasons)
    team = right.selectbox("Team", ["All teams"] + teams)
    return (None if season == "All seasons" else season), (None if team == "All teams" else team)


# --- Charts ---------------------------------------------------------------------------

def percent(p):
    """Whole percentages, but never "100%" or "0%" while the match is still open."""
    if 0.995 <= p < 1:
        return ">99%"
    if 0 < p < 0.005:
        return "<1%"
    return f"{p:.0%}"


def style(fig, height=380):
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=30, b=10), paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font_color=TEXT,
        legend=dict(orientation="h", y=1.08, x=0), hoverlabel_align="left",
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED)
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


def curve_chart(curve, upto=None, highlight=None, height=380):
    """Win-probability line. `upto` = last row to draw, `highlight` = delivery_idx to circle."""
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
