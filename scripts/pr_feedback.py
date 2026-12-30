#!/usr/bin/env python3
"""
pr_feedback.py - what people said in the review of the pull requests the flow opened: the human feedback loop.

The Verifier and the Validation teach Jarvis through lessons (lessons.py) and eval candidates (evals_run.py capture).
What a person points out in the review of the pull request - the defect the Validation let through, the convention of
the team nobody wrote down - was lost. This script reads it back, after the fact and outside the flow: nothing here
runs while a feature is being developed.

  collect <ID_Task>     reads <artifacts>/Plan/<ID_Task>/pull-requests.json (written by open_pr.py) and fetches from
                        GitHub, for each pull request: its state, the inline review comments, the reviews with a text,
                        the general comments and the commits pushed after it was opened (rework). Bots and the comments
                        Jarvis published itself (open_pr.COMMENT_MARKER, and the former review header) are left out;
                        credentials in a comment are masked. Writes Plan/<ID_Task>/pr-feedback.json - again and again:
                        a comment already distilled keeps its classification.
  pending               the features of the project with feedback to collect (a pull request recorded whose last
                        collection did not see it merged or closed) or to distill (collected comments not yet
                        classified). Local files only - no request: the start of a feature can afford it.
  brief <ID_Task>       the comments not yet classified, compact (--json for the pr-feedback-analyst).
  record <ID_Task> --file <analysis.json>
                        applies the classification of the pr-feedback-analyst: [{"id", "category", "lesson",
                        "guideline"}]. defect / spec / convention become a lesson (lessons.py add --signal human_review,
                        the comment's URL as the source) and the feature's eval candidates are captured again; a
                        convention with a `guideline` also becomes a suggestion for the project memory's guidelines.md
                        (project-memory-keeper, only with a person's OK). question / nit / praise / out_of_scope are only
                        marked. Every comment of the file is marked as distilled.
  suggestions [--json]  the pending suggestions for the project memory's guidelines.md.
  suggestion <id> --status applied|dismissed
                        closes a suggestion, after the person decided.

jarvis-sdlc runs the same loop unattended: its intake (sdlc_intake.py) calls sweep(), which collects, dispatches the
pr-feedback-analyst on the cheaper model of the tool (`agents.tools.<provider>.models["pr-feedback"]`, else haiku on
Claude Code) and leaves the guideline suggestions pending for a person.

The token is the company's own (open_pr.token_source: pr.token or JARVIS_GITHUB_TOKEN_<ID>, the runner's only on a CI
runner) and the repository must belong to one of the company's owners (pr.owners) - never another company's
credentials. GitHub only, as open_pr.py.

Last line: `result=<COLLECTED|OFF|NONE|ERROR|OK|RECORDED> ...`. Exit codes: 0 ok (OFF and NONE included: nothing to
do is not a failure), 1 the forge failed, 2 usage error. Standard library only.
"""

import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import jarvis_paths as jp  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

FEEDBACK_FILE = "pr-feedback.json"
ANALYSIS_FILE = "pr-feedback-analysis.json"
SUGGESTIONS_FILE = "guideline-suggestions.jsonl"   # in the project's artifacts folder, next to lessons.json
PR_URL_RE = re.compile(r"^https?://(?P<host>[^/]+)/(?P<owner>[^/]+)/(?P<repo>[^/]+)/pull/(?P<number>\d+)")
LEGACY_JARVIS = re.compile(r"^\s*###\s*Agent review - round \d+", re.M)   # the review comment before the marker
CATEGORIES = ("defect", "spec", "convention", "question", "nit", "praise", "out_of_scope")
LEARNED = ("defect", "spec", "convention")
BODY_MAX = 2000
PAGE = 100
# Credentials a reviewer may paste in a comment, besides what github_api.redact already masks.
SECRET_RE = re.compile(r"(?i)\b(?:bearer\s+[A-Za-z0-9._~+/=-]{12,}|sk_(?:live|test)_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{16}"
                       r"|xox[abposr]-[A-Za-z0-9-]{10,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,})")


class FeedbackError(Exception):
    pass


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def mask(text):
    import github_api
    return SECRET_RE.sub("***", github_api.redact(text))


