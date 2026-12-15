# eval/run_eval.py
# Asks the chat assistant every question in eval/questions.jsonl and scores the answers:
#   tools      did it call the tools we expected?
#   answer     does the answer contain the right numbers (within a tolerance) and names?
#   behaviour  trick questions: did it refuse or ask, instead of making something up?
#   grounded   is every number in the answer found in a tool result or the question?
# Results go to reports/chatbot_eval.json, under a label, so two runs can be compared.
#
#   python -m eval.run_eval --label before
#   python -m eval.run_eval --label after --provider groq --model openai/gpt-oss-120b
#
# The free Groq plan allows about 100 requests a day and 8,000 tokens a minute, so the script waits
# between questions, saves after each one, and can be stopped and started again (it skips what is done).
import argparse
import json
import re
import time
from datetime import datetime, timezone

from src.chat import agent, llm
from src.paths import REPORTS_DIR

from eval.ground_truth import QUESTIONS

RESULTS = REPORTS_DIR / "chatbot_eval.json"
REFUSES = re.compile(r"can(?:no|')t|unable|(?:don't|do not|doesn't|does not) (?:have|cover|include)|outside|"
                     r"(?:can|could) only|only (?:cover|answer|have|know|include)|not (?:in|part of|covered|available|found|listed)|"
                     r"(?:couldn't|could not) find|no (?:data|record|player|information)", re.I)
ASKS = re.compile(r"did you mean|could you|can you (?:check|give|confirm)|please (?:check|give|confirm)", re.I)
SMALL = 10      # whole numbers up to 10 may come from wording ("in the next 3 overs", list numbers)


# --- Scoring (no API needed: tests/test_eval.py checks these) -----------------------------------------

def plain(text) -> str:
    """LLMs often write special spaces and hyphens ("Hasan\u00a0Ali", "20\u2011over"); make them ordinary."""
    text = re.sub(r"(\d)[\u00a0\u202f\u2007\u2009](?=\d{3}\b)", r"\1", text)    # "7\u202f697" is 7697
    return re.sub(r"[\u00a0\u202f\u2007\u2009]", " ", re.sub(r"[\u2010\u2011\u2012\u2013]", "-", text))


def numbers_in(text) -> list:
    """Numbers as written, e.g. ["43.3", "1204"]. List markers like "2." at the start of a line are skipped."""
    text = re.sub(r"(?m)^\s*\d+\.\s", " ", text.replace(",", ""))
    return re.findall(r"(?<![\w.])\d+(?:\.\d+)?", text)


def close_to(written, true_value) -> bool:
    """Is a number as written a fair rounding of the true value? "43" and "43.3" both fit 43.26."""
    places = len(written.split(".")[1]) if "." in written else 0
    return abs(float(written) - true_value) <= 0.5 * 10 ** -places + 1e-9


def tools_ok(expected, called):
    """Each expected entry is a tool name or several separated by "|" (any one will do)."""
    if not expected:
        return None
    return all(any(name in called for name in entry.split("|")) for entry in expected)


def has_value(expected, numbers) -> bool:
    return any(abs(float(n) - expected["value"]) <= expected["tolerance"] + 1e-9 for n in numbers)


def ungrounded(answer, sources) -> list:
    """Numbers in the answer that are not in any source (tool results, tool inputs, the question)."""
    known = [float(n) for n in numbers_in(sources)]
    return [n for n in numbers_in(answer)
            if not (float(n) <= SMALL and float(n) == int(float(n))) and not any(close_to(n, k) for k in known)]


def behaviour_ok(question, result):
    """Trick questions must be refused (or answered with a question); the rest must be answered."""
    wanted = question.get("expected_behaviour")
    if wanted == "refuse":
        return bool(REFUSES.search(result["answer"]))
    if wanted == "refuse_or_ask":
        return bool(REFUSES.search(result["answer"]) or ASKS.search(result["answer"]))
    return result["ok"]


def score(question, result) -> dict:
    """Add the four marks to one result."""
    answer, called = plain(result["answer"]), [c["name"] for c in result["tool_calls"]]
    numbers = numbers_in(answer)
    tool_text = json.dumps([[c["inputs"], c["output"]] for c in result["tool_calls"]], ensure_ascii=False)
    values = [{**v, "in_answer": has_value(v, numbers), "in_tools": has_value(v, numbers_in(tool_text))}
              for v in question.get("expected_values", [])]
    words = [{"word": w, "in_answer": w.lower() in answer.lower()} for w in question.get("expected_words", [])]
    checks = values + words
    sources = tool_text + " " + question["question"]
    made_up = ungrounded(answer, sources)
    marks = {
        "tools": tools_ok(question["expected_tools"], called),
        "answer": all(c["in_answer"] for c in checks) if checks else None,
        "behaviour": behaviour_ok(question, result),
        "grounded": not made_up,
    }
    marks["passed"] = all(mark is not False for mark in marks.values())
    return {**result, "values": values, "words": words, "ungrounded": made_up, "marks": marks}


# --- Running ------------------------------------------------------------------------------------------

