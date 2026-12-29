#!/usr/bin/env python3
"""
state_memory.py - the project's decision log (state.md) and the pause snapshot of each feature (handoff.md).

Several features of the same project can be under way at the same time - in other terminals, in other
worktrees, in the unattended jarvis-sdlc, each stage on a different tool. What one feature writes must
not erase what another wrote:

  <artifacts>/<Project>/state.md                 `## Decisions` of the PROJECT: AD-NNN entries, append-only.
                                                 Numbered here, under a lock - never by hand, so two features
                                                 never take the same number.
  <artifacts>/<Project>/Plan/<ID_Task>/handoff.md  pause snapshot of ONE feature (the format is in the
                                                 jarvis-dev memory.md). Each feature has its own file and
                                                 overwrites it whole; nothing else writes there.

The `## Handoff` section that state.md used to carry (one for the whole project) is still read: `handoff show`
falls back to it when the feature has no handoff.md yet and that section names the feature.

Usage:
  python3 <jarvis-root>/scripts/state_memory.py decision add --decision "<one sentence>" --reason "<why>"
        --trade-off "<what was given up>" --scope "<features / packages / layers>" [--supersedes AD-NNN]
        [--company ID] [--root DIR] [--project NAME] [--base DIR]
  python3 <jarvis-root>/scripts/state_memory.py decision list [--active] [...]
  python3 <jarvis-root>/scripts/state_memory.py handoff path <ID_Task> [...]
  python3 <jarvis-root>/scripts/state_memory.py handoff show <ID_Task> [...]
  python3 <jarvis-root>/scripts/state_memory.py handoff list [...]
  python3 <jarvis-root>/scripts/state_memory.py merge-driver <ancestor> <ours> <theirs>

  decision add   appends the next AD-NNN to `## Decisions` (creating state.md when missing) and prints its id;
                 --supersedes marks the old entry `superseded by AD-NNN`. The entry labels are the same in
                 every artifact language.
  decision list  one line per entry (id, status, decision); --active keeps only the active ones.
  handoff path   path of the feature's handoff.md (its folder is created); write the snapshot there, whole.
  handoff show   prints the feature's snapshot - its handoff.md, else the former `## Handoff` of state.md when
                 that one names the feature (result=FOUND|LEGACY|NONE on the last line).
  handoff list   the features of the project with a snapshot: id, stage, last change.
  merge-driver   git merge driver of state.md (installed by artifacts_sync.py in the clone of the artifacts
                 repository): joins the decisions of both sides; an AD number taken on both sides by different
                 decisions is renumbered on the incoming side, with a note. Writes the result over <ours>.

Exit codes: 0 ok, 2 usage error.
"""

import argparse
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import file_lock  # noqa: E402
import jarvis_paths as jp  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

DECISIONS = "## Decisions"
HANDOFF = "## Handoff"
SECTION_RE = re.compile(r"^## .*$", re.MULTILINE)
ENTRY_RE = re.compile(r"^### AD-(\d+)\s*$", re.MULTILINE)
STATUS_RE = re.compile(r"^(- \*\*Status\*\*:).*$", re.MULTILINE)
NOTE_RE = re.compile(r"^- \*\*Note\*\*:.*$", re.MULTILINE)
DECISION_RE = re.compile(r"^- \*\*Decision\*\*:\s*(.*)$", re.MULTILINE)
FEATURE_RE = re.compile(r"^- \*\*Feature\*\*:\s*(.*)$", re.MULTILINE)
STAGE_RE = re.compile(r"^- \*\*(?:Stage|Etapa)\*\*:\s*(.*)$", re.MULTILINE)
EMPTY_STATE = f"# state\n\n{DECISIONS}\n"


# ----------------------------- state.md -----------------------------

def split_sections(text):
    """[(heading or '' for what comes before the first `## `, body)], in order."""
    out, last, heading = [], 0, ""
    for m in SECTION_RE.finditer(text):
        out.append((heading, text[last:m.start()]))
        heading, last = m.group(0).strip(), m.end()
    out.append((heading, text[last:]))
    return out


def join_sections(sections):
    parts = []
    for heading, body in sections:
        parts.append((heading + body) if heading else body)
    text = "".join(parts)
    return text.rstrip("\n") + "\n"


def split_entries(body):
    """(preamble, [(number, block)]) of the `## Decisions` body; each block starts with its `### AD-NNN` line."""
    matches = list(ENTRY_RE.finditer(body))
    if not matches:
        return body, []
    entries = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        entries.append((int(m.group(1)), body[m.start():end].rstrip("\n") + "\n"))
    return body[:matches[0].start()], entries


def join_entries(preamble, entries):
    pre = preamble.rstrip("\n") + "\n\n" if preamble.strip() else "\n\n"
    return pre + "\n".join(block for _, block in entries) + ("\n" if entries else "")


