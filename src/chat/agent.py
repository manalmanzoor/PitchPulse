# src/chat/agent.py
# The assistant itself. The LLM never works out a number: it picks a tool, we run the tool,
# and it explains the result. That goes round until it has an answer:
#
#   question -> LLM -> "call chase_stats" -> we run it -> LLM -> answer
#
# answer() handles one question. ask() adds the limits for one visitor.
import json
import logging
import re
from dataclasses import dataclass, field

from src.chat import llm
from src.chat.schemas import TOOL_REGISTRY, TOOL_SCHEMAS

MAX_ROUNDS = 5              # tool rounds per question
MAX_QUESTIONS = 20          # per visitor
MAX_LENGTH = 500            # characters in a question
HISTORY = 6                 # earlier messages sent along, so "what about Karachi?" works

log = logging.getLogger("pitchpulse.chat")

SYSTEM_PROMPT = """You are PitchPulse Assistant, a PSL chase analyst built on Cricsheet ball-by-ball data and the \
PitchPulse win-probability model.
- Every number you state must come from a tool result in this conversation. Never use outside knowledge for \
statistics, and never estimate probabilities or do your own calculations (no subtracting, adding or averaging).
- Copy numbers as given, or round them correctly (48.9 -> 49, never 48). Write counts exactly (83,749, not \
"over 83,000").
- If the data cannot answer (player not found, season not covered, not about the PSL), say so plainly and suggest a \
question you can answer. Call data_coverage if unsure what is covered.
- If a tool returns suggestions, ask a short "Did you mean ...?" with them. Never pick one yourself.
- Say which filters were used, and mention the sample size when it is under 5 matches.
- If a tool result has a target_note, a note or warnings, always pass them on in the answer.
- A situation needs runs needed, balls left and wickets LEFT (10 minus wickets down). 1 over = 6 balls. If one is \
missing, ask for it.
- Answer in 2-6 short sentences or a short bullet list, in plain words, without tool names. Reply in the user's \
language (English or Roman Urdu).
- Politely decline anything unrelated to PSL cricket, this data or this project."""

TOO_MANY_ROUNDS = ("That question needed more steps than I can take. "
                   "Please try a simpler one, for example about one team or one ground.")
NO_WORDS = "I couldn't put an answer into words. Please try asking in a different way."


@dataclass
class AgentResult:
    text: str
    tool_calls: list = field(default_factory=list)   # [{"name", "inputs", "output"}]
    charts: list = field(default_factory=list)
    tokens_used: int = 0
    provider: str = ""
    model: str = ""
    ok: bool = True            # False when the text is an error message, not an answer


# --- Which tools to offer -------------------------------------------------------------------
# The tool descriptions are the biggest part of every request, and the free plan limits tokens
# per minute. So when the topic is clear, only the tools for that topic are sent.

MODEL_TOOLS = {"win_probability", "explain_situation", "next_ball_outcomes", "plan_chase"}
PROJECT_TOOLS = {"project_info", "data_coverage"}
DATA_TOOLS = set(TOOL_REGISTRY) - MODEL_TOOLS

ABOUT_SITUATION = re.compile(
    r"\d+\s*(?:runs?|needed|required|more|\s)*\b(?:off|from|in)\s+\d+|chances?\b|probab|percent|%|what if|next ball"
    r"|per over|wickets? (?:falls?|left|in hand)|balls? left", re.I)
ABOUT_PROJECT = re.compile(
    r"\bmodel|accura|limitation|feature|pitchpulse|project|trained|\bbuilt|how (?:do|does) (?:this|it|the app)", re.I)
ABOUT_DATA = re.compile(
    r"\b(?:teams?|grounds?|stadium|players?|batters?|batsm[ae]n|bowlers?|match(?:es)?|seasons?|records?|best|top|most"
    r"|often|won|wins?|beat|against|vs?|strike rate|economy|wickets? taken|chasing|20\d\d)\b", re.I)


def pick_tools(question, history=()) -> list:
    """The schemas worth sending. Anything unclear gets the full set."""
    earlier = [m["text"] for m in history if m["role"] == "user"][-1:]
    text = " ".join([*earlier, question])         # "and with 3 wickets?" only makes sense with the one before
    situation, project, data = (bool(p.search(text)) for p in (ABOUT_SITUATION, ABOUT_PROJECT, ABOUT_DATA))
    if situation and not data and not project:
        wanted = MODEL_TOOLS
    elif project and not data and not situation:
        wanted = PROJECT_TOOLS
    elif data and not situation:
        wanted = DATA_TOOLS
    else:
        return TOOL_SCHEMAS
    return [s for s in TOOL_SCHEMAS if s["name"] in wanted]


# --- Running one tool --------------------------------------------------------------------------

def check_arguments(schema, arguments) -> tuple:
    """Compare what the LLM sent with the schema. Returns (clean arguments, problem or None).

    Harmless slips are repaired: "35" becomes 35, and empty values are dropped.
    """
    if not isinstance(arguments, dict):
        return {}, "The arguments were not valid JSON."
    allowed = schema["parameters"]["properties"]
    clean = {}
    for name, value in arguments.items():
        if name not in allowed:
            return {}, f"There is no argument called {name}. Use only: {', '.join(allowed) or 'none'}."
        if value is None or value == "":
            continue
        kind = allowed[name]["type"]
        if kind == "integer":
            try:
                number = float(value)
                value = int(number) if number == int(number) and not isinstance(value, bool) else None
            except (TypeError, ValueError, OverflowError):
                value = None
        elif kind == "boolean":
            value = {"true": True, "false": False}.get(str(value).lower())
        elif kind == "string":
            value = str(value) if isinstance(value, (str, int, float)) else None
            if value and "enum" in allowed[name]:
                value = value.lower() if value.lower() in allowed[name]["enum"] else None
        if value is None:
            options = f" It must be one of: {', '.join(allowed[name]['enum'])}." if "enum" in allowed[name] else ""
            return {}, f"Argument {name} is invalid: it must be of type {kind}.{options}"
        clean[name] = value
    missing = [name for name in schema["parameters"]["required"] if name not in clean]
    return (clean, f"Argument {missing[0]} is missing.") if missing else (clean, None)


