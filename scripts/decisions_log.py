#!/usr/bin/env python3
"""
decisions_log.py - log of the flow's questions and decisions, for the `decisions.md` document of the Entrega.

Every question asked to the user during the jarvis-dev (and every assumption made because the story
did not bring the information) is recorded here at the moment it is answered, with the context, the
options, the recommendation and the decision. The log lives in <artifacts>/<Project>/Plan/<ID_Task>/questions.jsonl
(a feature that started with the former perguntas.jsonl keeps it) - a single file, not versioned per run, that
crosses sessions and resumptions: without it, a resumed session would have no way to list the questions of the
previous sessions. Standard library only.

Kinds (`--kind`; the Portuguese values lacuna | fluxo are accepted as aliases):
  gap     Decision taken for LACK OF INFORMATION in the story / in the Jira card: requirement
          clarification, edge case, business rule not described, technical choice the story did not
          define, and the assumptions made without asking (automatic mode or recorded default).
  flow    Question about running the flow: company, sizing, stage approvals, skipping the
          Plan, execution mode (inline/batches), discarding a High finding, push to a protected
          branch, selection of the Entrega documents.

Who decided (`--by`): user (default) | assumption (assumed without asking) | automatic (automatic advance
requested by the user) | autonomous (taken by the agent during an unattended run, by the recommended answer);
the Portuguese values usuario | premissa | automatico | autonomo are accepted as aliases.
New entries are written with the English values; entries written with the Portuguese ones are still read.

Usage:
  python3 <jarvis-root>/scripts/decisions_log.py add <ID_Task> --stage <stage> --kind gap|flow
        --context "<why the question came up>" --question "<the question>"
        --options "<option A> | <option B> | <option C>" --recommended "<the recommended one>"
        --decision "<what was decided>" [--by user|assumption|automatic|autonomous]
        [--company ID] [--root DIR] [--project NAME] [--base DIR]
  python3 <jarvis-root>/scripts/decisions_log.py list <ID_Task> [--md | --json] [--language en] [...]
  python3 <jarvis-root>/scripts/decisions_log.py count <ID_Task> [...]

  add    Appends an entry (sequential id D-NN). The same question in the same stage is not duplicated:
         the existing entry is updated with the new decision.
  list   Lists the entries (kind and author always in the English values); --md prints the two tables in
         the decisions.md format, ready to paste, with the structure (titles, columns, markers) in the
         artifact language: --language (alias --idioma), else the `language` of the company of --company,
         else the one at the root of the configuration file, else English. questions.jsonl does not change:
         the stored keys and values are the same in any language.
  count  Prints `gap=<n> flow=<n>`.

Never record a secret, token or personal data: only the text of the question and of the decision.
Exit codes: 0 ok, 2 usage error.
"""

import argparse
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

LOG_FILE = "questions.jsonl"  # the former perguntas.jsonl is still read and kept (jarvis_paths.LEGACY_NAMES)
KINDS = ("gap", "flow")
BY = ("user", "assumption", "automatic", "autonomous")
# Portuguese values of --kind / --by (and of entries written before the English values): accepted, read as English.
KIND_ALIASES = {"lacuna": "gap", "fluxo": "flow"}
BY_ALIASES = {"usuario": "user", "usuário": "user", "premissa": "assumption", "automatico": "automatic",
              "automático": "automatic", "autonomo": "autonomous", "autônomo": "autonomous"}
# Canonical names (Portuguese); render_md swaps them for the ones of the artifact language (labels/decisions.json).
KIND = "decisions"
BY_NOTE = {"user": "", "assumption": "premissa assumida, sem pergunta", "automatic": "avanço automático",
           "autonomous": "decisão autônoma, sem pergunta"}
BY_LABEL = {k: (f" *({v})*" if v else "") for k, v in BY_NOTE.items()}
COLUMNS = ["#", "Etapa", "Contexto", "Pergunta", "Opções", "Recomendação", "Decisão tomada"]
SECTIONS = (("gap", "Decisões por falta de informação na história"), ("flow", "Perguntas do fluxo"))
OPEN_QUESTION = "pergunta aberta"
NO_QUESTION = "nenhuma pergunta deste tipo foi registrada"


def normalize_kind(value):
    """English value of a kind (lacuna -> gap, fluxo -> flow); anything else unchanged."""
    v = str(value or "").strip().lower()
    return KIND_ALIASES.get(v, v)


