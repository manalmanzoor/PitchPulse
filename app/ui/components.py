# app/ui/components.py
# Small building blocks the pages share: the stylesheet, sidebar, hero and cards.
# Also the safety net that turns a crash into a friendly message.
# Each one fills in a bit of HTML; how it looks is decided in theme.css.
import logging
from contextlib import contextmanager
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from app.ui import art, mode
from app.ui.teams import team_code, team_colour

# (file, name in the menu, icon). The order here is the order in the sidebar.
PAGES = [
    ("views/0_Home.py", "Home", ":material/home:"),
    ("views/1_Match_Replay.py", "Match Replay", ":material/play_arrow:"),
    ("views/2_What_If.py", "What-If", ":material/tune:"),
    ("views/3_Turning_Points.py", "Turning Points", ":material/bolt:"),
    ("views/4_Grounds_and_Players.py", "Grounds & Players", ":material/stadium:"),
    ("views/5_Ask_PitchPulse.py", "Ask PitchPulse", ":material/forum:"),
]


@st.cache_data(show_spinner=False)
def _stylesheet(modified):
    """`modified` is only here so an edited file is read again."""
    return (Path(__file__).parent / "theme.css").read_text(encoding="utf-8")


@st.cache_data(show_spinner=False)
def _light_stylesheet(modified):
    return (Path(__file__).parent / "theme_light.css").read_text(encoding="utf-8")


def load_styles(light=False):
    """`light` adds the light colours on top of the dark stylesheet (never used on the welcome screen)."""
    css_file = Path(__file__).parent / "theme.css"
    stadium = art.as_url(art.stadium())
    pictures = {
        "--stadium": stadium,
        "--hero": art.photo("hero") or stadium,
        "--sidebar-art": art.photo("sidebar") or art.as_url(art.minar()),
        "--crowd": art.as_url(art.crowd()),
    }
    variables = " ".join(f'{name}: url("{address}");' for name, address in pictures.items())
    extra = ""
    if light:
        light_file = Path(__file__).parent / "theme_light.css"
        extra = "\n" + _light_stylesheet(light_file.stat().st_mtime)
    st.html(f"<style>{_stylesheet(css_file.stat().st_mtime)}\n:root {{ {variables} }}{extra}</style>")


def sidebar(current_title):
    with st.sidebar:
        st.html(f"""<div class="pp-brand"><img src="{art.as_url(art.logo())}" alt="">
            <div><b>Pitch<span>Pulse</span></b><small>PSL Analytics</small></div></div>""")
        for file, title, icon in PAGES:
            # The key becomes a CSS class, which is how the current page gets its green box.
            key = "nav_active" if title == current_title else f"nav_{title}"
            with st.container(key=key):
                st.page_link(file, label=title, icon=icon)
        st.divider()
        st.toggle("Light theme", value=mode.is_light(), key="light_theme_widget", help="Switch between the dark and the light look.",
                  on_change=lambda: st.session_state.update(pp_light=st.session_state["light_theme_widget"]))
        if st.button("Take the tour", icon=":material/help:", type="tertiary"):
            st.session_state["tour_step"] = 0
            st.rerun()
        if st.button("Show intro again", icon=":material/replay:", type="tertiary"):
            st.session_state["intro_seen"] = False
            st.rerun()


def page_header(title, subtitle=None, how_to=None):
    """Title and one line about the page. The "how to use" steps open from a button on the right."""
    with st.container(key="page_header"):
        left, right = st.columns([5, 1.3], vertical_alignment="top")
        with left:
            st.title(title, anchor=False)
            if subtitle:
                st.write(subtitle)
        if how_to:
            with right.container(key="how_to_box"):
                with st.popover("How to use", icon=":material/help:", width="stretch"):
                    st.markdown("\n".join(f"{n}. {step}" for n, step in enumerate(how_to, start=1)))


def _count(number, word):
    return f"{number} {word}{'' if number == 1 else 's'}"


def match_title(match, curve):
    """The match summary card: both teams, the result, where and when.
    Returns "A chasing 180 against B" and the result as text."""
    chasing, end = match["chasing_team"], curve.iloc[-1]
    defending = match["team2"] if chasing == match["team1"] else match["team1"]
    if match["chase_won"]:
        margin = f"{_count(10 - end['wkts_so_far'], 'wicket')} with {_count(end['balls_left'], 'ball')} left"
    else:
        margin = _count(match["target"] - 1 - end["runs_so_far"], "run")
    title = f"{chasing} chasing {match['target']} against {defending}"
    result = f"{match['winner']} won by {margin}"
    def side(team, role):
        logo = art.team_logo(team_code(team))
        badge = (f'<i class="logo"><img src="{logo}" alt="{escape(team)} logo"></i>' if logo
                 else f"<i>{escape(team_code(team))}</i>")
        return f'''<div class="side" style="--team:{team_colour(team)}">{badge}
            <b>{escape(team)}</b><small>{escape(role)}</small></div>'''
    date = pd.to_datetime(match["date"])
    winner = str(match["winner"])
    how = result[len(winner):].strip() if result.startswith(winner) else result
    facts = [("🎯", "Target", match["target"]), ("🏟️", "Ground", match["venue"]), ("📅", "Date", f"{date.day} {date:%B %Y}")]
    tiles = "".join(f'<div class="fact"><span class="ico" aria-hidden="true">{icon}</span><div><small>{k}</small>'
                    f'<b>{escape(str(v))}</b></div></div>' for icon, k, v in facts)
    st.html(f'''<div class="pp-match2" role="group" aria-label="{escape(title)}">
        <div class="pp-card faceoff">
          <span class="tag">Teams</span>
          <div class="row">{side(chasing, "Chasing")}<span class="vs">VS</span>{side(defending, "Defending")}</div>
        </div>
        <div class="pp-card details" style="--team:{team_colour(winner)}">
          <span class="tag">Match details</span>
          <div class="result"><span class="ico" aria-hidden="true">🏆</span>
            <div><small>Result</small><b>{escape(winner)}</b><em>{escape(how)}</em></div></div>
          <div class="facts">{tiles}</div>
        </div></div>''')
    return title, result


