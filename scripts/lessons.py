#!/usr/bin/env python3
"""
lessons.py - deterministic control of the jarvis lessons layer.

The LLM provides the judgement (which failure happened, how to word the lesson, which
signal grounds it). This script takes care of everything mechanical: IDs, recurrence
count by distinct features, candidate->confirmed promotion, pruning, demotion and
rendering of the playbook readable by humans/agents. Controlling that by hand is
exactly what rots a lessons file, so it lives here, not in a prompt.

Canonical state:   <JARVIS_ARTIFACTS_DIR>/<Project>/lessons.json   (machine-owned - do NOT edit by hand)
Rendered view:     <JARVIS_ARTIFACTS_DIR>/<Project>/lessons.md     (regenerated on every write)

Standard library only. No dependencies. The script file lives in the `scripts/`
directory of this skill - invoke it as `python3 <jarvis-root>/scripts/lessons.py ...`
(never `python3 scripts/lessons.py` from the root of a consumer project). Run it
with the cwd in the project repository (the project name is detected from the git
root folder) or pass --root / --project; --base replaces JARVIS_ARTIFACTS_DIR.

Commands:
  add        Records a grounded lesson from a verification signal.
             --dedup: before creating a new lesson, asks the JEV (TypeSafe, block of the company of
             --company) whether an existing lesson says the same; high confidence = merges (the
             recurrence counts and the candidate->confirmed promotion works even with different wordings).
  list       Prints the lessons (default: confirmed) to be loaded in Specify/Plan.
             --for "<feature summary>": keeps only the lessons the JEV considers relevant
             (saves context); JEV unavailable or in shadow mode = lists all of them.
  penalize   Marks a confirmed lesson as having failed when applied (-> quarantine).
  prune      Drops stale candidates that were not corroborated (also runs automatically on add/list).
  status     Prints counts (used by the self-check in validate.md).
  init       Creates the empty store + the rendered file.
  merge-driver  git merge driver of lessons.json (installed by artifacts_sync.py in the clone of the
             artifacts repository): joins the lessons of both sides by their key; an id taken on both
             sides by different lessons gets a new id on the incoming side.
  selftest   Runs stdlib regressions (normalisation).

Parallel features: every write holds lessons.json.lock and replaces the file atomically (file_lock.py),
so two runs that record lessons at the same time never erase each other.

Exit codes: 0 ok, 2 usage/validation error (e.g. grounding missing).
"""

import argparse
import datetime as _dt
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jarvis_paths as jp  # noqa: E402
import artifact_labels as al  # noqa: E402
import file_lock  # noqa: E402

# Forces UTF-8 output (the Windows console defaults to cp1252 and corrupts accents).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# Relative to the project directory in JARVIS_ARTIFACTS_DIR (the "root" the commands receive).
STORE_REL = "lessons.json"
RENDER_REL = "lessons.md"

SIGNALS = {
    "ac_gap": "Critério de aceite não coberto / falhou",
    "surviving_mutant": "Mutante do discrimination sensor sobreviveu (teste fraco)",
    "spec_precision_gap": "A spec não definiu um resultado preciso",
    "spec_deviation": "A implementação divergiu da spec/plan (SPEC_DEVIATION)",
    "gate_fail": "A verificação de gate no nível de build falhou",
    "review_finding": "O code review da feature (etapa Validation) achou apontamento Alto/Médio",
    "business_gap": "A validação de negócio (etapa Validation) achou item pedido não atendido ou parcial",
    "human_review": "Um revisor humano apontou na pull request o que a etapa Validation deixou passar",
}

DEFAULTS = {"promote_threshold": 2, "window_days": 45, "quarantine_threshold": 2}


def _now():
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_date(s):
    try:
        return _dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_dt.timezone.utc)
    except Exception:
        return _dt.datetime.now(_dt.timezone.utc)


def _store_path(root):
    return os.path.join(root, STORE_REL)


def _render_path(root):
    return os.path.join(root, RENDER_REL)


def _load(root):
    path = _store_path(root)
    if not os.path.exists(path):
        return {
            "schema": 1,
            "promote_threshold": DEFAULTS["promote_threshold"],
            "window_days": DEFAULTS["window_days"],
            "quarantine_threshold": DEFAULTS["quarantine_threshold"],
            "next_id": 1,
            "lessons": [],
        }
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    for k, v in DEFAULTS.items():
        data.setdefault(k, v)
    data.setdefault("schema", 1)
    data.setdefault("next_id", 1)
    data.setdefault("lessons", [])
    return data


