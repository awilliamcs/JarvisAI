#!/usr/bin/env python3
"""
sdlc_result.py - result contract of jarvis-sdlc: what the orchestrator (sdlc_run.py) records about one card and
what each stage must hand back.

Two files, both in <artefatos>/Plan/<ID_Task>/sdlc/:

  result.json  written only by the orchestrator. The workflow, the Slack bridge and `sdlc_run.py status` read it
               to decide the next step:
                 RUNNING            a stage is in progress
                 NEEDS_INPUT        a stage asked something a person must answer (`question`)
                 AWAITING_APPROVAL  planning finished; waiting for the OK of an approver
                 FAILED             a stage failed (`error`, `stop`)
                 DONE               every stage of the command finished with its gate green

  stage.json   written by the LLM tool at the end of one stage (the tool-neutral structured output):
                 {"status": "done" | "needs_input" | "failed",
                  "summary": "<one paragraph>",
                  "skipped": false,                              # optional stage that does not apply
                  "question": {"text": "...", "options": ["..."], "recommended": "...", "stop": "<marker>"},
                                                                 # needs_input: one question, or
                  "questions": [{"text": "...", "options": ["..."], "recommended": "..."}, ...],
                                                                 # needs_input: up to MAX_QUESTIONS independent ones,
                                                                 # joined into one numbered `question` by read_stage
                  "error": "..."}                                # failed only

Exit code of `show` (and of sdlc_run.py): 0 DONE · 10 NEEDS_INPUT · 11 AWAITING_APPROVAL · 12 LIMIT (every subscription
and API key at its limit) · 1 FAILED · 2 usage or configuration.

Usage:
  python3 <jarvis-root>/scripts/sdlc_result.py show <sdlc-dir> [--json]
  python3 <jarvis-root>/scripts/sdlc_result.py check-stage <stage.json>
"""

import argparse
import datetime
import json
import os
import sys

SCHEMA = 1
RESULT_FILE = "result.json"
STAGE_FILE = "stage.json"
EVENTS_FILE = "events.jsonl"
ANSWERS_FILE = "answers.jsonl"
APPROVAL_FILE = "approval.json"

RUNNING, NEEDS_INPUT, AWAITING_APPROVAL, FAILED, DONE = "RUNNING", "NEEDS_INPUT", "AWAITING_APPROVAL", "FAILED", "DONE"
STATUSES = (RUNNING, NEEDS_INPUT, AWAITING_APPROVAL, FAILED, DONE)
EXIT_CODES = {DONE: 0, NEEDS_INPUT: 10, AWAITING_APPROVAL: 11, FAILED: 1, RUNNING: 1}
EXIT_LIMIT = 12
STAGE_STATUSES = ("done", "needs_input", "failed")
MAX_QUESTIONS = 4   # independent questions in one stop: the limit of an AskUserQuestion call, the same in every flow


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _read_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def new(key, company, tool):
    return {"schema": SCHEMA, "key": key, "company": company, "tool": tool, "status": RUNNING, "command": None,
            "stage": None, "started_at": now(), "updated_at": now(), "stages": [], "question": None, "error": None,
            "stop": None, "limit": False}


def load(sdlc_dir):
    """result.json of the card, or None when the card never ran."""
    path = os.path.join(sdlc_dir, RESULT_FILE)
    if not os.path.isfile(path):
        return None
    return _read_json(path)


def save(sdlc_dir, result):
    result["updated_at"] = now()
    _write_json(os.path.join(sdlc_dir, RESULT_FILE), result)
    return result


def stage_entry(result, name):
    """The record of a stage in the result (created on first use)."""
    for s in result["stages"]:
        if s["name"] == name:
            return s
    s = {"name": name, "status": "pending", "attempts": 0, "tool": None, "seconds": 0, "reduced": [], "gate": None,
         "summary": None, "usage": None}
    result["stages"].append(s)
    return s


def stage_done(result, name):
    return any(s["name"] == name and s["status"] in ("done", "skipped") for s in result["stages"])