def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    import file_lock
    os.makedirs(os.path.dirname(path), exist_ok=True)
    file_lock.atomic_write(path, json.dumps(data, ensure_ascii=False, indent=1) + "\n")


# --------------------------------------------------------------------------- #
# collect
# --------------------------------------------------------------------------- #

def is_bot(user):
    user = user or {}
    return user.get("type") == "Bot" or str(user.get("login") or "").endswith("[bot]")


def is_jarvis(body):
    import open_pr
    return open_pr.COMMENT_MARKER in (body or "") or bool(LEGACY_JARVIS.match(body or ""))


def _pages(hub, path):
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        batch = hub.request("GET", f"{path}{sep}per_page={PAGE}&page={page}") or []
        out += [x for x in batch if isinstance(x, dict)]
        if len(batch) < PAGE:
            return out
        page += 1


def _comment(kind, raw, **extra):
    body = mask(str(raw.get("body") or "").strip())
    return dict({"id": f"{kind}-{raw.get('id')}", "kind": kind, "body": body[:BODY_MAX] + ("…" if len(body) > BODY_MAX else ""),
                 "url": raw.get("html_url"), "at": raw.get("submitted_at") or raw.get("created_at"),
                 "association": raw.get("author_association"), "status": "new"}, **extra)


def people_comments(inline, reviews, general):
    """The comments a person wrote: inline (path:line), the text of a review, general. No author is kept: only what was
    said, where and when."""
    found = []
    for c in inline:
        if not is_bot(c.get("user")) and not is_jarvis(c.get("body")) and str(c.get("body") or "").strip():
            found.append(_comment("inline", c, path=c.get("path"), line=c.get("line") or c.get("original_line"),
                                  reply=bool(c.get("in_reply_to_id"))))
    for r in reviews:
        if not is_bot(r.get("user")) and not is_jarvis(r.get("body")) and str(r.get("body") or "").strip():
            found.append(_comment("review", r, state=r.get("state")))
    for c in general:
        if not is_bot(c.get("user")) and not is_jarvis(c.get("body")) and str(c.get("body") or "").strip():
            found.append(_comment("general", c))
    return sorted(found, key=lambda c: (c.get("at") or "", c["id"]))


def rework_commits(commits, opened_at):
    """Commits of the pull request made after it was opened: what the review made someone change."""
    if not opened_at:
        return 0
    return sum(1 for c in commits if str(((c.get("commit") or {}).get("committer") or {}).get("date") or "") > opened_at)


def _hub_for(url, block, company_id, opener=None, env=None):
    import open_pr
    m = PR_URL_RE.match(str(url or ""))
    if not m:
        raise FeedbackError(f"not a pull request URL: {url}")
    token, _ = open_pr.token_source(block, company_id, env)
    if not token:
        return None, m
    open_pr.check_owner(block, m.group("owner"))
    return open_pr.GitHub(m.group("host").lower(), m.group("owner"), m.group("repo"), token, opener), m


def collect(plan_dir, key, block, company_id, opener=None, env=None):
    """(result, data): result COLLECTED | OFF (no token) | NONE (no pull request recorded)."""
    import open_pr
    prs = [p for p in open_pr.read_prs(plan_dir) if p.get("url")]
    if not prs:
        return "NONE", None
    path = os.path.join(plan_dir, FEEDBACK_FILE)
    old = _read_json(path, {}) or {}
    known = {c["id"]: c for p in old.get("pull_requests") or [] for c in p.get("comments") or [] if isinstance(c, dict) and c.get("id")}
    rows = []
    for p in prs:
        hub, m = _hub_for(p["url"], block, company_id, opener, env)
        if hub is None:
            return "OFF", None
        n = m.group("number")
        try:
            pr = hub.request("GET", f"/pulls/{n}") or {}
            comments = people_comments(_pages(hub, f"/pulls/{n}/comments"), _pages(hub, f"/pulls/{n}/reviews"),
                                       _pages(hub, f"/issues/{n}/comments"))
            commits = _pages(hub, f"/pulls/{n}/commits")
        except open_pr.PrError as e:
            raise FeedbackError(str(e))
        for c in comments:   # a comment already classified keeps what the analysis said about it
            prev = known.get(c["id"])
            if prev and prev.get("status") == "distilled":
                c.update({k: prev[k] for k in ("status", "category", "lesson", "distilled_at") if k in prev})
        merged = bool(pr.get("merged_at"))
        rows.append({"url": p["url"], "number": int(n), "base": p.get("base"), "state": "merged" if merged else pr.get("state"),
                     "opened_at": pr.get("created_at"), "merged_at": pr.get("merged_at"), "closed_at": pr.get("closed_at"),
                     "final": merged or pr.get("state") == "closed",
                     "rework_commits": rework_commits(commits, pr.get("created_at")), "comments": comments})
    data = {"key": key, "collected_at": now(), "pull_requests": rows}
    _write_json(path, data)
    return "COLLECTED", data