def _save(root, data):
    os.makedirs(root, exist_ok=True)
    file_lock.atomic_write(_store_path(root), json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    _render(root, data)


LOCK_TIMEOUT_S = 120  # add --dedup and list --for wait for the JEV while holding the lock


def _locked(root):
    """Lock of lessons.json: one writer at a time across the parallel runs of the project."""
    return file_lock.locked(_store_path(root), timeout=LOCK_TIMEOUT_S)


def _norm(text):
    """Normalised deduplication key for the lesson text.

    - casefold + NFD, removes combining marks (so that Portuguese diacritics match their ASCII equivalents)
    - keeps characters for which str.isalnum() is true (any script) and whitespace
    - drops other punctuation, collapses whitespace

    Exact match after normalisation only - no semantic matching (a limit of using only the stdlib).
    Word the lessons in a concise and canonical way so that recurrences really merge.
    """
    t = unicodedata.normalize("NFD", text.casefold())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = "".join(c if (c.isalnum() or c.isspace()) else " " for c in t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _selftest_norm():
    """Regressions: Portuguese diacritics + distinct texts in a non-Latin script."""
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)

    a = _norm("Não use datas locais")
    b = _norm("Nao use datas locais")
    check(a == b == "nao use datas locais", f"PT diacritics: {a!r} vs {b!r}")

    jp1 = _norm("日本語の文です")
    jp2 = _norm("別の日本語文")
    check(jp1 != "", f"JP1 empty: {jp1!r}")
    check(jp2 != "", f"JP2 empty: {jp2!r}")
    check(jp1 != jp2, f"JP sentences collapsed: {jp1!r} == {jp2!r}")

    check(_norm("café") == _norm("cafe") == "cafe", f"cafe: {_norm('café')!r}")

    if failures:
        for f in failures:
            print(f"FAIL: {f}", file=sys.stderr)
        return 1
    print("selftest_norm: ok")
    return 0


def _key(signal, text):
    return signal + "::" + _norm(text)


def _auto_prune(data):
    """Drops candidates that never recurred within the window. Mutates data."""
    threshold = data["promote_threshold"]
    window = data["window_days"]
    now = _dt.datetime.now(_dt.timezone.utc)
    kept = []
    dropped = []
    for l in data["lessons"]:
        if l["status"] == "candidate" and l["recurrence"] < threshold:
            age_days = (now - _parse_date(l.get("last_seen", l.get("created", _now())))).days
            if age_days > window:
                dropped.append(l["id"])
                continue
        kept.append(l)
    data["lessons"] = kept
    return dropped


def _find(data, signal, text):
    k = _key(signal, text)
    for l in data["lessons"]:
        if l.get("key") == k:
            return l
    return None


# Fixed texts of the rendered lessons.md, in the two artifact structures (language pt* -> "pt"; the others -> "en").
RENDER_TEXT = {
    "pt": {
        "title": "# Lições - mantido automaticamente por scripts/lessons.py",
        "owner": "> Pertence à máquina. NÃO edite à mão. Alterações são sobrescritas na próxima escrita do `lessons.py`.",
        "canonical": "> O estado canônico fica em `lessons.json`, ao lado deste arquivo. Edite lições apenas via script.",
        "distinct": "features distintas",
        "scope": "escopo",
        "signal": "sinal",
        "recurrence": "recorrência",
        "harmful": "prejudicial",
        "evidence": "evidência",
        "others": "outras",
        "last_seen": "visto por último",
        "confirmed": "Confirmed (carregue estas em Specify/Plan)",
        "confirmed_note": "Corroboradas em múltiplas features. Seguras para aplicar como orientação.",
        "candidate": "Candidates (em observação - NÃO carregue como orientação ainda)",
        "candidate_note": "Vistas uma vez ou ainda não corroboradas. Rastreadas, não confiáveis.",
        "quarantined": "Quarantined (falharam ao serem aplicadas - ignore)",
        "quarantined_note": "Uma lição confirmada que recorreu junto com falha. Mantida para revisão pelo mantenedor.",
    },
    "en": {
        "title": "# Lessons - maintained automatically by scripts/lessons.py",
        "owner": "> Machine-owned. Do NOT edit by hand. Changes are overwritten on the next write of `lessons.py`.",
        "canonical": "> The canonical state is in `lessons.json`, next to this file. Edit lessons only through the script.",
        "distinct": "distinct features",
        "scope": "scope",
        "signal": "signal",
        "recurrence": "recurrence",
        "harmful": "harmful",
        "evidence": "evidence",
        "others": "more",
        "last_seen": "last seen",
        "confirmed": "Confirmed (load these in Specify/Plan)",
        "confirmed_note": "Corroborated in multiple features. Safe to apply as guidance.",
        "candidate": "Candidates (under observation - do NOT load as guidance yet)",
        "candidate_note": "Seen once or not corroborated yet. Tracked, not trusted.",
        "quarantined": "Quarantined (failed when applied - ignore)",
        "quarantined_note": "A confirmed lesson that recurred together with a failure. Kept for review by the maintainer.",
    },
}

# Artifact language in effect (resolved in main from the company); None = the artifact_labels default (English).
_render_language = [None]


def _render(root, data, language=None):
    lang = language if language is not None else _render_language[0]
    tx = RENDER_TEXT[al.structure_language(lang if lang is not None else al.DEFAULT_LANGUAGE)]
    lines = []
    lines.append(tx["title"])
    lines.append("")
    lines.append(tx["owner"])
    lines.append(tx["canonical"])
    lines.append(f"> promote_threshold={data['promote_threshold']} {tx['distinct']} · window_days={data['window_days']} · quarantine_threshold={data['quarantine_threshold']}")
    lines.append("")

    by_status = {"confirmed": [], "candidate": [], "quarantined": []}
    for l in data["lessons"]:
        by_status.get(l["status"], by_status["candidate"]).append(l)

    def block(title, items, note):
        out = [f"## {title}", ""]
        if note:
            out.append(note)
            out.append("")
        if not items:
            out.append("_none_")
            out.append("")
            return out
        for l in sorted(items, key=lambda x: x["id"]):
            scope = f" · {tx['scope']}: `{l['scope']}`" if l.get("scope") else ""
            out.append(f"### {l['id']} - {l['text']}")
            out.append(
                f"- {tx['signal']}: `{l['signal']}` · {tx['recurrence']}: {l['recurrence']} feature(s){scope} · {tx['harmful']}: {l.get('harmful', 0)}"
            )
            feats = ", ".join(l.get("features", [])) or "-"
            out.append(f"- features: {feats}")
            ev = l.get("evidence", [])
            if ev:
                out.append(f"- {tx['evidence']}: {ev[0]}" + (f" (+{len(ev) - 1} {tx['others']})" if len(ev) > 1 else ""))
            out.append(f"- {tx['last_seen']}: {l.get('last_seen', '-')}")
            out.append("")
        return out

    lines += block(tx["confirmed"], by_status["confirmed"], tx["confirmed_note"])
    lines += block(tx["candidate"], by_status["candidate"], tx["candidate_note"])
    lines += block(tx["quarantined"], by_status["quarantined"], tx["quarantined_note"])

    file_lock.atomic_write(_render_path(root), "\n".join(lines).rstrip() + "\n")


# ----------------------------- commands -----------------------------

def cmd_init(root, args):
    data = _load(root)
    _save(root, data)
    print(f"Lessons store initialised in {_store_path(root)} and {_render_path(root)}")
    return 0


def cmd_add(root, args):
    signal = args.signal
    source = (args.source or "").strip()
    text = (args.text or "").strip()
    feature = (args.feature or "").strip()

    # The grounding is enforced here, deterministically - not left to the prompt.
    if signal not in SIGNALS:
        print(f"ERROR: --signal must be one of {sorted(SIGNALS)}", file=sys.stderr)
        return 2
    if not feature:
        print("ERROR: --feature is required (the feature the signal came from).", file=sys.stderr)
        return 2
    if not source:
        print("ERROR: --source is required (file:line / acceptance criterion id / mutant id / SPEC_DEVIATION ref.).", file=sys.stderr)
        print("       A lesson without grounding in validation.md is an opinion, not a lesson. Refused.", file=sys.stderr)
        return 2
    if len(text) < 12:
        print("ERROR: --text too short. State the actionable lesson in one concise sentence.", file=sys.stderr)
        return 2

    data = _load(root)
    _auto_prune(data)
    existing = _find(data, signal, text)
    now = _now()

    merged_by_jev = None
    if not existing and getattr(args, "dedup", False):
        existing, merged_by_jev = _dedup_by_jev(data, signal, text, args)

    if existing:
        if feature not in existing["features"]:
            existing["features"].append(feature)
        existing["recurrence"] = len(existing["features"])
        existing["last_seen"] = now
        ev = source if not args.scope else f"{source} ({args.scope})"
        if ev not in existing["evidence"]:
            existing["evidence"].append(ev)
        if merged_by_jev:
            existing.setdefault("aliases", [])
            if text not in existing["aliases"] and text != existing["text"]:
                existing["aliases"].append(text)
        promoted = False
        if existing["status"] == "candidate" and existing["recurrence"] >= data["promote_threshold"]:
            existing["status"] = "confirmed"
            promoted = True
        _save(root, data)
        msg = f"UPDATED {existing['id']} (recurrence={existing['recurrence']}, status={existing['status']})"
        if merged_by_jev:
            msg = f"MERGED {existing['id']} by the JEV ({merged_by_jev}) - recurrence={existing['recurrence']}, status={existing['status']}"
        if promoted:
            msg += " - PROMOTED to confirmed"
        print(msg)
    else:
        lid = f"L-{data['next_id']:03d}"
        data["next_id"] += 1
        data["lessons"].append(
            {
                "id": lid,
                "key": _key(signal, text),
                "text": text,
                "signal": signal,
                "scope": (args.scope or "").strip(),
                "status": "candidate",
                "features": [feature],
                "recurrence": 1,
                "harmful": 0,
                "evidence": [source if not args.scope else f"{source} ({args.scope})"],
                "created": now,
                "last_seen": now,
            }
        )
        _save(root, data)
        print(f"ADDED {lid} (status=candidate, recurrence=1)")
    return 0


def _dedup_by_jev(data, signal, text, args):
    """Existing lesson that says the same (according to the JEV), or (None, None). Never fails: unavailable = new lesson."""
    import jev
    import jev_decide
    pool = [l for l in data["lessons"] if l["status"] != "quarantined"]
    same_signal = [l for l in pool if l["signal"] == signal]
    cands = [{"id": l["id"], "text": l["text"]} for l in (same_signal or pool)]
    if not cands:
        return None, None
    try:
        cfg = jev.resolve(getattr(args, "company", None), False)
        picked, conf, top = jev_decide.lesson_dedup(cfg, text, cands)
    except jev.JevUnavailable as e:
        print(f"jev unavailable ({e}) - lesson recorded without semantic deduplication")
        return None, None
    t = jev_decide.thresholds_for("lesson-dedup", cfg)
    action = jev.action_for(conf, t, cfg["shadow"])
    jev.record_calls(args, cfg, "lesson-dedup", action, confidence=round(conf, 3), answer=picked or "none")
    if picked and action == "act":
        target = next((l for l in data["lessons"] if l["id"] == picked), None)
        if target:
            return target, f"same as {picked}, confidence {conf:.2f}"
    if picked and action in ("hint", "shadow"):
        print(f"jev{' (shadow)' if action == 'shadow' else ''}: may be the same lesson as {picked} (confidence {conf:.2f}) - recorded as new; check it and merge by hand if that is the case")
    return None, None


def cmd_penalize(root, args):
    data = _load(root)
    target = None
    for l in data["lessons"]:
        if l["id"].lower() == args.id.lower():
            target = l
            break
    if not target:
        print(f"ERROR: no lesson with id {args.id}", file=sys.stderr)
        return 2
    target["harmful"] = target.get("harmful", 0) + 1
    target["last_seen"] = _now()
    if target["harmful"] >= data["quarantine_threshold"]:
        target["status"] = "quarantined"
    _save(root, data)
    print(f"PENALIZED {target['id']} (harmful={target['harmful']}, status={target['status']})")
    return 0


def cmd_list(root, args):
    try:
        with _locked(root):
            data = _load(root)
            if _auto_prune(data):
                _save(root, data)
    except file_lock.LockTimeout:
        data = _load(root)  # another run is writing: list what is there, the prune runs on the next write
        _auto_prune(data)
    want = args.status
    q = (args.query or "").lower().strip()
    scope = (args.scope or "").lower().strip()
    rows = []
    for l in data["lessons"]:
        if want != "all" and l["status"] != want:
            continue
        if q and q not in l["text"].lower():
            continue
        if scope and scope not in (l.get("scope", "").lower()):
            continue
        rows.append(l)
    if not rows:
        print(f"(no {want} lesson" + (f" matching '{q or scope}'" if (q or scope) else "") + ")")
        return 0
    relevance = {}
    note = None
    feature_text = (getattr(args, "for_feature", None) or "").strip()
    if feature_text:
        import jev
        import jev_decide
        try:
            cfg = jev.resolve(getattr(args, "company", None), False)
            relevance = jev_decide.lesson_relevance(cfg, feature_text, [{"id": l["id"], "text": l["text"]} for l in rows])
            minimum = jev_decide.thresholds_for("lesson-relevance", cfg)["act"]
            if cfg["shadow"]:
                note = f"jev (shadow): relevance recorded, no lesson omitted (threshold {minimum:.2f})"
            else:
                before = len(rows)
                rows = [l for l in rows if relevance.get(l["id"], 1.0) >= minimum]
                dropped = before - len(rows)
                note = f"jev: {dropped} of {before} lesson(s) omitted for low relevance to the feature (threshold {minimum:.2f}); run without --for to see all of them"
            jev.record_calls(args, cfg, "lesson-relevance", "shadow" if cfg["shadow"] else "act", answer=f"{len(rows)} mantidas")
        except jev.JevUnavailable as e:
            note = f"jev unavailable ({e}) - all lessons listed"
    for l in sorted(rows, key=lambda x: x["id"]):
        sc = f" [scope:{l['scope']}]" if l.get("scope") else ""
        rel = f" [relevance {relevance[l['id']]:.2f}]" if l["id"] in relevance else ""
        print(f"{l['id']} ({l['status']}, x{l['recurrence']}){sc}{rel}: {l['text']}")
    if note:
        print(note)
    if feature_text and not rows:
        print("(no lesson relevant to this feature)")
    return 0


def cmd_prune(root, args):
    data = _load(root)
    dropped = _auto_prune(data)
    _save(root, data)
    print(f"{len(dropped)} stale candidate(s) pruned: {', '.join(dropped) if dropped else '-'}")
    return 0


def cmd_status(root, args):
    data = _load(root)
    counts = {"confirmed": 0, "candidate": 0, "quarantined": 0}
    for l in data["lessons"]:
        counts[l["status"]] = counts.get(l["status"], 0) + 1
    total = len(data["lessons"])
    print(f"lessons: {total} total | confirmed={counts['confirmed']} candidate={counts['candidate']} quarantined={counts['quarantined']}")
    return 0


_STATUS_RANK = {"candidate": 0, "confirmed": 1, "quarantined": 2}


def _id_number(lid):
    m = re.match(r"L-(\d+)$", str(lid or ""))
    return int(m.group(1)) if m else 0


def merge_stores(ours, theirs):
    """lessons.json of both sides joined by the lesson key: features and evidence united, recurrence recounted,
    the stronger status kept (quarantined > confirmed > candidate); a lesson only on the incoming side whose id is
    already taken gets the next free id. Returns (data, [(old id, new id)])."""
    data = dict(ours)
    lessons = [dict(l) for l in ours.get("lessons", [])]
    by_key = {l.get("key"): l for l in lessons}
    taken = {l["id"] for l in lessons}
    top = max([_id_number(l["id"]) for l in lessons] + [ours.get("next_id", 1) - 1, theirs.get("next_id", 1) - 1, 0])
    incoming = [l for l in theirs.get("lessons", []) if l.get("key") not in by_key]
    top = max([top] + [_id_number(l["id"]) for l in incoming])
    renumbered = []
    for other in theirs.get("lessons", []):
        mine = by_key.get(other.get("key"))
        if mine is None:
            new = dict(other)
            if new["id"] in taken:
                top += 1
                renumbered.append((new["id"], f"L-{top:03d}"))
                new["id"] = f"L-{top:03d}"
            taken.add(new["id"])
            by_key[new.get("key")] = new
            lessons.append(new)
            continue
        for field in ("features", "evidence", "aliases"):
            merged = list(mine.get(field, []))
            merged += [x for x in other.get(field, []) if x not in merged]
            if merged:
                mine[field] = merged
        mine["recurrence"] = len(mine.get("features", []))
        mine["harmful"] = max(mine.get("harmful", 0), other.get("harmful", 0))
        mine["last_seen"] = max(mine.get("last_seen", ""), other.get("last_seen", ""))
        if _STATUS_RANK.get(other.get("status"), 0) > _STATUS_RANK.get(mine.get("status"), 0):
            mine["status"] = other["status"]
    threshold = data.get("promote_threshold", DEFAULTS["promote_threshold"])
    for l in lessons:
        if l.get("status") == "candidate" and l.get("recurrence", 0) >= threshold:
            l["status"] = "confirmed"
    data["lessons"] = sorted(lessons, key=lambda l: _id_number(l["id"]))
    data["next_id"] = top + 1
    return data, renumbered


def cmd_merge_driver(args):
    def load(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"lessons": [], "next_id": 1}
    data, renumbered = merge_stores(load(args.ours), load(args.theirs))
    file_lock.atomic_write(args.ours, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    for old, new in renumbered:
        print(f"lessons.json: {old} of the other side renumbered to {new}", file=sys.stderr)
    return 0


def _add_common(sp):
    """--root/--project/--base also AFTER the subcommand (e.g. lessons.py list --root X).

    default=SUPPRESS so as not to overwrite the value already read by the main parser
    when the option comes before the subcommand.
    """
    sp.add_argument("--root", default=argparse.SUPPRESS, help="Directory of the project repository")
    sp.add_argument("--project", default=argparse.SUPPRESS, help="Project name")
    sp.add_argument("--group", default=argparse.SUPPRESS, help="Grouping subdirectory (company)")
    sp.add_argument("--company", default=argparse.SUPPRESS, help="Id of the company chosen in the first step of the flow")
    sp.add_argument("--base", default=argparse.SUPPRESS, help="Base directory of the artifacts")


def main(argv=None):
    p = argparse.ArgumentParser(prog="lessons.py", description="Deterministic control of lessons for the jarvis.")
    jp.add_arguments(p)
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("init", help="Creates the empty store + the rendered file")
    _add_common(sp)
    sp.set_defaults(fn=cmd_init)

    sp = sub.add_parser("add", help="Records a grounded lesson")
    sp.add_argument("--feature", required=True)
    sp.add_argument("--signal", required=True, choices=sorted(SIGNALS))
    sp.add_argument("--source", required=True, help="file:line / acceptance criterion id / mutant id / SPEC_DEVIATION ref.")
    sp.add_argument("--text", required=True, help="One concise, actionable sentence")
    sp.add_argument("--scope", default="", help="Optional: path/layer/tag to filter on retrieval")
    sp.add_argument("--dedup", action="store_true", help="Asks the JEV (company of --company) whether an existing lesson says the same; high confidence = merges")
    _add_common(sp)
    sp.set_defaults(fn=cmd_add)

    sp = sub.add_parser("penalize", help="Marks a confirmed lesson as having failed when applied")
    sp.add_argument("--id", required=True)
    _add_common(sp)
    sp.set_defaults(fn=cmd_penalize)

    sp = sub.add_parser("list", help="Prints the lessons to be loaded")
    sp.add_argument("--status", default="confirmed", choices=["confirmed", "candidate", "quarantined", "all"])
    sp.add_argument("--query", default="", help="Substring filter on the lesson text")
    sp.add_argument("--scope", default="", help="Substring filter on the scope")
    sp.add_argument("--for", dest="for_feature", default="", help="Feature summary: keeps only the lessons the JEV considers relevant")
    _add_common(sp)
    sp.set_defaults(fn=cmd_list)

    sp = sub.add_parser("prune", help="Drops stale candidates that were not corroborated")
    _add_common(sp)
    sp.set_defaults(fn=cmd_prune)

    sp = sub.add_parser("status", help="Prints counts")
    _add_common(sp)
    sp.set_defaults(fn=cmd_status)

    sp = sub.add_parser("selftest", help="Runs stdlib regressions (normalisation)")
    sp.set_defaults(fn=lambda root, args: _selftest_norm())

    sp = sub.add_parser("merge-driver", help="git merge driver of lessons.json (<ancestor> <ours> <theirs>)")
    sp.add_argument("ancestor")
    sp.add_argument("ours")
    sp.add_argument("theirs")

    args = p.parse_args(argv)
    if args.cmd == "selftest":
        return args.fn(None, args)
    if args.cmd == "merge-driver":
        return cmd_merge_driver(args)
    root = jp.from_args(args, "lessons").project_dir
    # The rendered lessons.md follows the artifact language (the company's, else the config root's, else English).
    _render_language[0] = jp.resolve_language(getattr(args, "company", None), None)
    if args.cmd in ("init", "add", "penalize", "prune"):
        try:
            with _locked(root):
                return args.fn(root, args)
        except file_lock.LockTimeout as e:
            print(f"ERROR: {e} - try again", file=sys.stderr)
            return 2
    return args.fn(root, args)


if __name__ == "__main__":
    raise SystemExit(main())