def append_jsonl(sdlc_dir, name, record):
    os.makedirs(sdlc_dir, exist_ok=True)
    record = dict(record, at=record.get("at") or now())
    with open(os.path.join(sdlc_dir, name), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_jsonl(sdlc_dir, name):
    path = os.path.join(sdlc_dir, name)
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return out


def _question_problems(q, where):
    if not isinstance(q, dict) or not str(q.get("text") or "").strip():
        return [f"'{where}.text' is missing: needs_input must carry the question for the person"]
    problems = []
    if "options" in q and not (isinstance(q["options"], list) and all(isinstance(o, str) for o in q["options"])):
        problems.append(f"'{where}.options' must be a list of strings")
    if q.get("recommended") is not None and not isinstance(q.get("recommended"), str):
        problems.append(f"'{where}.recommended' must be a string: the recommended option")
    return problems


def check_stage(data, max_questions=MAX_QUESTIONS):
    """Problems of a stage.json already parsed; empty list = valid."""
    problems = []
    if not isinstance(data, dict):
        return ["stage.json must be a JSON object"]
    status = data.get("status")
    if status not in STAGE_STATUSES:
        problems.append(f"'status' must be one of {', '.join(STAGE_STATUSES)} (found: {status!r})")
    if not str(data.get("summary") or "").strip():
        problems.append("'summary' is missing: one paragraph of what the stage did")
    if status == "needs_input":
        items = data.get("questions")
        if items is not None:
            if not isinstance(items, list) or not items:
                problems.append("'questions' must be a non-empty list of questions")
            elif len(items) > max_questions:
                problems.append(f"'questions' has {len(items)} questions: at most {max_questions} in one stop - keep the "
                                "most important ones, the others come after their answers")
            else:
                for i, q in enumerate(items, 1):
                    problems += _question_problems(q, f"questions[{i}]")
        else:
            problems += _question_problems(data.get("question"), "question")
    if status == "failed" and not str(data.get("error") or "").strip():
        problems.append("'error' is missing: failed must say what stopped the stage")
    if "skipped" in data and not isinstance(data["skipped"], bool):
        problems.append("'skipped' must be true or false")
    return problems


FINDING_LEVELS = ("High", "Medium", "Low")


def check_findings(data):
    """Problems of the `findings` of a review stage; empty list = valid (an empty list of findings is valid)."""
    findings = data.get("findings") if isinstance(data, dict) else None
    if not isinstance(findings, list):
        return ["'findings' is missing: a review returns a list (empty when there is nothing to report)"]
    problems = []
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            problems.append(f"finding {i}: must be an object")
            continue
        if f.get("level") not in FINDING_LEVELS:
            problems.append(f"finding {i}: 'level' must be one of {', '.join(FINDING_LEVELS)} (found: {f.get('level')!r})")
        for name in ("file", "title", "detail"):
            if not str(f.get(name) or "").strip():
                problems.append(f"finding {i}: '{name}' is missing")
        if f.get("line") is not None and not isinstance(f.get("line"), int):
            problems.append(f"finding {i}: 'line' must be a number or null")
    return problems


GUARDRAIL_RESULTS = ("PASS", "WARN", "FAIL")


def check_guardrail(data):
    """Problems of the `guardrail` block of a guardrails check; empty list = valid. FAIL needs at least one finding."""
    block = data.get("guardrail") if isinstance(data, dict) else None
    if not isinstance(block, dict):
        return ["'guardrail' is missing: the check returns {\"result\": \"PASS|WARN|FAIL\", \"findings\": [...]}"]
    problems = []
    if block.get("result") not in GUARDRAIL_RESULTS:
        problems.append(f"'guardrail.result' must be one of {', '.join(GUARDRAIL_RESULTS)} (found: {block.get('result')!r})")
    findings = block.get("findings")
    if not isinstance(findings, list):
        return problems + ["'guardrail.findings' must be a list (empty when no rule is broken)"]
    for i, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            problems.append(f"finding {i}: must be an object")
            continue
        for name in ("rule", "detail"):
            if not str(f.get(name) or "").strip():
                problems.append(f"finding {i}: '{name}' is missing")
    if block.get("result") == "FAIL" and not findings:
        problems.append("'guardrail.findings' is empty: a FAIL names each broken rule")
    return problems


def join_questions(data):
    """The one `question` a stop carries: `questions` (several independent ones) joined into a numbered text, each item
    with its options and its recommendation, so that every channel (Slack, a comment on the card, `status`) shows them
    as one message and one answer can settle all of them. The items stay in `question.items`."""
    items = data.get("questions")
    if not items:
        return data.get("question")
    if len(items) == 1:
        return dict(items[0], stop=items[0].get("stop") or data.get("stop") or (data.get("question") or {}).get("stop"))
    lines = []
    for i, q in enumerate(items, 1):
        line = f"{i}. {str(q.get('text')).strip()}"
        if q.get("options"):
            line += " Options: " + " | ".join(q["options"]) + "."
        if q.get("recommended"):
            line += f" Recommended: {q['recommended']}."
        lines.append(line)
    lines.append("Answer by number (\"1: ...; 2: ...\"), or \"accept the recommendations\" for all of them.")
    stop = next((q.get("stop") for q in items if q.get("stop")), None) or (data.get("question") or {}).get("stop")
    return {"text": "\n".join(lines), "options": [], "stop": stop or "clarify-question",
            "items": [{k: q.get(k) for k in ("text", "options", "recommended") if q.get(k) is not None} for q in items]}


def read_stage(path, max_questions=MAX_QUESTIONS):
    """(data, problems) of the stage.json the tool wrote. Missing or invalid file -> (None, [reason]). Several
    `questions` come back joined into the one `question` of the stop (join_questions)."""
    if not os.path.isfile(path):
        return None, [f"the stage did not write {os.path.basename(path)}"]
    try:
        data = _read_json(path)
    except (OSError, json.JSONDecodeError) as e:
        return None, [f"{os.path.basename(path)} is not valid JSON: {e}"]
    problems = check_stage(data, max_questions)
    if problems:
        return None, problems
    if data.get("status") == "needs_input" and data.get("questions"):
        data["question"] = join_questions(data)
    return data, []


def exit_code(result):
    if result is None:
        return 2
    if result.get("limit"):
        return EXIT_LIMIT
    return EXIT_CODES.get(result.get("status"), 1)


def summary_line(result):
    parts = [f"status={result['status']}", f"key={result['key']}"]
    if result.get("stage"):
        parts.append(f"stage={result['stage']}")
    if result.get("stop"):
        parts.append(f"stop={result['stop']}")
    if result.get("limit"):
        parts.append("limit=true")
    return " ".join(parts)


def main(argv=None):
    p = argparse.ArgumentParser(prog="sdlc_result.py", description="Result contract of jarvis-sdlc.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show", help="prints the result of a card")
    s.add_argument("sdlc_dir")
    s.add_argument("--json", action="store_true")
    c = sub.add_parser("check-stage", help="validates a stage.json")
    c.add_argument("path")
    args = p.parse_args(argv)
    if args.cmd == "show":
        result = load(args.sdlc_dir)
        if result is None:
            print(f"sdlc_result: no result in {args.sdlc_dir}", file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else summary_line(result))
        return exit_code(result)
    _, problems = read_stage(args.path)
    for problem in problems:
        print(f"sdlc_result: {problem}", file=sys.stderr)
    print("stage=" + ("INVALID" if problems else "OK"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