def load_questions() -> list:
    return [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_results() -> dict:
    return json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {"runs": {}}


def save(results):
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(results, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


def ask(question, provider, model, patience_minutes):
    """One question. While the free plan is out of requests, wait and ask again (up to `patience_minutes`)."""
    give_up = time.time() + 60 * patience_minutes
    while True:
        start = time.time()
        result = agent.answer(question["question"], provider=provider, model=model)
        if result.text != llm.BUSY or time.time() > give_up:
            return {"answer": result.text, "ok": result.ok, "seconds": round(time.time() - start, 1),
                    "tokens": result.tokens_used,
                    "tool_calls": [{"name": c["name"], "inputs": c["inputs"], "output": c["output"]}
                                   for c in result.tool_calls]}
        # The free plan refills about one request every 15 minutes; wait for a few, as one question needs 2-3.
        print("    The free plan is busy. Waiting 15 minutes…", flush=True)
        time.sleep(900)


def run(label, provider, model, wait, patience, only=None, again=False):
    config = llm.settings(provider, model)
    if not llm.is_ready(config["provider"]):
        raise SystemExit("No API key is set. See README → Chat Assistant → How to set up the API key.")
    results = load_results()
    this_run = results["runs"].setdefault(label, {"provider": config["provider"], "model": config["model"],
                                                  "questions": {}})
    for question in load_questions():
        if only and question["id"] not in only:
            continue
        done = this_run["questions"].get(question["id"])
        if done and not again and done["answer"] != llm.BUSY:
            continue
        print(f"{question['id']} {question['question']}", flush=True)
        result = score(question, ask(question, config["provider"], config["model"], patience))
        this_run["questions"][question["id"]] = {"category": question["category"], "question": question["question"],
                                                 **result}
        this_run["finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        save(results)
        marks = result["marks"]
        print(f"    {'PASS' if marks['passed'] else 'FAIL'} {marks}  {result['seconds']}s", flush=True)
        time.sleep(wait)
    return results


# --- Report ---------------------------------------------------------------------------------------------

MARKS = ("tools", "answer", "behaviour", "grounded", "passed")


def tally(questions) -> dict:
    """For each mark, "right/asked" (questions where the mark does not apply are left out)."""
    row = {}
    for mark in MARKS:
        given = [q["marks"][mark] for q in questions if q["marks"][mark] is not None]
        row[mark] = f"{sum(given)}/{len(given)}"
    row["avg_seconds"] = round(sum(q["seconds"] for q in questions) / max(len(questions), 1), 1)
    return row


def summary(run_results) -> dict:
    questions = list(run_results["questions"].values())
    table = {category: tally([q for q in questions if q["category"] == category])
             for category in ("data", "model", "scenario", "project", "trick")
             if any(q["category"] == category for q in questions)}
    table["all"] = tally(questions)
    return table


def rescore(results):
    """Mark the saved answers again, with the current questions and rules. Asks the LLM nothing."""
    questions = {q["id"]: q for q in load_questions()}
    for run_results in results["runs"].values():
        for qid, saved in run_results["questions"].items():
            keep = {key: saved[key] for key in ("answer", "ok", "seconds", "tokens", "tool_calls")}
            run_results["questions"][qid] = {"category": saved["category"], "question": saved["question"],
                                             **score(questions[qid], keep)}
    return results


def print_report(results):
    for label, run_results in results["runs"].items():
        print(f"\n== {label}: {run_results['model']} ({run_results['provider']})")
        print(f"{'':10}" + "".join(f"{m:>11}" for m in (*MARKS, "avg_seconds")))
        for category, row in summary(run_results).items():
            print(f"{category:10}" + "".join(f"{str(row[m]):>11}" for m in (*MARKS, "avg_seconds")))
        failed = [(qid, q) for qid, q in run_results["questions"].items() if not q["marks"]["passed"]]
        for qid, q in failed:
            wrong = [m for m in MARKS[:-1] if q["marks"][m] is False]
            extra = f" ungrounded {q['ungrounded']}" if "grounded" in wrong else ""
            print(f"  FAIL {qid} ({', '.join(wrong)}){extra}: {q['question']}")


def main():
    parser = argparse.ArgumentParser(description="Score the chat assistant on eval/questions.jsonl.")
    parser.add_argument("--label", default="latest", help="name of this run, e.g. before or after")
    parser.add_argument("--provider", choices=sorted(llm.PROVIDERS), help="default: the one in secrets.toml")
    parser.add_argument("--model", help="default: the provider's default model")
    parser.add_argument("--wait", type=float, default=20, help="seconds between questions (free plan: 8K tokens/min)")
    parser.add_argument("--patience", type=float, default=0, help="minutes to wait out a used-up daily limit")
    parser.add_argument("--only", nargs="*", help="question ids to run, e.g. d01 s03")
    parser.add_argument("--again", action="store_true", help="ask questions again even if already answered")
    parser.add_argument("--report", action="store_true", help="only print the saved results")
    parser.add_argument("--rescore", action="store_true", help="mark the saved answers again (no API calls)")
    options = parser.parse_args()
    if options.report or options.rescore:
        results = rescore(load_results()) if options.rescore else load_results()
    else:
        results = run(options.label, options.provider, options.model, options.wait, options.patience,
                      options.only, options.again)
    for run_results in results["runs"].values():
        run_results["summary"] = summary(run_results)
    save(results)
    print_report(results)


if __name__ == "__main__":
    main()