def _decisions_of(text):
    for heading, body in split_sections(text):
        if heading == DECISIONS:
            return split_entries(body)
    return "", []


def _with_decisions(text, preamble, entries):
    sections = split_sections(text or EMPTY_STATE)
    body = join_entries(preamble, entries)
    for i, (heading, _) in enumerate(sections):
        if heading == DECISIONS:
            sections[i] = (heading, body)
            return join_sections(sections)
    # no Decisions section yet: it goes right after the title, before any other section
    sections.insert(1, (DECISIONS, body))
    return join_sections(sections)


def entry_block(number, decision, reason, trade_off, scope, date, status="active"):
    return (f"### AD-{number:03d}\n- **Decision**: {decision}\n- **Reason**: {reason}\n- **Trade-off**: {trade_off}\n"
            f"- **Scope**: {scope}\n- **Date**: {date}\n- **Status**: {status}\n")


def _status_of(block):
    m = STATUS_RE.search(block)
    return m.group(0).split(":", 1)[1].strip() if m else ""


def _set_status(block, status):
    if STATUS_RE.search(block):
        return STATUS_RE.sub(lambda m: f"{m.group(1)} {status}", block, count=1)
    return block.rstrip("\n") + f"\n- **Status**: {status}\n"


def _read(path):
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read()


def add_decision(state_path, decision, reason, trade_off, scope, supersedes=None, today=None):
    """Appends the next AD-NNN under the lock of state.md; returns the new number. ValueError when --supersedes
    names an entry that does not exist."""
    today = today or datetime.date.today().isoformat()
    with file_lock.locked(state_path):
        text = _read(state_path)
        preamble, entries = _decisions_of(text)
        number = max((n for n, _ in entries), default=0) + 1
        if supersedes:
            old = int(re.sub(r"\D", "", supersedes) or 0)
            idx = next((i for i, (n, _) in enumerate(entries) if n == old), None)
            if idx is None:
                raise ValueError(f"no decision AD-{old:03d} in {state_path}")
            entries[idx] = (old, _set_status(entries[idx][1], f"superseded by AD-{number:03d}"))
        entries.append((number, entry_block(number, decision, reason, trade_off, scope, today)))
        file_lock.atomic_write(state_path, _with_decisions(text, preamble, entries))
    return number


def legacy_handoff(text):
    """Body of the former project-level `## Handoff` of state.md ('' when there is none)."""
    for heading, body in split_sections(text):
        if heading == HANDOFF:
            return body.strip("\n")
    return ""


def merge_state(ours, theirs):
    """state.md of both sides joined: decisions by number; the same number with a different decision on the
    incoming side is renumbered after the last one, with a note. Everything else (title, a former Handoff)
    comes from ours. Returns (text, [renumbered (old, new)])."""
    pre_o, mine = _decisions_of(ours)
    _, other = _decisions_of(theirs)
    by_number = {n: block for n, block in mine}
    seen_blocks = {_canon(block) for block in by_number.values()}
    pending, renumbered, from_theirs = [], [], set()
    for n, block in other:
        if n in by_number:
            if _canon(block) == _canon(by_number[n]):
                # same decision on both sides; a status changed on one side (superseded) wins over `active`
                if _status_of(block) != _status_of(by_number[n]) and _status_of(by_number[n]) == "active":
                    by_number[n] = _set_status(by_number[n], _status_of(block))
                    from_theirs.add(n)
                continue
            if _canon(block) in seen_blocks:
                continue
            pending.append((n, block))
        else:
            by_number[n] = block
            seen_blocks.add(_canon(block))
            from_theirs.add(n)
    top = max(by_number, default=0)
    moved = {}
    for n, block in pending:
        top += 1
        new = ENTRY_RE.sub(f"### AD-{top:03d}", block, count=1).rstrip("\n")
        new += f"\n- **Note**: numbered AD-{n:03d} by another run at the same time; renumbered at the merge\n"
        by_number[top] = new
        moved[n] = top
        from_theirs.add(top)
        renumbered.append((n, top))
    if moved:
        # a `superseded by AD-old` written on the other side points to the new number
        for n in from_theirs:
            status = _status_of(by_number[n])
            m = re.match(r"superseded by AD-(\d+)$", status)
            if m and int(m.group(1)) in moved:
                by_number[n] = _set_status(by_number[n], f"superseded by AD-{moved[int(m.group(1))]:03d}")
    entries = sorted(by_number.items())
    return _with_decisions(ours or theirs, pre_o, entries), renumbered


def _canon(block):
    """The decision of an entry without its number and status (what makes two entries the same decision)."""
    body = ENTRY_RE.sub("", block, count=1)
    body = STATUS_RE.sub("", body)
    body = NOTE_RE.sub("", body)
    return re.sub(r"\s+", " ", body).strip()