def all_comments(data):
    return [c for p in (data or {}).get("pull_requests") or [] for c in p.get("comments") or []]


# --------------------------------------------------------------------------- #
# pending / brief
# --------------------------------------------------------------------------- #

def pending(plan_root):
    """{"collect": [ID_Task], "distill": [(ID_Task, n)]} from the local files of every feature of the project."""
    out = {"collect": [], "distill": []}
    if not os.path.isdir(plan_root):
        return out
    for task in sorted(os.listdir(plan_root)):
        folder = os.path.join(plan_root, task)
        if not os.path.isfile(os.path.join(folder, "pull-requests.json")):
            continue
        data = _read_json(os.path.join(folder, FEEDBACK_FILE))
        if not data or not all(p.get("final") for p in data.get("pull_requests") or []):
            out["collect"].append(task)
        new = sum(1 for c in all_comments(data) if c.get("status") != "distilled")
        if new:
            out["distill"].append((task, new))
    return out


def brief(data):
    """The pull requests and their comments not yet classified."""
    out = []
    for p in (data or {}).get("pull_requests") or []:
        new = [c for c in p.get("comments") or [] if c.get("status") != "distilled"]
        out.append({"url": p.get("url"), "base": p.get("base"), "state": p.get("state"),
                    "rework_commits": p.get("rework_commits"), "comments": new})
    return out


# --------------------------------------------------------------------------- #
# record
# --------------------------------------------------------------------------- #

def check_analysis(items, comments):
    """Problems of the analysis file (empty = it can be recorded)."""
    problems, ids = [], {c["id"] for c in comments}
    if not isinstance(items, list):
        return ["the analysis is not a JSON list"]
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            problems.append(f"item {i}: not an object")
            continue
        if it.get("id") not in ids:
            problems.append(f"item {i}: id {it.get('id')!r} is not a collected comment")
        if it.get("category") not in CATEGORIES:
            problems.append(f"item {i}: category {it.get('category')!r} (use {' | '.join(CATEGORIES)})")
        if it.get("category") in LEARNED and len(str(it.get("lesson") or "").strip()) < 12:
            problems.append(f"item {i}: a {it.get('category')} needs the lesson - one sentence, the rule that prevents it")
    return problems


def _add_lesson(project_dir, task, text, source, company):
    """lessons.py add --signal human_review on the project's own store, under its lock: (ok, message)."""
    import io
    from contextlib import redirect_stderr, redirect_stdout
    import lessons
    args = argparse.Namespace(feature=task, signal="human_review", source=source, text=text, scope="", dedup=False,
                              company=company)
    lessons._render_language[0] = jp.resolve_language(company, None)
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        with lessons._locked(project_dir):
            code = lessons.cmd_add(project_dir, args)
    return code == 0, out.getvalue().strip()


def read_suggestions(project_dir):
    path = os.path.join(project_dir, SUGGESTIONS_FILE)
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    out.append(item)
    except OSError:
        pass
    return out


