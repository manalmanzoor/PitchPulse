# src/chat/llm.py
# The only file that talks to an LLM company. Everything else calls chat() and gets the same
# kind of answer back, whichever provider is chosen in .streamlit/secrets.toml.
#
#   groq       free plan (default), called through the `openai` package
#   anthropic  paid, called through the `anthropic` package
#
# Our own message format, which the two _ask functions translate:
#   {"role": "user", "text": ...}
#   {"role": "assistant", "text": ..., "tool_calls": [{"id", "name", "arguments"}]}
#   {"role": "tool", "id": ..., "name": ..., "text": ...}      what a tool returned
import json
import logging
import time
from dataclasses import dataclass, field

GROQ_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODELS = {"groq": "openai/gpt-oss-120b", "anthropic": "claude-haiku-5-5"}
MAX_TOKENS = 800           # longest reply
TIMEOUT = 45               # seconds
LONGEST_WAIT = 10          # seconds we are willing to wait before the one retry

log = logging.getLogger("pitchpulse.chat")

BUSY = "The assistant is busy (free-tier limit). Please try again in a minute."
OFFLINE = "The assistant can't be reached right now. Please try again in a minute."
BAD_KEY = "The assistant's API key was not accepted. Please check .streamlit/secrets.toml."
BROKEN = "The assistant could not answer that. Please try asking in a different way."


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list = field(default_factory=list)   # [{"id", "name", "arguments"}]
    stop_reason: str = "end"                         # "end", "tools" or "length"
    usage: dict = field(default_factory=lambda: {"input": 0, "output": 0})


class LLMError(Exception):
    """Something went wrong. The message is safe to show to a visitor."""


# --- Settings -----------------------------------------------------------------------------

def settings(provider=None, model=None) -> dict:
    """Provider, model and key. A missing file or line falls back to a default, never a crash."""
    try:
        import streamlit as st
        secrets = {name: str(st.secrets.get(name, "")).strip()
                   for name in ("LLM_PROVIDER", "LLM_MODEL", "GROQ_API_KEY", "ANTHROPIC_API_KEY")}
    except Exception:                     # no secrets.toml, or it has a typing mistake
        secrets = {}
    saved = secrets.get("LLM_PROVIDER", "").lower()
    if saved not in DEFAULT_MODELS:
        saved = "groq"
    chosen = provider or saved
    # The saved model belongs to the saved provider, so don't send it to the other one.
    saved_model = secrets.get("LLM_MODEL") if chosen == saved else None
    return {"provider": chosen, "model": model or saved_model or DEFAULT_MODELS[chosen],
            "key": secrets.get(f"{chosen.upper()}_API_KEY", "")}


def is_ready(provider=None) -> bool:
    """Is there a real key, rather than an empty one or the placeholder?"""
    key = settings(provider)["key"]
    return bool(key) and not key.lower().startswith("paste")


# --- Groq (and anything else that speaks OpenAI's format) -----------------------------------

def _nullable(schema) -> dict:
    """Let optional arguments be null. Groq checks every tool call against the schema, and the
    model often writes "min_target": null for an argument it doesn't need. The agent drops those."""
    parameters = schema["parameters"]
    properties = {}
    for name, spec in parameters["properties"].items():
        if name not in parameters["required"]:
            spec = {**spec, "type": [spec["type"], "null"]}
            if "enum" in spec:
                spec["enum"] = [*spec["enum"], None]
        properties[name] = spec
    return {**schema, "parameters": {**parameters, "properties": properties}}


def to_openai(messages, tools, system) -> dict:
    """Translate our messages and tool schemas."""
    out = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["id"], "content": m["text"]})
        elif m.get("tool_calls"):
            out.append({"role": "assistant", "content": m["text"] or None, "tool_calls": [
                {"id": c["id"], "type": "function",
                 "function": {"name": c["name"], "arguments": json.dumps(c["arguments"] or {})}}
                for c in m["tool_calls"]]})
        else:
            out.append({"role": m["role"], "content": m["text"]})
    request = {"messages": out}
    if tools:
        request["tools"] = [{"type": "function", "function": _nullable(schema)} for schema in tools]
    return request


