# src/chat/story.py
# "Write match story": a short report about one match, written by the LLM from that match's
# real numbers. It gets the facts and no tools, so it can only retell what we give it.
import json
import re
from dataclasses import dataclass, field

from src.chat import llm
from src.chat.tools import match_story_data

SYSTEM_PROMPT = """You write short PSL match reports for the PitchPulse app.
- Use ONLY the facts in the JSON you are given. Every number you write must appear in it. Do not add player \
details, scores or events from your own knowledge.
- "chase_win_pct" values are the PitchPulse model's estimate of the chasing team's chance of winning at that moment.
  "points_gained" and "points_lost" are percentage points of that chance (say "a 36-point swing", not "36 points").
- Write between 120 and 170 words in 2 short paragraphs, past tense, plain English, no headings or bullet points.
  Mention at most 4 of the key balls: a short story is better than a complete one.
- Tell the story in time order (overs are numbered from 1; a ball like 18.6 is in over 19): the target, how the
  chance moved, the decisive balls, the result."""


@dataclass
class Story:
    text: str
    based_on: list = field(default_factory=list)   # the turning points it was given
    ok: bool = True
    tokens_used: int = 0


MAX_WORDS = 190        # the prompt asks for 170; a little over is fine
KEY_BALLS = 4          # the biggest turning points it is given


def numbers_in(text) -> set:
    """Every number in a text, without commas: "1,204" and "62.4%" give {"1204", "62.4"}."""
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def problems(text, facts) -> list:
    """What is wrong with a draft: too long, or a number that is not in the facts.
    Small whole numbers (up to 20) are allowed: they name overs, wickets and balls ("the 18th over")."""
    found = []
    if len(text.split()) > MAX_WORDS:
        found.append(f"it is {len(text.split())} words; keep it under 170")
    made_up = {n for n in numbers_in(text) - numbers_in(facts) if not (n.isdigit() and int(n) <= 20)}
    if made_up:
        found.append(f"these numbers are not in the facts: {', '.join(sorted(made_up))}; do not calculate new ones")
    return found


def write_story(match_id, chat=llm.chat) -> Story:
    data = match_story_data(match_id)
    if "error" in data:
        return Story(data["error"], ok=False)
    data.pop("filters_used", None)
    data.pop("sample_size", None)
    # The table comes biggest swing first: keep the biggest few, then put them in time order.
    data["table"] = sorted(data["table"][:KEY_BALLS], key=lambda p: float(p["over"]))
    based_on = [f"{p['over']}: {p['bowler']} to {p['batter']}, {p['what']} "
                f"({p['chase_win_pct_before']}% → {p['chase_win_pct_after']}%)" for p in data["table"]]
    facts = json.dumps(data, ensure_ascii=False)
    messages = [{"role": "user", "text": "Write the match report from these facts:\n" + facts}]
    tokens = 0
    # One draft, and one rewrite if the draft breaks a rule. The second draft is used either way.
    for attempt in range(2):
        try:
            reply = chat(messages, [], SYSTEM_PROMPT)
        except llm.LLMError as problem:
            return Story(str(problem), ok=False, tokens_used=tokens)
        tokens += reply.usage["input"] + reply.usage["output"]
        text = reply.text.strip()
        wrong = problems(text, facts) if text else ["it was empty"]
        if not wrong or attempt == 1:
            break
        messages += [{"role": "assistant", "text": text},
                     {"role": "user", "text": "Please rewrite it: " + "; ".join(wrong) + "."}]
    if not text:
        return Story("The story could not be written. Please try again.", ok=False, tokens_used=tokens)
    return Story(text, based_on, tokens_used=tokens)