# "target 180", "target of 180", "chasing 200", "chase of 200"
TARGET_IN_QUESTION = re.compile(r"\b(?:target|chasing|chase of)\D{0,6}?(\d{2,3})\b(?!\s*(?:\+|or more|and above))", re.I)


def fill_target(question, name, arguments):
    """The LLM sometimes leaves out a target the user did give ("... target 180"); the tool would then
    assume 170. If the question says it plainly, pass it on."""
    found = TARGET_IN_QUESTION.search(question)
    schema = next((s for s in TOOL_SCHEMAS if s["name"] == name), None)
    if (found and schema and "target" in schema["parameters"]["properties"]
            and isinstance(arguments, dict) and arguments.get("target") in (None, "")):
        return {**arguments, "target": int(found[1])}
    return arguments


def run_tool(name, arguments) -> tuple:
    """Run one tool. Returns (arguments used, result). Problems become {"error": ...}, so the LLM can recover."""
    schema = next((s for s in TOOL_SCHEMAS if s["name"] == name), None)
    if schema is None:
        return arguments or {}, {"error": f"There is no tool called {name}."}
    clean, problem = check_arguments(schema, arguments)
    if problem:
        return arguments or {}, {"error": problem}
    try:
        return clean, TOOL_REGISTRY[name](**clean)
    except Exception:
        log.exception("The tool %s crashed", name)
        return clean, {"error": "This tool failed. Try other inputs or another tool."}


# --- One question -------------------------------------------------------------------------------

def answer(question, history=(), on_step=None, chat=llm.chat, provider=None, model=None) -> AgentResult:
    """Answer one question.

    history  earlier messages: [{"role": "user" or "assistant", "text": ...}]
    on_step  called with each tool's name, so the page can show what is happening
    chat     the function that asks the LLM; the tests pass in a fake one
    """
    config = llm.settings(provider, model)
    result = AgentResult("", provider=config["provider"], model=config["model"])
    history = list(history)[-HISTORY:]
    schemas = pick_tools(question, history)
    messages = [*history, {"role": "user", "text": question}]

    for round_number in range(MAX_ROUNDS + 1):    # the extra round is only for the final answer
        try:
            reply = chat(messages, schemas, SYSTEM_PROMPT, provider=provider, model=model)
        except llm.LLMError as problem:
            result.text, result.ok = str(problem), False
            return result
        result.tokens_used += reply.usage["input"] + reply.usage["output"]
        if not reply.tool_calls:
            result.text, result.ok = reply.text.strip() or NO_WORDS, bool(reply.text.strip())
            return result
        if round_number == MAX_ROUNDS:
            break

        messages.append({"role": "assistant", "text": reply.text, "tool_calls": reply.tool_calls})
        for call in reply.tool_calls:
            if on_step:
                on_step(call["name"])
            inputs, output = run_tool(call["name"], fill_target(question, call["name"], call["arguments"]))
            chart = output.get("chart")
            if chart:
                result.charts.append(chart)
            # The page draws the chart. The LLM doesn't need it, and it would cost tokens.
            output = {key: value for key, value in output.items() if key != "chart"}
            result.tool_calls.append({"name": call["name"], "inputs": inputs, "output": output})
            messages.append({"role": "tool", "id": call["id"], "name": call["name"],
                             "text": json.dumps(output, ensure_ascii=False, separators=(",", ":"))})

    result.text, result.ok = TOO_MANY_ROUNDS, False
    return result


# --- One visitor ----------------------------------------------------------------------------------

# "What about Karachi?" depends on what was said before, so its answer can't be reused.
FOLLOW_UP = re.compile(r"^(?:and|but|so|aur)\b|^why\W*$|\b(?:what|how) about\b"
                       r"|\b(?:it|its|that|this|those|these|they|them|their|he|his|him|there|same|instead)\b", re.I)


def questions_used(state) -> int:
    return state.get("chat_used", 0)


def clear(state):
    """Forget the conversation. The number of questions used stays."""
    state["chat_history"] = []


def ask(question, state, **options) -> AgentResult:
    """answer() with the visitor's limits. `state` is st.session_state, or a plain dictionary in tests."""
    question = " ".join(question.split())
    if not question:
        return AgentResult("Please type a question first.", ok=False)
    if len(question) > MAX_LENGTH:
        return AgentResult(f"That question is too long. Please keep it under {MAX_LENGTH} characters.", ok=False)

    history = list(state.get("chat_history", []))
    cache = dict(state.get("chat_cache", {}))
    follow_up = bool(FOLLOW_UP.search(question))
    key = question.lower()
    result = None if follow_up else cache.get(key)
    if result is None:
        if questions_used(state) >= MAX_QUESTIONS:
            return AgentResult("Demo limit reached — refresh later.", ok=False)
        result = answer(question, history, **options)
        if result.tokens_used:                    # it used some of the quota, whether or not it worked
            state["chat_used"] = questions_used(state) + 1
        if not result.ok:
            return result                         # errors are not remembered
        if not follow_up:
            cache[key] = result
            state["chat_cache"] = cache
    state["chat_history"] = [*history, {"role": "user", "text": question},
                             {"role": "assistant", "text": result.text}][-HISTORY:]
    return result
