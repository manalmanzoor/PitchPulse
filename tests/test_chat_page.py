# Checks the chat page, the "Ask about this" buttons and the match story, all without an API key:
# the LLM is replaced by fakes, so nothing leaves the computer.
import json

import pytest

from app.ui import chat as chat_ui
from src.chat import agent, llm, story
from src.chat.agent import AgentResult
from src.chat.llm import LLMError, LLMResponse
from tests.test_app import button, html, open_app, open_page

CHAT = "views/5_Ask_PitchPulse.py"


@pytest.fixture
def key_ready(monkeypatch):
    """Pretend a key is set, and answer every question with a fixed reply and one tool call."""
    asked = []

    def fake_answer(question, history, **_):
        asked.append(question)
        return AgentResult("Sharjah is the best ground: **68.6%** of chases won.", tokens_used=100,
                           tool_calls=[{"name": "chase_stats", "inputs": {"by": "venue"}, "output": {"sample_size": 339}}])

    monkeypatch.setattr(llm, "is_ready", lambda provider=None: True)
    monkeypatch.setattr(agent, "answer", fake_answer)
    return asked


def test_without_a_key_the_page_explains_the_setup(monkeypatch):
    monkeypatch.setattr(llm, "is_ready", lambda provider=None: False)
    page = open_page(CHAT)
    assert "needs a free Groq API key" in " ".join(m.value for m in page.markdown)
    assert not page.chat_input


def test_the_page_is_in_the_sidebar():
    from app.ui.components import PAGES
    assert any(path == CHAT for path, *_ in PAGES)


def test_a_starter_question_is_answered(key_ready):
    page = open_page(CHAT)
    button(page, "Which ground is best for chasing?").click().run()
    assert key_ready == ["Which ground is best for chasing?"]
    assert "68.6%" in " ".join(m.value for m in page.markdown)
    assert page.session_state["chat_used"] == 1
    assert any(e.label == "How I got this" for e in page.expander)


def test_clear_chat_empties_the_log(key_ready):
    page = open_page(CHAT)
    page.chat_input[0].set_value("How accurate is the model?").run()
    assert len(page.session_state["chat_log"]) == 1
    button(page, "Clear chat").click().run()
    assert page.session_state["chat_log"] == []


def test_what_if_sends_its_situation_to_the_chat(key_ready):
    page = open_page("views/2_What_If.py")
    button(page, "Ask about this").click().run()
    assert "Ready to ask:" in " ".join(m.value for m in page.markdown)
    button(page, "Ask this").click().run()
    assert key_ready == ["Explain this situation: need 35 off 18 with 4 wickets left (target 170)."]


def test_feedback_is_saved_as_one_line(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_ui, "FEEDBACK_FILE", tmp_path / "feedback.jsonl")
    chat_ui.save_feedback("Q?", "A.", "up")
    chat_ui.save_feedback("Q2?", "B.", "down")
    lines = [json.loads(line) for line in (tmp_path / "feedback.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [line["rating"] for line in lines] == ["up", "down"]
    assert lines[0]["question"] == "Q?"


def test_situation_question_wording():
    assert chat_ui.situation_question(12, 6, 3, 170) == \
        "Explain this situation: need 12 off 6 with 3 wickets left (target 170)."


# --- Match story ---------------------------------------------------------------------------

def first_match():
    from app.ui.data import load_matches
    return load_matches()["match_id"].iloc[0]


def test_story_gets_only_the_match_facts_and_no_tools():
    seen = {}

    def fake_chat(messages, tools, system, **_):
        seen.update(messages=messages, tools=tools, system=system)
        return LLMResponse(text="A tight chase.", usage={"input": 50, "output": 20})

    result = story.write_story(first_match(), chat=fake_chat)
    assert result.ok and result.text == "A tight chase." and result.tokens_used == 70
    assert seen["tools"] == []
    assert "Use ONLY the facts" in seen["system"]
    assert result.based_on and all("%" in line for line in result.based_on)


def test_story_problems_become_messages():
    def broken(*_, **__):
        raise LLMError(llm.BUSY)
    assert story.write_story(first_match(), chat=broken) == story.Story(llm.BUSY, ok=False)
    assert not story.write_story("no-such-match").ok


def test_a_draft_with_a_made_up_number_is_rewritten_once():
    drafts = iter(["They hit a 33-run burst.", "They won.", "unused"])
    seen = []

    def fake_chat(messages, tools, system, **_):
        seen.append(messages[-1]["text"])
        return LLMResponse(text=next(drafts), usage={"input": 5, "output": 5})

    result = story.write_story(first_match(), chat=fake_chat)
    assert result.text == "They won." and result.tokens_used == 20
    assert len(seen) == 2 and "33" in seen[1] and "not in the facts" in seen[1]


def test_story_problems_spot_long_drafts_and_new_numbers():
    facts = '{"target": 202, "chase_win_pct": 54}'
    assert story.problems("Chasing 202 they reached 54% by the 12th over.", facts) == []
    assert "not in the facts: 33" in story.problems("A 33-run burst.", facts)[0]
    assert "words" in story.problems("word " * 200, facts)[0]


def test_numbers_in():
    assert story.numbers_in("1,204 runs, 62.4% and 9") == {"1204", "62.4", "9"}


def test_story_is_written_once_and_can_be_closed(monkeypatch):
    written = []

    def fake_story(match_id, **_):
        written.append(match_id)
        return story.Story("They won it in the last over.", ["19.5: X to Y, six (40% → 80%)"], tokens_used=10)

    monkeypatch.setattr(llm, "is_ready", lambda provider=None: True)
    monkeypatch.setattr(story, "write_story", fake_story)
    page = open_app().switch_page("views/1_Match_Replay.py").run()
    button(page, "Write match story").click().run()
    assert "They won it in the last over." in html(page) and "Based on:" in html(page)
    button(page, "Close").click().run()          # the card can be closed...
    assert "They won it in the last over." not in html(page)
    button(page, "Show match story").click().run()   # ...and opened again from the saved story
    assert "They won it in the last over." in html(page)
    assert len(written) == 1
    assert page.session_state["chat_used"] == 1
