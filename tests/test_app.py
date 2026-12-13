# Opens every page the way Streamlit would and checks that nothing crashes.
import pytest
from streamlit.testing.v1 import AppTest

from src.paths import ROOT

PAGES = ["views/0_Home.py", "views/1_Match_Replay.py", "views/2_What_If.py", "views/3_Turning_Points.py",
         "views/4_Grounds_and_Players.py"]


def open_app(intro_seen=True):
    app = AppTest.from_file(str(ROOT / "app" / "Home.py"), default_timeout=60)
    if intro_seen:
        app.session_state["intro_seen"] = True
    return app.run()


def open_page(name):
    """Open the app as a visitor would, then go to one page."""
    return open_app().switch_page(name).run()


def button(app, label):
    return next(b for b in app.button if b.label == label)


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


def test_replay_jump_and_filters():
    page = open_page("views/1_Match_Replay.py")
    page.slider[1].set_value(0).run()
    assert not page.exception
    metrics = {m.label: m.value for m in page.metric}
    assert metrics["Balls left"] == "120" and metrics["Wickets left"] == "10"
    page.selectbox[0].set_value("2015/16").run()
    page.selectbox[1].set_value("Rawalpindiz").run()    # joined in 2026, so nothing to show
    assert not page.exception and "No full 20-over chases" in page.info[0].value


def test_replay_play_runs_to_the_end():
    page = open_page("views/1_Match_Replay.py")
    last = page.slider[1].value
    page.slider[1].set_value(last - 3).run()
    page.slider[0].set_value(4).run()
    button(page, "▶ Play").click().run()
    assert not page.exception and page.slider[1].value == last


def test_what_if_text_fills_the_numbers():
    page = open_page("views/2_What_If.py")
    page.text_input[0].set_value("need 12 off 2 overs, 6 wickets down").run()
    assert [box.value for box in page.number_input][:3] == [12, 12, 4]
    page.text_input[0].set_value("need 12 off 300 balls").run()
    assert not page.exception and page.warning
    assert page.number_input[1].value == 12      # impossible numbers are not copied
    page.number_input[3].set_value(5).run()      # target smaller than the runs needed
    assert not page.exception and page.error


def test_turning_points_filter():
    page = open_page("views/3_Turning_Points.py")
    page.selectbox[1].set_value("Lahore Qalandars").run()
    assert not page.exception
    assert page.dataframe[0].value["Match"].str.contains("Lahore Qalandars").all()