def from_openai(reply) -> LLMResponse:
    choice = reply.choices[0]
    calls = []
    for c in choice.message.tool_calls or []:
        try:
            arguments = json.loads(c.function.arguments or "{}")
        except json.JSONDecodeError:
            arguments = None              # the agent tells the model that this was not readable
        calls.append({"id": c.id, "name": c.function.name, "arguments": arguments})
    stop = "tools" if calls else "length" if choice.finish_reason == "length" else "end"
    usage = {"input": reply.usage.prompt_tokens, "output": reply.usage.completion_tokens} if reply.usage else None
    return LLMResponse(choice.message.content or "", calls, stop, usage or {"input": 0, "output": 0})


def _ask_groq(config, messages, tools, system) -> LLMResponse:
    from openai import OpenAI
    request = to_openai(messages, tools, system)
    if "gpt-oss" in config["model"]:
        request["reasoning_effort"] = "low"     # this model thinks first; keep that short and cheap
    client = OpenAI(api_key=config["key"], base_url=GROQ_URL, timeout=TIMEOUT, max_retries=0)
    return from_openai(client.chat.completions.create(
        model=config["model"], max_completion_tokens=MAX_TOKENS, **request))


# --- Anthropic --------------------------------------------------------------------------------

def to_anthropic(messages, tools, system) -> dict:
    """Translate our messages and tool schemas."""
    out = []
    for m in messages:
        if m["role"] == "tool":
            block = {"type": "tool_result", "tool_use_id": m["id"], "content": m["text"]}
            # All results of one round go together in a single "user" message.
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
        elif m.get("tool_calls"):
            text = [{"type": "text", "text": m["text"]}] if m["text"] else []
            out.append({"role": "assistant", "content": text + [
                {"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"] or {}}
                for c in m["tool_calls"]]})
        else:
            out.append({"role": m["role"], "content": m["text"]})
    request = {"system": system, "messages": out}
    if tools:
        request["tools"] = [{"name": s["name"], "description": s["description"], "input_schema": s["parameters"]}
                            for s in tools]
    return request


def from_anthropic(reply) -> LLMResponse:
    text = "".join(block.text for block in reply.content if block.type == "text")
    calls = [{"id": block.id, "name": block.name, "arguments": block.input}
             for block in reply.content if block.type == "tool_use"]
    stop = "tools" if calls else "length" if reply.stop_reason == "max_tokens" else "end"
    return LLMResponse(text, calls, stop, {"input": reply.usage.input_tokens, "output": reply.usage.output_tokens})


def _ask_anthropic(config, messages, tools, system) -> LLMResponse:
    from anthropic import Anthropic
    client = Anthropic(api_key=config["key"], timeout=TIMEOUT, max_retries=0)
    return from_anthropic(client.messages.create(
        model=config["model"], max_tokens=MAX_TOKENS, **to_anthropic(messages, tools, system)))


# To add a provider: write one _ask function, then list it here, in DEFAULT_MODELS
# and (its key) in settings().
PROVIDERS = {"groq": _ask_groq, "anthropic": _ask_anthropic}


# --- The one function the rest of the app uses --------------------------------------------------

def _what_went_wrong(error) -> tuple:
    """(message for the visitor, seconds to wait before one more try, or None for no retry)."""
    status = getattr(error, "status_code", None)
    if status == 429:
        headers = getattr(getattr(error, "response", None), "headers", None) or {}
        try:
            wait = float(headers.get("retry-after", 2))
        except ValueError:
            wait = 2
        # Asking again too early would only waste another request.
        return BUSY, wait if wait <= LONGEST_WAIT else None
    if status in (401, 403):
        return BAD_KEY, None
    if status is None or status >= 500:          # no connection, a timeout, or their server is overloaded
        return OFFLINE, 2
    if status == 400 and "tool_use_failed" in str(getattr(error, "body", "")):
        return BROKEN, 0                         # Groq: the model wrote an unreadable tool call
    return BROKEN, None


def chat(messages, tools, system, provider=None, model=None) -> LLMResponse:
    """Send the conversation and get the reply in our own format. Tries once more if that can help."""
    config = settings(provider, model)
    ask = PROVIDERS[config["provider"]]
    for last_try in (False, True):
        try:
            return ask(config, messages, tools, system)
        except Exception as error:
            message, wait = _what_went_wrong(error)
            # Only the type and status: the full error text can contain part of the key.
            log.warning("%s failed: %s (status %s)", config["provider"], type(error).__name__,
                        getattr(error, "status_code", None))
            if last_try or wait is None:
                raise LLMError(message) from None
            time.sleep(wait)