def write_suggestions(project_dir, items):
    import file_lock
    file_lock.atomic_write(os.path.join(project_dir, SUGGESTIONS_FILE),
                           "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))


def record(project_dir, plan_dir, task, items, company=None):
    """Applies the analysis. Returns the counts {lessons, suggestions, marked, failed, candidates}."""
    import file_lock
    path = os.path.join(plan_dir, FEEDBACK_FILE)
    with file_lock.locked(path):
        data = _read_json(path)
        if not data:
            raise FeedbackError(f"nothing collected for {task}: run `pr_feedback.py collect {task}` first")
        comments = {c["id"]: c for c in all_comments(data)}
        problems = check_analysis(items, list(comments.values()))
        if problems:
            raise FeedbackError("; ".join(problems))
        counts = {"lessons": 0, "suggestions": 0, "marked": 0, "failed": []}
        suggestions = read_suggestions(project_dir)
        for it in items:
            c = comments[it["id"]]
            if it["category"] in LEARNED:
                ok, msg = _add_lesson(project_dir, task, str(it["lesson"]).strip(), c.get("url") or it["id"], company)
                if ok:
                    counts["lessons"] += 1
                else:
                    counts["failed"].append(f"{it['id']}: {msg.splitlines()[-1] if msg else 'lessons.py failed'}")
                    continue
            if it["category"] == "convention" and str(it.get("guideline") or "").strip():
                sid = f"G-{len(suggestions) + 1:03d}"
                suggestions.append({"id": sid, "feature": task, "text": str(it["guideline"]).strip(), "source": c.get("url"),
                                    "status": "pending", "at": now()})
                counts["suggestions"] += 1
            c.update(status="distilled", category=it["category"], distilled_at=now(),
                     **({"lesson": str(it["lesson"]).strip()} if it["category"] in LEARNED else {}))
            counts["marked"] += 1
        _write_json(path, data)
        if counts["suggestions"]:
            write_suggestions(project_dir, suggestions)
    counts["candidates"] = 0
    if counts["lessons"]:
        try:
            import evals_run
            counts["candidates"] = evals_run.capture(project_dir, task, company=company)[0]
        except Exception:  # noqa: BLE001 - a candidate is never a reason to fail
            pass
    return counts


# --------------------------------------------------------------------------- #
# sweep: the unattended loop of jarvis-sdlc (sdlc_intake.py)
# --------------------------------------------------------------------------- #

ANALYST_ROLE = "pr-feedback"
ANALYST_AGENT = os.path.join(os.path.dirname(HERE), "agents", "tools", "pr-feedback-analyst.md")
CHEAPER_MODELS = {"claude": "haiku"}   # classifying a few comments needs no large model


def analyst_cfg(cfg):
    """The configuration of the analyst's run: `agents.tools.<provider>.models["pr-feedback"]` when the person set it,
    else the cheaper model of the provider's tool (CHEAPER_MODELS), else the tool's own model. A copy: `cfg` is kept."""
    import copy
    import agent_driver
    out = copy.deepcopy(cfg if isinstance(cfg, dict) else {})
    for provider in agent_driver.providers(out):
        cheaper = CHEAPER_MODELS.get(agent_driver.driver_of(out, provider))
        tcfg = agent_driver.tool_config(out, provider)
        models = tcfg.get("models") if isinstance(tcfg.get("models"), dict) else {}
        if not cheaper or str(models.get(ANALYST_ROLE) or "").strip():
            continue
        tools = out.setdefault("agents", {}).setdefault("tools", {})
        entry = tools.setdefault(provider, {})
        entry["models"] = dict(models, **{ANALYST_ROLE: cheaper})
    return out


def analyst_prompt(task, company, root, jarvis_root=None):
    """The analyst's instructions (its agent file, without the frontmatter) and what this run is about."""
    with open(ANALYST_AGENT, encoding="utf-8") as f:
        text = f.read()
    body = text.split("\n---", 1)[1] if text.startswith("---") and "\n---" in text else text
    jarvis_root = (jarvis_root or os.path.dirname(HERE)).replace("\\", "/")
    return (f"{body.strip()}\n\n## This run\n\n- `<jarvis-root>` = {jarvis_root}\n- ID_Task: {task}\n- Company id: {company}\n"
            f"- Repository: {str(root).replace(chr(92), '/')}\n\nNobody is at the keyboard: run the process to the end, "
            f"without asking anything, and return the summary.\n")


def sweep(paths, company, block, root, runner, out=print, dry_run=False, opener=None, env=None):
    """Collects the feedback of every feature of the project that still needs it and distills the new comments with
    the pr-feedback-analyst. `runner(prompt, cwd, dirs)` runs the analyst once (agent_driver's record).

    Returns {collected, distilled, failed, off, limit}. A suggestion for guidelines.md stays pending: only a person
    decides whether the project memory changes."""
    counts = {"collected": 0, "distilled": 0, "failed": 0, "off": False, "limit": False}
    found = pending(paths.plan)
    for task in found["collect"]:
        if dry_run:
            out(f"feedback: company={company} task={task} action=collect (dry run)")
            continue
        try:
            result, _ = collect(paths.task(task), task, block, company, opener, env)
        except Exception as e:  # noqa: BLE001 - one pull request the forge refused never stops the others
            counts["failed"] += 1
            out(f"feedback: company={company} task={task} collect=ERROR {e}")
            continue
        if result == "OFF":   # no token of the company: no other feature of it can be collected either
            counts["off"] = True
            out(f"feedback: company={company} result=OFF (no token of the company)")
            break
        counts["collected"] += result == "COLLECTED"
    for task, n in pending(paths.plan)["distill"]:
        if dry_run:
            out(f"feedback: company={company} task={task} action=distill comments={n} (dry run)")
            continue
        run = runner(analyst_prompt(task, company, root), root, [paths.project_dir])
        if run.get("limit"):
            counts["limit"] = True
            out(f"feedback: company={company} task={task} distill=LIMIT")
            break
        left = sum(1 for c in all_comments(_read_json(os.path.join(paths.task(task), FEEDBACK_FILE)))
                   if c.get("status") != "distilled")
        counts["distilled" if not left else "failed"] += 1
        out(f"feedback: company={company} task={task} distill={'OK' if not left else 'INCOMPLETE'} comments={n} "
            f"left={left} model={run.get('model') or 'default'}")
    return counts


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _block(company):
    import jarvis_company
    import pr_settings
    _, cfg, _ = jarvis_company.load()
    comp = jarvis_company.resolve(company)
    return comp["id"], pr_settings.effective_block(cfg, comp["id"])


def cmd_collect(paths, args):
    try:
        company, block = _block(args.company)
    except Exception as e:  # noqa: BLE001 - a configuration that cannot be read: nothing to collect with
        print(f"result=OFF reason=configuration: {e}")
        return 0
    try:
        result, data = collect(paths.task(args.task), args.task, block, company)
    except FeedbackError as e:
        print(f"pr_feedback: {e}", file=sys.stderr)
        print("result=ERROR")
        return 1
    except Exception as e:  # noqa: BLE001 - open_pr.PrError of the account rule, or the forge
        print(f"pr_feedback: {e}", file=sys.stderr)
        print("result=ERROR")
        return 1
    if result == "NONE":
        print("result=NONE reason=no pull request recorded for this feature (Plan/<ID_Task>/pull-requests.json)")
        return 0
    if result == "OFF":
        print(f"result=OFF reason=no token of the company '{company}' (pr.token or JARVIS_GITHUB_TOKEN_{re.sub(r'[^A-Z0-9]', '_', company.upper())})")
        return 0
    comments = all_comments(data)
    new = sum(1 for c in comments if c.get("status") != "distilled")
    rework = sum(p.get("rework_commits") or 0 for p in data["pull_requests"])
    final = all(p.get("final") for p in data["pull_requests"])
    print(f"result=COLLECTED prs={len(data['pull_requests'])} comments={len(comments)} new={new} rework_commits={rework} "
          f"final={'yes' if final else 'no'} file={os.path.join(paths.task(args.task), FEEDBACK_FILE)}")
    return 0


def cmd_pending(paths, args):
    found = pending(paths.plan)
    if args.json:
        print(json.dumps({"collect": found["collect"], "distill": [{"task": t, "comments": n} for t, n in found["distill"]]}))
        return 0
    for task in found["collect"]:
        print(f"collect  {task}")
    for task, n in found["distill"]:
        print(f"distill  {task}  ({n} comment(s))")
    print(f"result=OK collect={len(found['collect'])} distill={len(found['distill'])}")
    return 0


def cmd_brief(paths, args):
    data = _read_json(os.path.join(paths.task(args.task), FEEDBACK_FILE))
    if not data:
        print(f"result=NONE reason=nothing collected for {args.task}")
        return 0
    rows = brief(data)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    n = 0
    for p in rows:
        print(f"{p['url']} ({p['state']}, base {p['base']}) - {p['rework_commits']} commit(s) after it was opened")
        for c in p["comments"]:
            n += 1
            where = f" {c.get('path')}:{c.get('line')}" if c.get("path") else ""
            state = f" [{c.get('state')}]" if c.get("state") else ""
            print(f"  {c['id']} {c['kind']}{where}{state}\n    {c['body'][:400].replace(chr(10), ' ')}")
    print(f"result=OK new={n}")
    return 0


def cmd_record(paths, args):
    items = _read_json(args.file)
    if items is None:
        print(f"pr_feedback: unreadable analysis: {args.file}", file=sys.stderr)
        return 2
    try:
        counts = record(paths.project_dir, paths.task(args.task), args.task, items, args.company)
    except FeedbackError as e:
        print(f"pr_feedback: {e}", file=sys.stderr)
        return 2
    for f in counts["failed"]:
        print(f"  not recorded: {f}")
    print(f"result=RECORDED marked={counts['marked']} lessons={counts['lessons']} suggestions={counts['suggestions']} "
          f"eval_candidates={counts['candidates']} failed={len(counts['failed'])}")
    return 0 if not counts["failed"] else 1


def cmd_suggestions(paths, args):
    items = [s for s in read_suggestions(paths.project_dir) if args.all or s.get("status") == "pending"]
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=1))
        return 0
    for s in items:
        print(f"{s['id']} [{s.get('status')}] {s.get('feature')}: {s.get('text')}\n    {s.get('source') or ''}")
    print(f"result=OK suggestions={len(items)}")
    return 0


