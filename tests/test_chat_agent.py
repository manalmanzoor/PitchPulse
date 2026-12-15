# Checks the assistant without any API key: a fake LLM replies from a script.
import json
from types import SimpleNamespace as Obj

import pytest

from src.chat import agent, llm
from src.chat.llm import LLMError, LLMResponse
from src.chat.schemas import TOOL_SCHEMAS


class FakeLLM:
    """Gives the scripted replies one by one (the last one again and again) and remembers what it was sent."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def __call__(self, messages, tools, system, **_):
        self.seen.append({"messages": [dict(m) for m in messages], "tools": [t["name"] for t in tools]})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


def says(text):
    return LLMResponse(text=text, usage={"input": 10, "output": 5})


def calls(name, arguments, id="call_1"):
    return LLMResponse(tool_calls=[{"id": id, "name": name, "arguments": arguments}], stop_reason="tools",
                       usage={"input": 10, "output": 5})


# --- The loop -----------------------------------------------------------------------------

def test_runs_the_tool_and_returns_the_answer():
    fake, steps = FakeLLM(calls("chase_stats", {"venue": "Gaddafi", "min_target": 180}), says("They win 39.6%.")), []
    result = agent.answer("How often do teams win chasing 180+ at Gaddafi?", on_step=steps.append, chat=fake)
    assert result.ok and result.text == "They win 39.6%." and result.tokens_used == 30
    assert steps == ["chase_stats"] and result.tool_calls[0]["output"]["summary"]["chase_win_pct"] == 39.6
    # The result went back to the LLM without the chart, which is kept for the page.
    sent = fake.seen[1]["messages"][-1]
    assert sent["role"] == "tool" and sent["id"] == "call_1" and "chart" not in json.loads(sent["text"])
    assert len(result.charts) == 1


def test_stops_after_five_rounds():
    fake = FakeLLM(calls("data_coverage", {}))
    result = agent.answer("Tell me everything", chat=fake)
    assert not result.ok and result.text == agent.TOO_MANY_ROUNDS
    assert len(result.tool_calls) == agent.MAX_ROUNDS == 5


@pytest.mark.parametrize("name, arguments, words", [
    ("chase_stats", None, "not valid JSON"), ("chase_stats", {"city": "Lahore"}, "no argument called city"),
    ("win_probability", {"runs_needed": 35}, "balls_left is missing"),
    ("win_probability", {"runs_needed": "lots", "balls_left": 18, "wickets_left": 4}, "runs_needed is invalid"),
    ("phase_stats", {"phase": "overtime"}, "one of: powerplay"), ("delete_everything", {}, "no tool called"),
])
def test_bad_tool_calls_are_explained_to_the_llm(name, arguments, words):
    fake = FakeLLM(calls(name, arguments), says("Sorry, let me ask differently."))
    result = agent.answer("Anything", chat=fake)
    assert result.ok and words in json.loads(fake.seen[1]["messages"][-1]["text"])["error"]


def test_small_slips_are_repaired():
    inputs, output = agent.run_tool("win_probability", {"runs_needed": "35", "balls_left": 18.0, "wickets_left": 4,
                                                        "target": None})
    assert inputs == {"runs_needed": 35, "balls_left": 18, "wickets_left": 4} and "error" not in output


def test_a_crashing_tool_is_caught(monkeypatch):
    monkeypatch.setitem(agent.TOOL_REGISTRY, "data_coverage", lambda: 1 / 0)
    fake = FakeLLM(calls("data_coverage", {}), says("Something failed."))
    assert agent.answer("What do you cover?", chat=fake).ok
    assert "failed" in fake.seen[1]["messages"][-1]["text"]


def test_llm_errors_become_a_message():
    result = agent.answer("Hello", chat=FakeLLM(LLMError(llm.BUSY)))
    assert not result.ok and result.text == llm.BUSY


# --- Offering only the tools that fit ----------------------------------------------------------

@pytest.mark.parametrize("question, needed", [
    ("Which ground is best for chasing?", "chase_stats"), ("How often do teams win chasing 180+?", "chase_stats"),
    ("Best death-over batters in chases?", "top_players"), ("How did Babar do?", "batter_stats"),
    ("Why is 35 off 18 with 4 wickets only around 43%?", "explain_situation"),
    ("What matters most to the model?", "project_info"), ("How accurate is the model?", "project_info"),
    ("What are its limitations?", "project_info"),
    ("Need 62 off 36 with 6 wickets — what per over keeps it above 50%?", "plan_chase"),
    ("Why do Lahore only have a 34% chance if they need 50 off 24 with 5 wickets left?", "explain_situation"),
    ("Lahore ko 35 runs chahiye 18 balls mein", "win_probability"),
])
def test_the_needed_tool_is_always_offered(question, needed):
    assert needed in [s["name"] for s in agent.pick_tools(question)]


def test_clear_questions_send_fewer_tools():
    assert len(agent.pick_tools("How accurate is the model?")) < 5
    assert agent.pick_tools("hello") == TOOL_SCHEMAS


# --- One visitor -----------------------------------------------------------------------------------

def test_question_limit():
    state, fake = {}, FakeLLM(says("Yes."))
    for n in range(agent.MAX_QUESTIONS):
        assert agent.ask(f"Question {n}", state, chat=fake).ok
    blocked = agent.ask("One more", state, chat=fake)
    assert not blocked.ok and "Demo limit reached" in blocked.text
    assert len(fake.seen) == agent.questions_used(state) == 20
    assert agent.ask("question 3", state, chat=fake).ok          # already answered, so it is free


def test_same_question_is_answered_from_memory():
    state, fake = {}, FakeLLM(says("339 matches."))
    agent.ask("How many matches?", state, chat=fake)
    agent.ask("  how many MATCHES? ", state, chat=fake)
    assert len(fake.seen) == 1 and agent.questions_used(state) == 1


def test_follow_ups_see_the_conversation_and_are_not_reused():
    state, fake = {}, FakeLLM(says("Answer."))
    agent.ask("How often does Lahore win?", state, chat=fake)
    for _ in range(2):
        agent.ask("What about Karachi?", state, chat=fake)
    assert len(fake.seen) == 3
    assert [m["text"] for m in fake.seen[1]["messages"]] == ["How often does Lahore win?", "Answer.", "What about Karachi?"]
    assert max(len(s["messages"]) for s in fake.seen) <= agent.HISTORY + 1


@pytest.mark.parametrize("question", ["", "   ", "x" * 501])
def test_empty_and_long_questions_never_reach_the_llm(question):
    fake = FakeLLM(says("Hi"))
    assert not agent.ask(question, {}, chat=fake).ok and not fake.seen


def test_errors_are_not_remembered():
    state = {}
    assert not agent.ask("How many matches?", state, chat=FakeLLM(LLMError(llm.BUSY))).ok
    assert agent.questions_used(state) == 0
    assert agent.ask("How many matches?", state, chat=FakeLLM(says("339."))).text == "339."


# --- The adapter: the same conversation in both formats -----------------------------------------------

CONVERSATION = [
    {"role": "user", "text": "Compare them"},
    {"role": "assistant", "text": "", "tool_calls": [
        {"id": "a", "name": "team_record", "arguments": {"team": "Lahore"}},
        {"id": "b", "name": "team_record", "arguments": {"team": "Karachi"}}]},
    {"role": "tool", "id": "a", "name": "team_record", "text": "{}"},
    {"role": "tool", "id": "b", "name": "team_record", "text": "{}"},
]


def test_openai_format():
    request = llm.to_openai(CONVERSATION, TOOL_SCHEMAS[:1], "Be brief")
    assert [m["role"] for m in request["messages"]] == ["system", "user", "assistant", "tool", "tool"]
    call = request["messages"][2]["tool_calls"][0]
    assert call["type"] == "function" and json.loads(call["function"]["arguments"]) == {"team": "Lahore"}
    assert request["messages"][3]["tool_call_id"] == "a"
    team = llm.to_openai([], [TOOL_SCHEMAS[2]], "")["tools"][0]["function"]["parameters"]["properties"]
    assert team["team"]["type"] == "string" and team["season_from"]["type"] == ["string", "null"]
    assert "tools" not in llm.to_openai(CONVERSATION, [], "Be brief")


def test_anthropic_format():
    request = llm.to_anthropic(CONVERSATION, TOOL_SCHEMAS[:1], "Be brief")
    assert request["system"] == "Be brief" and [m["role"] for m in request["messages"]] == ["user", "assistant", "user"]
    assert request["messages"][1]["content"][0] == {
        "type": "tool_use", "id": "a", "name": "team_record", "input": {"team": "Lahore"}}
    assert [block["tool_use_id"] for block in request["messages"][2]["content"]] == ["a", "b"]
    assert set(request["tools"][0]) == {"name", "description", "input_schema"}


def test_both_replies_come_back_in_our_format():
    function = Obj(name="team_record", arguments='{"team": "Lahore"}')
    groq = llm.from_openai(Obj(usage=Obj(prompt_tokens=7, completion_tokens=3), choices=[Obj(
        finish_reason="tool_calls", message=Obj(content=None, tool_calls=[Obj(id="a", function=function)]))]))
    claude = llm.from_anthropic(Obj(usage=Obj(input_tokens=7, output_tokens=3), stop_reason="tool_use", content=[
        Obj(type="tool_use", id="a", name="team_record", input={"team": "Lahore"})]))
    assert groq == claude and groq.tool_calls[0]["arguments"] == {"team": "Lahore"} and groq.stop_reason == "tools"


def test_unreadable_arguments_do_not_crash():
    function = Obj(name="team_record", arguments='{"team": ')
    reply = llm.from_openai(Obj(usage=None, choices=[Obj(
        finish_reason="tool_calls", message=Obj(content="", tool_calls=[Obj(id="a", function=function)]))]))
    assert reply.tool_calls[0]["arguments"] is None


class FakeError(Exception):
    def __init__(self, status, retry_after=None, body=None):
        super().__init__("secret key gsk_12345")
        self.status_code, self.body = status, body
        self.response = Obj(headers={"retry-after": retry_after} if retry_after else {})


@pytest.mark.parametrize("error, tries, waited, message", [
    (FakeError(429, "3"), 2, [3.0], llm.BUSY), (FakeError(429, "60"), 1, [], llm.BUSY),
    (FakeError(503), 2, [2], llm.OFFLINE), (ConnectionError(), 2, [2], llm.OFFLINE),
    (FakeError(401), 1, [], llm.BAD_KEY), (FakeError(400), 1, [], llm.BROKEN),
    (FakeError(400, body={"code": "tool_use_failed"}), 2, [0], llm.BROKEN),
])
def test_retries(monkeypatch, caplog, error, tries, waited, message):
    asked, slept = [], []

    def fail(*_):
        asked.append(1)
        raise error

    monkeypatch.setitem(llm.PROVIDERS, "groq", fail)
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    with pytest.raises(LLMError) as raised:
        llm.chat([], [], "", provider="groq")
    assert str(raised.value) == message and len(asked) == tries and slept == waited
    assert "gsk_" not in caplog.text                     # the key must never reach the log


@pytest.mark.parametrize("secrets, provider, model, ready", [
    ({}, "groq", llm.DEFAULT_MODELS["groq"], False),
    ({"GROQ_API_KEY": "paste-your-groq-key-here"}, "groq", llm.DEFAULT_MODELS["groq"], False),
    ({"GROQ_API_KEY": "gsk_x", "LLM_MODEL": "openai/gpt-oss-20b"}, "groq", "openai/gpt-oss-20b", True),
    ({"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "x"}, "anthropic", llm.DEFAULT_MODELS["anthropic"], True),
    ({"LLM_PROVIDER": "nonsense"}, "groq", llm.DEFAULT_MODELS["groq"], False),
])
def test_settings(monkeypatch, secrets, provider, model, ready):
    monkeypatch.setattr("streamlit.secrets", secrets)
    found = llm.settings()
    assert (found["provider"], found["model"], llm.is_ready()) == (provider, model, ready)


def test_a_target_in_the_question_is_passed_on():
    asked = {"runs_needed": 62, "balls_left": 36, "wickets_left": 6}
    assert agent.fill_target("Need 62 off 36, target 180?", "plan_chase", asked)["target"] == 180
    assert agent.fill_target("Need 62 off 36, target of 180?", "plan_chase", {**asked, "target": 200})["target"] == 200
    assert "target" not in agent.fill_target("Need 62 off 36?", "plan_chase", asked)
    assert "target" not in agent.fill_target("target 180", "team_record", {"team": "Lahore"})
    assert agent.fill_target("Chasing 200, we need 80 off 42", "win_probability", asked)["target"] == 200
    assert "target" not in agent.fill_target("How often do teams win chasing 180+?", "win_probability", asked)
