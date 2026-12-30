#!/usr/bin/env python3
"""
delivery_prepare.py - prepares the Entrega (Delivery) stage in ONE call.

Before this script the orchestrator ran, one command per turn, the entry gate, the paths of the stage, the commit
range, three git commands and two code graph queries - and then wrote all of it again inside the payload of each
writer. Each of those turns reads the whole window of the flow again, and the Entrega is the stage that starts with
the largest one. Here everything runs once and goes to a file: the orchestrator reads a short summary and hands the
path of the package to the agents.

What it does, in order:
  1. Entry gate: validate_validation.py <ID_Task> (which chains validate_state.py). Non-zero = stops, exit 1.
  2. Resolves the output directory (Resume/<ID_Task>, created) and the write path of each selected document
     (this run's version, as `jarvis_paths.py --doc <doc> --write`).
  3. Resolves the commit range of the feature - the '**Diff range**' of validation.md, or '<hash of the first
     task>^..HEAD' in a quick-profile feature - and collects the git surface: branch, base, `git log --oneline`,
     `git diff --name-status` and `git diff --stat` of the range.
  4. Asks the code graph for the areas and tests reached by the range (impact) - when the graph answers.
  5. Writes Plan/<ID_Task>/delivery-package.md with all of it, plus the paths of the feature's artifacts that exist,
     the Constitution digest command of each agent, the command of the decisions log and the language/structure.
  6. Prints the summary: the path of the package, the write paths, the range and the counts.

Usage:
  python3 <jarvis-root>/scripts/delivery_prepare.py <ID_Task> [--docs pr,decisions|pr|decisions|all]
                                                  [--no-chain] [--root DIR] [--company ID] [--project NAME] [--base DIR]

  --docs      The documents selected in the Entrega (default: all = pr,decisions). `none` needs no package: run the
              exit gate directly (validate_resume.py --docs none). With the pull request on for the company
              (open_pr.py check = ON), a selection without `pr` is refused while the feature has no pull-request.md.
  --no-chain  Does not run the entry gate (it has just run in this same turn).

Exit codes: 0 package written, 1 entry gate failed or range not resolved, 2 usage error.
"""

import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import validate_jira as vj  # noqa: E402
import validate_resume as vr  # noqa: E402
import validate_state as vs  # noqa: E402
import validate_acceptance as va  # noqa: E402
from push_feature import git, pick_remote, remote_default_branch  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE_NAME = "delivery-package.md"
PLAN_DOCS = ("spec.md", "clarify.md", "context.md", "plan.md", "tasks.md", "validation.md", "final-validation.md")
DOC_NAMES = {"pr": "pull-request", "decisions": "decisions"}
DOC_AGENTS = {"pr": "pull-request-writer", "decisions": "decisions-writer"}
DOC_DIGEST = {"pr": "resume"}   # decisions.md needs no Constitution digest
MAX_SURFACE_LINES = 400                            # per git output; a larger feature gets the head and the count