def key_moment_cards(points):
    """One card per turning point, in the order they happened."""
    cards = ""
    for p in points.sort_values("delivery_idx").itertuples():
        tone = "good" if p.wpa > 0 else "bad"
        cards += f'''<div class="pp-card pp-moment {tone}"><small>Over {escape(p.ball)}</small>
            <b>{escape(p.event)}</b><p>{escape(p.bowler)} to {escape(p.batter)}</p>
            <strong>{p.p_before:.0%} → {p.p_chase:.0%}</strong></div>'''
    st.html(f'<div class="pp-moments">{cards}</div>')
    st.caption("Percentages are the chasing team's chance of winning before and after the ball.")


def _start_again():
    """Forget every choice made so far, but don't show the welcome screen again."""
    st.session_state.clear()
    st.session_state["intro_seen"] = True


@contextmanager
def friendly_errors():
    """Anything that crashes inside this block becomes a short message.
    The technical details go to the terminal, where the developer can read them."""
    try:
        yield
    except Exception:
        logging.getLogger("pitchpulse").exception("A page crashed")
        st.error("Something went wrong on our side. Press Reset to start this page again.")
        st.button("Reset", icon=":material/restart_alt:", on_click=_start_again, key="crash_reset")


def footer():
    st.divider()
    st.caption("Data: Cricsheet.org")


def section_title(text):
    st.html(f'<div class="pp-section" role="heading" aria-level="2">{escape(text)}</div>')


def info_tip(text) -> str:
    """HTML for a small "i" that shows an explanation. Use it inside other HTML."""
    return f'<span class="pp-tip" tabindex="0" role="note" aria-label="{escape(text)}" data-tip="{escape(text)}">ⓘ</span>'


def panel(key):
    """A card that can hold charts, tables and widgets:  with panel("season"): ..."""
    return st.container(key=f"panel_{key}")


def hero(tagline, text, page, button, play=False):
    """The big banner on Home, with one button that opens `page`.

    The picture is a stage of layers: the photo, a floodlight glow, camera flashes and a crowd in front.
    With play=True the photo rises out of the crowd and the text slides in (all CSS, see theme.css)."""
    flashes = "".join(f'<i style="left:{x}%;top:{y}%;animation-delay:{d}s;animation-duration:{t}s"></i>'
                      for x, y, d, t in [(46, 74, 2.2, 6.5), (63, 82, 3.4, 7.3), (78, 71, 2.9, 5.9), (90, 86, 4.6, 8.1),
                                         (55, 90, 5.3, 6.9), (70, 92, 3.9, 9.2), (84, 78, 6.1, 7.7), (96, 73, 2.6, 8.6)])
    logos = "".join(f'<img src="{u}" alt="">' for u in (art.team_logo(c) for c in ("IU", "LQ", "KK", "PZ", "MS", "QG")) if u)
    with st.container(key="hero"):
        st.html(f"""<div class="pp-stage{' play' if play else ''}" aria-hidden="true">
            <div class="lights"></div><div class="flashes">{flashes}</div>
            <div class="photo logos">{logos}</div></div>""")
        st.html(f"""<div class="pp-hero{' play' if play else ''}"><h1>Pitch<span>Pulse</span></h1>
            <h2>{escape(tagline)}</h2><p>{escape(text)}</p></div>""")
        st.page_link(page, label=button, icon=":material/arrow_forward:")


def metric_card(icon, label, value, tip=None, count=None, play=False, delay=0.0):
    """A small card with one number. With `count` (a whole number) the number counts up when `play` is on;
    the text after it (like "%") is taken from `value`."""
    if count is None:
        shown = escape(str(value))
    else:
        suffix = str(value).replace(str(count), "", 1).replace('"', "")
        # The counting is drawn by CSS; the plain number is there for screen readers and copying.
        shown = (f'<span class="pp-count" style="--to:{int(count)};--suffix:\'{escape(suffix)}\'" aria-hidden="true">'
                 f'</span><span class="pp-sr">{escape(str(value))}</span>')
    style = f' style="--delay:{delay}s"' if play else ""
    st.html(f"""<div class="pp-card pp-metric{' play' if play else ''}"{style}><div class="icon"><img src="{art.as_url(art.icon(icon))}" alt=""></div><div>
        <div class="label">{escape(label)}{info_tip(tip) if tip else ''}</div>
        <div class="value">{shown}</div></div></div>""")


def icon_steps(steps):
    """steps = list of (icon name, title, short text), drawn as numbered stops on one line."""
    items = "".join(f"""<li><i>{n:02d}</i><img src="{art.as_url(art.icon(icon))}" alt="">
        <b>{escape(title)}</b><span>{escape(text)}</span></li>""" for n, (icon, title, text) in enumerate(steps, 1))
    st.html(f'<ol class="pp-icon-steps">{items}</ol>')