def normalize_by(value):
    """English value of who decided (usuario -> user, premissa -> assumption, automatico -> automatic)."""
    v = str(value or "").strip().lower()
    return BY_ALIASES.get(v, v)


def log_path(plan_dir, write=False):
    return jp.file_path(plan_dir, LOG_FILE, write)


def read_log(plan_dir, normalize=True):
    """Entries of the questions.jsonl (or the former perguntas.jsonl) of Plan/<ID_Task>, in order; an invalid line
    is ignored. With normalize (default), `kind` and `by` come in the English values whatever the stored ones."""
    path = log_path(plan_dir)
    out = []
    if not os.path.isfile(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            ln = ln.strip()
            if not ln:
                continue
            try:
                rec = json.loads(ln)
            except ValueError:
                continue
            if isinstance(rec, dict) and rec.get("question"):
                if normalize:
                    rec = dict(rec, kind=normalize_kind(rec.get("kind")),
                               **({"by": normalize_by(rec.get("by"))} if "by" in rec else {}))
                out.append(rec)
    return out


def _norm(text):
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def _cell(text):
    """Text for a markdown table cell: one line, no '|'."""
    return re.sub(r"\s+", " ", (text or "").replace("|", "/")).strip() or "-"


def split_options(value):
    return [o.strip() for o in re.split(r"\s*\|\s*", value or "") if o.strip()]


def render_md(entries, language=None):
    """The two tables of decisions.md, with the structure in the artifact language (Portuguese when the language
    starts with `pt`; English otherwise and when none is given). The content of the entries is not translated."""
    def t(term):
        return al.name(term, KIND, language or al.DEFAULT_LANGUAGE)

    columns = [t(c) for c in COLUMNS]
    out = []
    for kind, title in SECTIONS:
        rows = [e for e in entries if normalize_kind(e.get("kind")) == kind]
        out.append(f"## {t(title)}\n")
        if not rows:
            out.append(f"{t('N/A porque')} {t(NO_QUESTION)}.\n")
            continue
        out.append("| " + " | ".join(columns) + " |")
        out.append("| " + " | ".join("-" * max(3, len(c)) for c in columns) + " |")
        for n, e in enumerate(rows, 1):
            options = " · ".join(e.get("options") or []) or t(OPEN_QUESTION)
            note = BY_NOTE.get(normalize_by(e.get("by")), "")
            decision = _cell(e.get("decision")) + (f" *({t(note)})*" if note else "")
            out.append("| " + " | ".join([str(n), _cell(e.get("stage")), _cell(e.get("context")), _cell(e.get("question")),
                                          _cell(options), _cell(e.get("recommended")), decision]) + " |")
        out.append("")
    return "\n".join(out)


def _root_default(args):
    return (str(args.root or ".").strip() in ("", ".", "./", ".\\") and not args.project and not args.base
            and not (getattr(args, "group", None) or "").strip())


def _session_project_dir(task):
    """Project folder of the Claude Code session when it is bound to this ID_Task (the folder of the dashboard, set by
    `stats.py bind ... --root <repository>`), else None."""
    sid = jp.session_id()
    if not sid:
        return None
    try:
        import stats
        store = stats.Store.from_env()
        st = (stats.read_json(store.session_state(sid)) or {}) if store else {}
    except Exception:  # noqa: BLE001 - without statistics, the cwd decides as before
        return None
    if st.get("task") == task and (st.get("tk_dir") or st.get("project_dir")):
        return st.get("tk_dir") or st.get("project_dir")
    return None


def _plan_dir(args):
    if os.path.isdir(args.task):
        return os.path.abspath(args.task)
    if _root_default(args):
        # Without --root the cwd would decide the project - and the cwd is often not the documented repository (the
        # session of the skill runs elsewhere). The session bound to this ID_Task knows the right folder.
        bound = _session_project_dir(args.task)
        if bound:
            return os.path.join(bound, jp.PLAN, jp._sanitize(args.task))
        print("decisions_log: warning: no --root - the project comes from the current folder "
              f"({os.path.abspath('.')}); pass --root <repository>", file=sys.stderr)
    paths = jp.from_args(args, "decisions_log")
    try:
        return paths.task(args.task)
    except jp.PathError as e:
        print(f"decisions_log: invalid task ID: {e}", file=sys.stderr)
        raise SystemExit(2)


def record(plan_dir, stage, kind, context, question, decision, options="", recommended="", by="user"):
    """Records one entry in the questions.jsonl of plan_dir (the same question of the same stage is updated) and returns
    (entry, verb). Used by `add` and by the unattended orchestrator for the decisions it takes by itself."""
    os.makedirs(plan_dir, exist_ok=True)
    entries = read_log(plan_dir, normalize=False)  # entries written before keep their stored values
    rec = {
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "stage": str(stage).strip(), "kind": normalize_kind(kind), "by": normalize_by(by),
        "context": str(context).strip(), "question": str(question).strip(),
        "options": split_options(options) if isinstance(options, str) else [str(o).strip() for o in options or [] if str(o).strip()],
        "recommended": str(recommended or "").strip(),
        "decision": str(decision).strip(),
    }
    same = next((e for e in entries if _norm(e.get("question")) == _norm(rec["question"])
                 and _norm(e.get("stage")) == _norm(rec["stage"])), None)
    if same:
        rec["id"] = same.get("id")
        entries[entries.index(same)] = rec
        verb = "updated"
    else:
        rec["id"] = f"D-{len(entries) + 1:02d}"
        entries.append(rec)
        verb = "recorded"
    path = log_path(plan_dir, write=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return rec, verb


def cmd_add(args):
    for field in ("context", "question", "decision"):
        if not (getattr(args, field) or "").strip():
            print(f"decisions_log: --{field} is required", file=sys.stderr)
            return 2
    plan_dir = _plan_dir(args)
    rec, verb = record(plan_dir, args.stage, args.kind, args.context, args.question, args.decision,
                       args.options, args.recommended, args.by)
    print(f"decisions_log: {rec['id']} {verb} ({rec['kind']}, {rec['stage']}) in {log_path(plan_dir)}")
    return 0


def cmd_list(args):
    entries = read_log(_plan_dir(args))
    if getattr(args, "by", None):
        entries = [e for e in entries if normalize_by(e.get("by", "user")) == args.by]
    if args.json:
        print(json.dumps(entries, ensure_ascii=False, indent=2))
    elif args.md:
        print(render_md(entries, jp.resolve_language(getattr(args, "company", None), getattr(args, "language", None))))
    else:
        for e in entries:
            print(f"{e.get('id')} [{e.get('kind')}] {e.get('stage')}: {e.get('question')} -> {e.get('decision')}")
        print(f"decisions_log: {len(entries)} entry(ies)")
    return 0


def cmd_count(args):
    entries = read_log(_plan_dir(args))
    print(" ".join(f"{k}={sum(1 for e in entries if e.get('kind') == k)}" for k in KINDS))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="decisions_log.py", description="Log of the flow's questions and decisions (source of decisions.md).")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="Records an answered question or an assumption made")
    a.add_argument("task", help="Task ID (Jira key or slug) or the Plan/<ID_Task> directory")
    a.add_argument("--stage", required=True, help="Stage in which the question came up (Empresa, Constitution, Specify, Plan, Tasks, Execute, Validation, Entrega)")
    a.add_argument("--kind", required=True, type=normalize_kind, choices=KINDS,
                   help="gap = information missing in the story; flow = running the flow (aliases: lacuna, fluxo)")
    a.add_argument("--context", required=True, help="Why the question came up: what the story said (or did not say)")
    a.add_argument("--question", required=True, help="The question asked")
    a.add_argument("--options", default="", help="Options presented, separated by ' | ' (empty = open question)")
    a.add_argument("--recommended", default="", help="The recommended option and the reason in a few words")
    a.add_argument("--decision", required=True, help="What was decided")
    a.add_argument("--by", default="user", type=normalize_by, choices=BY,
                   help="Who decided (default: user; aliases: usuario, premissa, automatico, autonomo)")
    jp.add_arguments(a)
    a.set_defaults(fn=cmd_add)

    for name, fn, hlp in (("list", cmd_list, "Lists the entries"), ("count", cmd_count, "Counts the entries per kind")):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("task", help="Task ID or the Plan/<ID_Task> directory")
        if name == "list":
            s.add_argument("--md", action="store_true", help="The two tables in the decisions.md format")
            s.add_argument("--json", action="store_true", help="JSON output")
            s.add_argument("--by", default=None, type=normalize_by, choices=BY,
                           help="Only the entries decided by this author (e.g. autonomous)")
            s.add_argument("--language", "--idioma", dest="language", default=None,
                           help="Artifact language for --md (default: the `language` of the company of --company, else the one at the root of the configuration file, else English; --idioma is a Portuguese alias)")
        jp.add_arguments(s)
        s.set_defaults(fn=fn)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
