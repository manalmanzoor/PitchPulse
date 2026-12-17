# Opens every page the way Streamlit would and checks that nothing crashes.
import pytest
from streamlit.testing.v1 import AppTest

from src.paths import ROOT

PAGES = ["views/0_Home.py", "views/1_Match_Replay.py", "views/2_What_If.py", "views/3_Turning_Points.py",
         "views/4_Grounds_and_Players.py"]


def open_app(intro_seen=True):
    # The first page opened also loads the model and the data, which can take over a minute on a busy computer.
    app = AppTest.from_file(str(ROOT / "app" / "Home.py"), default_timeout=180)
    if intro_seen:
        app.session_state["intro_seen"] = True
    return app.run()


def open_page(name):
    """Open the app as a visitor would, then go to one page."""
    return open_app().switch_page(name).run()


def button(app, label):
    return next(b for b in app.button if b.label == label)


def html(page):
    """All our own HTML on the page, without the stylesheet (it mentions every class name)."""
    return " ".join(b.proto.body for b in page.get("html") if "<style>" not in b.proto.body)


@pytest.fixture(autouse=True)
def no_hidden_crashes(caplog):
    """The app hides crashes behind a friendly message, so look for them in the log instead."""
    yield
    assert "A page crashed" not in caplog.text


@pytest.mark.parametrize("name", PAGES)
def test_page_opens(name):
    page = open_page(name)
    assert not page.exception
    assert any("Cricsheet.org" in c.value for c in page.caption)


def test_welcome_screen_shows_once():
    app = open_app(intro_seen=False)
    assert not app.exception and not app.caption      # only the welcome screen, no page behind it
    button(app, "Get started").click().run()
    assert not app.exception and app.caption
    app.switch_page("views/2_What_If.py").run()
    assert "Get started" not in [b.label for b in app.button]
    button(app, "Show intro again").click().run()
    assert "Get started" in [b.label for b in app.button]


def test_tour_opens_from_the_welcome_screen():
    app = open_app(intro_seen=False)
    button(app, "Take the 30-second tour").click().run()
    assert not app.exception and app.session_state["tour_step"] == 0
    button(app, "Next").click().run()
    assert app.session_state["tour_step"] == 1


def test_replay_opens_on_a_close_match_and_handles_empty_filters():
    page = open_page("views/1_Match_Replay.py")
    assert "Lahore Qalandars" in page.selectbox[2].format_func(page.selectbox[2].value)
    page.selectbox[0].set_value("2015/16").run()
    page.selectbox[1].set_value("Rawalpindiz").run()    # joined in 2026, so nothing to show
    assert not page.exception and "No full 20-over chases" in page.info[0].value
    button(page, "Reset filters").click().run()
    assert not page.exception and not page.info and page.selectbox[0].value == "All seasons"


@pytest.mark.parametrize("params, found", [
    ({"match": "1475265", "ball": "100"}, True),
    ({"match": "1475265", "ball": "99999"}, True),       # past the end: opens at the last ball
    ({"match": "1475265", "ball": "-3x"}, True),
    ({"match": "<b>nonsense"}, False),
])
def test_shared_links(params, found):
    app = open_app()
    for key, value in params.items():
        app.query_params[key] = value
    page = app.switch_page("views/1_Match_Replay.py").run()
    assert not page.exception
    assert (page.selectbox[2].value == "1475265") == found
    assert bool(page.warning) != found


def test_what_if_receives_the_replay_situation():
    app = open_app()
    app.session_state["what_if_from"] = {"runs_needed": 13, "balls_left": 6, "wickets_left": 7, "target": 202}
    page = app.switch_page("views/2_What_If.py").run()
    assert [box.value for box in page.number_input] == [13, 6, 7, 202]


def numbers(page):
    return [box.value for box in page.number_input]


def test_what_if_text_fills_the_numbers():
    page = open_page("views/2_What_If.py")
    page.text_input[0].set_value("need 12 off 2 overs, 6 wickets down").run()
    assert numbers(page)[:3] == [12, 12, 4]
    for nonsense in ("hello", "need 12 off 300 balls", "-5 off 6", "need 5 off 0", "9" * 100 + " off 5"):
        page.text_input[0].set_value(nonsense).run()
        assert "pp-error" in html(page)
        assert numbers(page)[:3] == [12, 12, 4]      # a bad sentence changes nothing


def test_what_if_explains_impossible_numbers():
    page = open_page("views/2_What_If.py")
    assert "pp-gauge" in html(page)
    page.number_input[3].set_value(5).run()          # target smaller than the runs needed
    assert "more than the target" in html(page) and "pp-gauge" not in html(page)
    page.number_input[3].set_value(170).run()
    page.number_input[2].set_value(0).run()
    assert "All out" in html(page)


def test_what_if_presets():
    page = open_page("views/2_What_If.py")
    for label, expected in {"Last-over thriller": [12, 6, 3], "Cruising": [40, 48, 8],
                            "Collapse": [70, 42, 3], "Powerplay start": [180, 120, 10]}.items():
        next(b for b in page.button if b.label.startswith(label)).click().run()
        assert numbers(page)[:3] == expected
        assert "pp-gauge" in html(page) and "pp-note" not in html(page)


def test_a_crash_shows_a_friendly_message(monkeypatch, caplog):
    page = open_page("views/2_What_If.py")
    with monkeypatch.context() as broken:
        broken.setattr("src.what_if.win_prob_state", lambda *a, **k: 1 / 0)
        page.number_input[0].set_value(20).run()
        assert not page.exception and "Something went wrong" in page.error[0].value
        assert "ZeroDivisionError" in caplog.text       # details are in the terminal
    button(page, "Reset").click().run()
    assert not page.error and "pp-gauge" in html(page)
    assert numbers(page) == [35, 18, 4, 170]
    caplog.clear()


def test_turning_points_filter():
    page = open_page("views/3_Turning_Points.py")
    page.selectbox[1].set_value("Lahore Qalandars").run()
    assert not page.exception
    assert page.dataframe[0].value["Match"].str.contains("Lahore Qalandars").all()


def test_stylesheet_has_nothing_that_looks_like_a_tag():
    # Streamlit cleans st.html and drops a whole style block whose text contains "<" before a letter,
    # which would silently remove every style in the app.
    import re
    css = (ROOT / "app" / "ui" / "theme.css").read_text(encoding="utf-8")
    assert not re.search(r"<[/\w]", css)