def run_script(name, argv, timeout=600):
    """(exit code, combined output) of another script of this folder."""
    try:
        out = subprocess.run([sys.executable, os.path.join(HERE, name)] + argv, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as e:
        return 124, str(e)
    return out.returncode, (out.stdout + out.stderr).strip()


def common_argv(args):
    """--root/--company/--project/--base/--group as given, for the chained scripts and for the printed commands."""
    argv = ["--root", args.root]
    for flag in ("company", "project", "base", "group"):
        value = getattr(args, flag, None)
        if value:
            argv += [f"--{flag}", value]
    return argv


def feature_range(plan_dir, root):
    """(range, reason) - the commit range of the feature, or None and why."""
    errors, warnings = [], []
    if vs.feature_profile(plan_dir) == "quick":
        return vs._quick_range(plan_dir, root, errors, warnings, "delivery"), "; ".join(errors + warnings)
    report = jp.latest(plan_dir, "validation.md")
    if not os.path.exists(report):
        return None, "validation.md not found"
    with open(report, "r", encoding="utf-8") as f:
        text = al.canon(f.read(), "validation")
    m = vs.RANGE_HEADER_RE.search(text)
    value = m.group(1).strip().strip("`") if m else ""
    return (value or None), ("" if value else "validation.md has no '**Diff range**'")


def clip(text):
    lines = text.splitlines()
    if len(lines) <= MAX_SURFACE_LINES:
        return text
    return "\n".join(lines[:MAX_SURFACE_LINES]) + f"\n... (+{len(lines) - MAX_SURFACE_LINES} line(s); run the command for the rest)"


def acceptance_section(args, plan_dir):
    """Lines of the package about the acceptance tests of the feature on the current HEAD (what the PR text reports)."""
    st = va.state(plan_dir, args.root, *(getattr(args, flag, None) for flag in ("company", "project", "base", "group")))
    result, results = st["result"], st["results"] or {}
    out = ["", "## Acceptance tests (state on the current HEAD)", ""]
    if result == "PASS":
        tot = results.get("totals") or {}
        out.append(f"- Result: **passed** on `{str(results.get('commit') or '')[:10]}` · {tot.get('passed', 0)} passed · "
                   f"{tot.get('failed', 0)} failed · {tot.get('manual', 0)} manual (not automated)"
                   + (f" · environment `{results['environment']}`" if results.get("environment") else ""))
        for s in results.get("scenarios") or []:
            out.append(f"  - {s.get('status')} · {s.get('kind')} · {s.get('scenario')} → expected: {s.get('expected')}"
                       + (" · with a simulated dependency" if s.get("simulated") else ""))
    elif result == "WAIVED":
        out.append(f"- Result: **not run** - waived by decision: {st['reason']}")
    elif result == "SKIP":
        out.append(f"- Result: **not run** - {st['reason'] or 'the stage does not apply to this feature'}")
    else:
        out.append(f"- Result: **{result}** - the scenarios did not pass on what is published; the text cannot state that they did")
        out += [f"  - {m}" for m in st["messages"][:10]]
    out += ["", "In the PR text this goes to **Tests › Acceptance tests**: the scenarios written out in full (the sentence, "
            "never its `CT-NN`) with the totals, or `Not run - <reason>`. No path, report file or tool of the flow."]
    return out, result


def pr_agent_section(args, out):
    """`## Pull request rules of the company` in the package, when the company has a valid pull request agent: its
    rules replace the template of Jarvis for pull-request.md. Returns the agent's name, or None."""
    if not getattr(args, "company", None):
        return None
    try:
        import jarvis_company
        import pr_settings
        path, cfg, _ = jarvis_company.load(getattr(args, "config", None))
        company = jarvis_company.resolve(args.company, getattr(args, "config", None))
        agent = pr_settings.agent(cfg, company["id"], os.path.dirname(path))
    except Exception:  # noqa: BLE001
        return None
    if not agent or agent["errors"]:
        return None
    targets = ", ".join(t["base"] + (f" (title: `{t['title']}`)" if t.get("title") else "") for t in agent["targets"]) \
        or "the configuration's base"
    out += ["", "## Pull request rules of the company (pull-request-writer)", "",
            f"- Agent: `{agent['name']}` - read the body of `{agent['path']}` once and write `pull-request.md` by ITS rules "
            "(title format, sections, order, language of the text), instead of the template of Jarvis.",
            f"- Pull requests that will be opened with this text: {targets}. The title of the file is the `# ` line; a "
            "target with a title template wraps it.",
            "- What no company rule overrides: the frontmatter of the file (created_at, updated_at, task), never invent, "
            "nothing that only exists on the flow's machine (documents, tools and IDs of the flow), nothing sensitive, the "
            "card cited with `Refs`, never closed (`Closes #N`), and the text never asks to merge, approve or turn on "
            "auto-merge - the merge is always a person's.",
            f"- Own gate: `validate_resume.py {args.target} --only pr --company {args.company}` checks only those rules."]
    return agent["name"]


def build_package(args, paths, plan_dir, resume_dir, selected, writes, rng):
    root, common = args.root, " ".join(common_argv(args))
    language = jp.resolve_language(getattr(args, "company", None), None)
    structure = "Portuguese" if al.is_portuguese(language) else "English"
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")[1]
    remote, _ = pick_remote(root, branch, None)
    base = remote_default_branch(root, remote) if remote else None
    log = git(root, "log", "--oneline", rng)[1]
    names = git(root, "diff", "--name-status", rng)[1]
    stat = git(root, "diff", "--stat", rng)[1]
    out = [f"# Delivery package - {args.target}", "",
           "Generated by `delivery_prepare.py` for the agents of the Entrega. Read it once; open the code and the artifacts "
           "below selectively. Nothing here is to be cited in the documents: they are self-contained.", "",
           "## Feature", "",
           f"- ID_Task: `{args.target}`",
           f"- Repository: `{os.path.abspath(root)}`",
           f"- Branch: `{branch}`" + (f" · base: `{base}`" if base else " · base: not resolved (no remote HEAD)"),
           f"- Commit range: `{rng}`",
           f"- Language of the artifacts: `{language}` · structure of the documents: {structure} "
           f"(template: `resume-template{'.pt-BR' if structure == 'Portuguese' else ''}.md`)", "",
           "## Documents of this run", ""]
    for doc in sorted(selected):
        line = f"- `{DOC_NAMES[doc]}.md` · agent `{DOC_AGENTS[doc]}` · write to `{writes[doc]}` · own gate: " \
               f"`python3 <jarvis-root>/scripts/validate_resume.py {args.target} --only {doc} {common}`"
        out.append(line)
    out += ["", "## Constitution (run the command of your document once, at the start)", ""]
    for doc in sorted(selected):
        if doc in DOC_DIGEST:
            out.append(f"- `{DOC_AGENTS[doc]}`: `python3 <jarvis-root>/scripts/validate_constitution.py --digest {DOC_DIGEST[doc]} {common}`")
    business = os.path.join(paths.constitution, "business.md")
    if os.path.isfile(business):
        out.append(f"- Text of the business rules, to write out in full: `{business}`")
    card = paths.jira_file(args.target) if vj.KEY_RE.match(args.target.upper()) else None
    if card and os.path.isfile(card):
        out.append(f"- Jira card - brief: `python3 <jarvis-root>/scripts/validate_jira.py {args.target} --brief {common}` "
                   f"(a section in full with `--section \"<name>\"`); file: `{card}`")
    if "decisions" in selected:
        out += ["", "## Decisions log (decisions-writer)", "",
                f"- `python3 <jarvis-root>/scripts/decisions_log.py list {args.target} --md {common}`"]
    out += ["", "## Artifacts of the feature (the ones that exist)", ""]
    for name in PLAN_DOCS:
        path = jp.latest(plan_dir, name)
        if os.path.exists(path):
            out.append(f"- `{path}`")
    if os.path.isfile(paths.state):
        out.append(f"- `{paths.state}` › Decisions")
    out += ["", "## Git surface", "", f"### git log --oneline {rng}", "", "```", clip(log), "```", "",
            f"### git diff --name-status {rng}", "", "```", clip(names), "```", "",
            f"### git diff --stat {rng}", "", "```", clip(stat), "```"]
    rc, impact = run_script("code_graph.py", ["impact", "--range", rng] + common_argv(args), timeout=120)
    if rc == 0 and impact:
        out += ["", "## Areas and tests reached (code graph - it locates; check the code before asserting)", "", "```", clip(impact), "```"]
    else:
        out += ["", "## Areas and tests reached", "", "Code graph unavailable for this range - use the git surface above."]
    acceptance = "-"
    agent = None
    if "pr" in selected:
        agent = pr_agent_section(args, out)
        lines, acceptance = acceptance_section(args, plan_dir)
        out += lines
    package = os.path.join(plan_dir, PACKAGE_NAME)
    with open(package, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    return package, {"commits": len(log.splitlines()), "files": len(names.splitlines()), "branch": branch, "base": base,
                     "language": language, "graph": rc == 0 and bool(impact), "acceptance": acceptance, "agent": agent}


def _has_pr_text(args):
    """The feature already has a pull-request.md (an on-demand run that only updates decisions.md keeps it)."""
    try:
        return os.path.isfile(jp.from_args(args, "delivery_prepare").doc(args.target, "pull-request"))
    except jp.PathError:
        return False


def main(argv=None):
    p = argparse.ArgumentParser(prog="delivery_prepare.py", description="Prepares the Entrega stage in one call: entry gate, paths, commit range, git surface and code graph impact, written to Plan/<ID_Task>/delivery-package.md.")
    p.add_argument("target", help="Task ID (Jira key or slug)")
    jp.add_arguments(p)
    p.add_argument("--docs", default=None, help="Documents selected in the Entrega: pr, decisions (comma-separated) or all (default)")
    p.add_argument("--no-chain", action="store_true", help="Does not run the entry gate (validate_validation.py)")
    args = p.parse_args(argv)

    selected = vr.parse_docs(args.docs)
    if selected is None:
        print(f"delivery_prepare: invalid --docs: '{args.docs}' (use pr, decisions, a comma-separated list or all)", file=sys.stderr)
        return 2
    reason = None if "pr" in selected else vr.pr_mandatory(args)
    if reason and not _has_pr_text(args):
        print(f"delivery_prepare: pull-request.md is mandatory - {reason}; select pr (or pr,decisions)", file=sys.stderr)
        return 2
    if not selected:
        print("delivery_prepare: no document selected - nothing to prepare; close the stage with validate_resume.py --docs none", file=sys.stderr)
        return 2
    if not os.path.isdir(args.root):
        print(f"delivery_prepare: project repository not found: {args.root}", file=sys.stderr)
        return 2
    paths = jp.from_args(args, "delivery_prepare")
    try:
        plan_dir, resume_dir = paths.task(args.target), paths.resume_task(args.target)
    except jp.PathError as e:
        print(f"delivery_prepare: invalid task ID: {e}", file=sys.stderr)
        return 2
    if not os.path.isdir(plan_dir):
        print(f"delivery_prepare: {plan_dir} not found - is the ID_Task right?", file=sys.stderr)
        return 2

    if not args.no_chain:
        rc, output = run_script("validate_validation.py", [args.target] + common_argv(args))
        if rc != 0:
            print(output)
            print(f"\ndelivery_prepare: entry gate failed (validate_validation.py exit {rc}) - the Entrega does not start")
            return 1

    rng, reason = feature_range(plan_dir, args.root)
    if not rng:
        print(f"delivery_prepare: commit range of the feature not resolved - {reason or 'unknown reason'}")
        return 1
    os.makedirs(resume_dir, exist_ok=True)
    writes = {doc: paths.doc(args.target, DOC_NAMES[doc], write=True) for doc in selected}
    package, info = build_package(args, paths, plan_dir, resume_dir, selected, writes, rng)

    print(f"delivery_prepare: package written to {package}")
    print(f"  entry gate: {'skipped (--no-chain)' if args.no_chain else 'validate_validation.py exit 0'}")
    print(f"  range: {rng} · {info['commits']} commit(s) · {info['files']} file(s) · branch {info['branch']}"
          + (f" · base {info['base']}" if info["base"] else ""))
    print(f"  language: {info['language']} · code graph: {'impact included' if info['graph'] else 'unavailable'}"
          f" · acceptance tests: {info['acceptance']}")
    for doc in sorted(selected):
        print(f"  {DOC_NAMES[doc]}.md → {DOC_AGENTS[doc]} → {writes[doc]}")
    if info.get("agent"):
        print(f"  pull-request.md by the rules of the company's pull request agent: {info['agent']}")
    print("  payload of each agent: the path of the package, its write path and the language - nothing pasted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