# ----------------------------- commands -----------------------------

def cmd_decision_add(paths, args):
    try:
        number = add_decision(paths.state, args.decision.strip(), args.reason.strip(), args.trade_off.strip(),
                              args.scope.strip(), args.supersedes)
    except ValueError as e:
        print(f"state_memory: {e}", file=sys.stderr)
        return 2
    except file_lock.LockTimeout as e:
        print(f"state_memory: {e} - try again", file=sys.stderr)
        return 2
    print(f"AD-{number:03d}")
    return 0


def cmd_decision_list(paths, args):
    _, entries = _decisions_of(_read(paths.state))
    shown = 0
    for n, block in entries:
        status = _status_of(block) or "active"
        if args.active and status != "active":
            continue
        m = DECISION_RE.search(block)
        print(f"AD-{n:03d} ({status}): {m.group(1).strip() if m else ''}")
        shown += 1
    if not shown:
        print("(no decision recorded)" if not entries else "(no active decision)")
    return 0


def cmd_handoff_path(paths, args):
    path = paths.handoff(args.task)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print(path)
    return 0


def cmd_handoff_show(paths, args):
    own = paths.handoff(args.task)
    if os.path.isfile(own):
        print(_read(own).rstrip("\n"))
        print("result=FOUND")
        return 0
    legacy = legacy_handoff(_read(paths.state))
    m = FEATURE_RE.search(legacy)
    if legacy and m and args.task.lower() in m.group(1).lower():
        print(f"(former project-level Handoff of {paths.state} - the next pause writes {own})")
        print(legacy)
        print("result=LEGACY")
        return 0
    print(f"(no handoff for {args.task})")
    print("result=NONE")
    return 0


def cmd_handoff_list(paths, args):
    rows = []
    if os.path.isdir(paths.plan):
        for name in sorted(os.listdir(paths.plan)):
            path = os.path.join(paths.plan, name, jp.HANDOFF_FILE)
            if os.path.isfile(path):
                m = STAGE_RE.search(_read(path))
                when = datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
                rows.append(f"{name}  {when}  {m.group(1).strip() if m else '-'}")
    legacy = legacy_handoff(_read(paths.state))
    if legacy:
        m = FEATURE_RE.search(legacy)
        rows.append(f"(former Handoff in state.md: {m.group(1).strip() if m else '-'})")
    print("\n".join(rows) if rows else "(no feature with a handoff)")
    return 0


def cmd_merge_driver(args):
    ours, theirs = _read(args.ours), _read(args.theirs)
    text, renumbered = merge_state(ours, theirs)
    file_lock.atomic_write(args.ours, text)
    for old, new in renumbered:
        print(f"state.md: AD-{old:03d} of the other side renumbered to AD-{new:03d}", file=sys.stderr)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="state_memory.py", description="Decisions of the project and handoff of each feature.")
    sub = p.add_subparsers(dest="area", required=True)

    def common(sp):
        jp.add_arguments(sp)

    dec = sub.add_parser("decision", help="AD-NNN entries of state.md")
    dsub = dec.add_subparsers(dest="cmd", required=True)
    sp = dsub.add_parser("add", help="Appends the next AD-NNN")
    sp.add_argument("--decision", required=True)
    sp.add_argument("--reason", required=True)
    sp.add_argument("--trade-off", dest="trade_off", required=True)
    sp.add_argument("--scope", required=True)
    sp.add_argument("--supersedes", default=None, help="AD-NNN replaced by this decision")
    common(sp)
    sp.set_defaults(fn=cmd_decision_add)
    sp = dsub.add_parser("list", help="Lists the decisions")
    sp.add_argument("--active", action="store_true")
    common(sp)
    sp.set_defaults(fn=cmd_decision_list)

    hand = sub.add_parser("handoff", help="Pause snapshot of a feature")
    hsub = hand.add_subparsers(dest="cmd", required=True)
    for name, fn, helptext in (("path", cmd_handoff_path, "Path of the feature's handoff.md"),
                               ("show", cmd_handoff_show, "Prints the feature's snapshot")):
        sp = hsub.add_parser(name, help=helptext)
        sp.add_argument("task", help="ID_Task")
        common(sp)
        sp.set_defaults(fn=fn)
    sp = hsub.add_parser("list", help="Features with a snapshot")
    common(sp)
    sp.set_defaults(fn=cmd_handoff_list)

    mrg = sub.add_parser("merge-driver", help="git merge driver of state.md")
    mrg.add_argument("ancestor")
    mrg.add_argument("ours")
    mrg.add_argument("theirs")

    args = p.parse_args(argv)
    if args.area == "merge-driver":
        return cmd_merge_driver(args)
    return args.fn(jp.from_args(args, "state_memory"), args)


if __name__ == "__main__":
    raise SystemExit(main())