def cmd_suggestion(paths, args):
    items = read_suggestions(paths.project_dir)
    found = next((s for s in items if s.get("id") == args.id), None)
    if not found:
        print(f"pr_feedback: no suggestion {args.id}", file=sys.stderr)
        return 2
    found.update(status=args.status, decided_at=now())
    write_suggestions(paths.project_dir, items)
    print(f"result=OK {args.id}={args.status}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="pr_feedback.py", description="People's review comments of the flow's pull requests -> lessons.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, text in (("collect", "fetches the people's comments of the feature's pull requests"),
                       ("brief", "the comments not yet classified")):
        s = sub.add_parser(name, help=text)
        s.add_argument("task", help="ID_Task of the feature")
        if name == "brief":
            s.add_argument("--json", action="store_true")
        jp.add_arguments(s)
    s = sub.add_parser("pending", help="features with feedback to collect or to distill (local files only)")
    s.add_argument("--json", action="store_true")
    jp.add_arguments(s)
    s = sub.add_parser("record", help="applies the classification of the pr-feedback-analyst")
    s.add_argument("task", help="ID_Task of the feature")
    s.add_argument("--file", required=True, help=f"the analysis (default name: Plan/<ID_Task>/{ANALYSIS_FILE})")
    jp.add_arguments(s)
    s = sub.add_parser("suggestions", help="pending suggestions for the project memory's guidelines.md")
    s.add_argument("--all", action="store_true", help="also the applied and dismissed ones")
    s.add_argument("--json", action="store_true")
    jp.add_arguments(s)
    s = sub.add_parser("suggestion", help="closes a suggestion after the person decided")
    s.add_argument("id")
    s.add_argument("--status", required=True, choices=["applied", "dismissed"])
    jp.add_arguments(s)
    args = p.parse_args(argv)
    paths = jp.from_args(args, "pr_feedback")
    return {"collect": cmd_collect, "pending": cmd_pending, "brief": cmd_brief, "record": cmd_record,
            "suggestions": cmd_suggestions, "suggestion": cmd_suggestion}[args.cmd](paths, args)


if __name__ == "__main__":
    sys.exit(main())
