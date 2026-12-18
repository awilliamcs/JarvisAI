#!/usr/bin/env python3
"""
tests_inventory.py - Which tests that existed at the base of the branch are gone or skipped now.

The gate's count rule (run_gate.py) does not see a test that stopped running while the count stays the
same: a test marked as skipped is still counted, and a deleted test replaced by a trivial one keeps the
total. This module compares the tests BY NAME, statically (git + the text of the test files; nothing is
run at the base):

  1. Base: the merge-base of HEAD with the default branch of the remote (`refs/remotes/<remote>/HEAD`),
     else origin/main, origin/master, main, master - never the branch that is checked out. `base_ref`
     forces another ref. Without a base, nothing is compared (`reason` says why).
  2. Files: the test files (code_graph.is_test) changed between the base and the working tree
     (`git diff --name-status -M <base>`: committed, staged and unstaged), plus the untracked ones, which
     only serve as the destination of a moved test.
  3. Names: extracted from the text of each file at the base (`git show <base>:<path>`) and now.
       Python       `def test_*` (qualified by the class)
       TS/JS        `it` / `test` / `specify` titles (qualified by the `describe` blocks)
       Go           `func Test*` / `Fuzz*` / `Example*` and the `t.Run("...")` subtests
       C#/Java/Kt   methods under [Fact] [Theory] [Test] [TestCase] [TestMethod] / @Test @ParameterizedTest ...
  4. A test counts as RUNNING when it has no skip marker (decorator, attribute, `.skip`, `xit`, a
     `.only` elsewhere in the file, `t.Skip(` in the body...). Per file and name, the number of running
     tests now is compared with the base:
       gone     the name had more occurrences at the base than now (deleted, renamed, commented out)
       skipped  the name is still there, but fewer of them run
     A test that moved to another changed (or new) test file is not gone.

What it does not see (the mutation sensor and the skipped count of the gate cover part of it): an
assertion emptied inside a test that still runs, a case removed from a parametrized list, a skip decided
by a computed condition with no marker in the code, languages outside the list above (`uncovered`).

Usage (the gate calls `compare`; the command line is for inspection):
  python3 <jarvis-root>/scripts/tests_inventory.py [--root DIR] [--base-ref REF] [--json]

Exit codes: 0 nothing gone or skipped (or no base), 1 something gone or skipped.
"""

import argparse
import json
import os
import posixpath
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import code_graph  # noqa: E402 (is_test and the language by extension)

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

SEP = "::"  # <path>::<test name>
MAX_BYTES = 1_500_000
FALLBACK_REFS = ("origin/main", "origin/master", "main", "master")
# Test files of a language this module cannot read: reported as `uncovered`, never compared.
OTHER_CODE_EXTS = {".rs", ".rb", ".php", ".swift", ".dart", ".scala", ".ex", ".exs", ".c", ".cc", ".cpp", ".h", ".hpp",
                   ".m", ".lua", ".groovy", ".clj", ".erl", ".hs", ".r", ".sh", ".ps1"}
OTHER_TEST_RE = re.compile(r"(^|/)(tests?|specs?|__tests__)/|[_.-](test|spec)s?\.\w+$|(^|/)test_[^/]*$", re.IGNORECASE)

# ---- Python
PY_DEF_RE = re.compile(r"^(\s*)(?:async\s+)?(def|class)\s+(\w+)")
PY_DECORATOR_SKIP_RE = re.compile(r"\b(skip\w*|xfail|expectedFailure)\b")
PY_BODY_SKIP_RE = re.compile(r"\b(?:pytest\.(?:skip|xfail)|self\.skipTest)\s*\(|\braise\s+(?:\w+\.)?SkipTest\b")
PY_MODULE_SKIP_RE = re.compile(r"^(?:pytestmark\s*=.*\b(?:skip\w*|xfail)\b|pytest\.skip\s*\()")

# ---- TS / JS
JS_MASK_RE = re.compile(r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`""", re.S)
JS_CALL_RE = re.compile(r"(?<![\w.$])(describe|context|suite|it|test|specify|xit|xtest|xspecify|xdescribe|xcontext|"
                        r"fit|fdescribe|fcontext)((?:\.\w+)*)\s*(?=[(`])")
JS_GROUPS = {"describe", "context", "suite", "xdescribe", "xcontext", "fdescribe", "fcontext"}
JS_ONLY = {"fit", "fdescribe", "fcontext"}
JS_SKIP_MODS = {"skip", "todo", "skipIf", "runIf", "fails", "failing", "fixme"}
# test.step(...), test.use(...), test.beforeEach(...) and the like are not tests
JS_MODS = JS_SKIP_MODS | {"only", "each", "for", "concurrent", "sequential", "serial", "parallel", "describe"}
JS_BODY_SKIP_RE = re.compile(r"\b(?:this|ctx|context|t|test|it)\.(?:skip|fixme)\s*\(")

# ---- Go
GO_FUNC_RE = re.compile(r"^func\s+((?:Test|Fuzz|Example)\w*)\s*\(")
GO_RUN_RE = re.compile(r"\.Run\(\s*\"((?:\\.|[^\"\\])*)\"")
GO_SKIP_RE = re.compile(r"\.Skip(?:f|Now)?\s*\(")

# ---- C# / Java / Kotlin
C_TEST_MARK_RE = re.compile(r"\[\s*(?:\w+\.)*(?:Fact|Theory|Test|TestCase|TestCaseSource|TestMethod|DataTestMethod|"
                            r"SkippableFact|SkippableTheory)\b|@(?:Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate)\b")
C_SKIP_MARK_RE = re.compile(r"\bSkip\s*=|\[\s*(?:\w+\.)*(?:Ignore|Explicit)\b|@(?:Disabled\w*|Ignore)\b")
C_BODY_SKIP_RE = re.compile(r"\bAssert\.(?:Ignore|Inconclusive)\s*\(|\bSkip\.(?:If|IfNot)\s*\(|\bthrow\s+new\s+Skip\w*Exception\b")
C_ANNOTATION_RE = re.compile(r"^(?:\[[^\]]*\]\s*)+|^(?:@\w[\w.]*(?:\([^)]*\))?\s*)+")
C_CLASS_RE = re.compile(r"\b(?:class|object|record|struct|interface)\s+(\w+)")
C_METHOD_RE = re.compile(r"([A-Za-z_]\w*)\s*(?:<[^<>()]*>)?\s*\(")
KT_FUN_RE = re.compile(r"\bfun\s+(?:<[^>]+>\s*)?(?:`([^`]+)`|(\w+))\s*\(")
C_KEYWORDS = {"if", "for", "foreach", "while", "switch", "catch", "using", "lock", "return", "new", "when", "typeof",
              "nameof", "sizeof", "throw", "await", "fixed", "checked", "unchecked", "default", "synchronized", "try"}


# --------------------------------------------------------------------------- git

def _git(root, *args, text=True):
    try:
        p = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "replace") if text else p.stdout


def resolve_base(top, base_ref=None):
    """(sha of the base, ref it came from, reason when there is none)."""
    if not _git(top, "rev-parse", "--verify", "--quiet", "HEAD"):
        return None, None, "the repository has no commit yet"
    if base_ref:
        sha = _git(top, "merge-base", "HEAD", base_ref)
        if not sha:
            return None, base_ref, f"--base-ref '{base_ref}' is not a ref of this repository (or has no common history with HEAD)"
        return sha.strip(), base_ref, None
    current = (_git(top, "symbolic-ref", "--short", "-q", "HEAD") or "").strip()
    candidates = []
    for remote in (_git(top, "remote") or "").split():
        ref = (_git(top, "symbolic-ref", "--short", "-q", f"refs/remotes/{remote}/HEAD") or "").strip()
        if ref:
            candidates.append(ref)
    candidates += [r for r in FALLBACK_REFS if r not in candidates]
    for ref in candidates:
        if ref == current:
            continue  # the checked out branch cannot be its own base
        sha = _git(top, "merge-base", "HEAD", ref)
        if sha:
            return sha.strip(), ref, None
    return None, None, ("no base branch to compare with (no default branch on the remote, and no main/master other "
                        "than the branch checked out) - pass --base-ref <ref>")


def _changed(top, base):
    """[(status, path at the base or None, path now or None)] between the base and the working tree."""
    out = _git(top, "diff", "--name-status", "-M", "-z", base)
    if out is None:
        return None
    parts = [p for p in out.split("\0")]
    rows, i = [], 0
    while i < len(parts) and parts[i]:
        status = parts[i][0]
        if status in ("R", "C") and i + 2 < len(parts):
            old, new = parts[i + 1], parts[i + 2]
            rows.append(("A", None, new) if status == "C" else ("R", old, new))
            i += 3
        elif i + 1 < len(parts):
            path = parts[i + 1]
            rows.append((status, None if status == "A" else path, None if status == "D" else path))
            i += 2
        else:
            break
    return rows


def _read_now(top, path):
    try:
        full = os.path.join(top, path)
        if os.path.getsize(full) > MAX_BYTES:
            return None
        with open(full, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _read_base(top, base, path):
    data = _git(top, "show", f"{base}:{path}", text=False)
    if data is None or len(data) > MAX_BYTES:
        return None
    return data.decode("utf-8", "replace")


# --------------------------------------------------------------------------- extraction

def _add(found, name, skipped):
    """found[name] = [occurrences, how many of them are skipped]."""
    entry = found.setdefault(name, [0, 0])
    entry[0] += 1
    entry[1] += 1 if skipped else 0


def extract_py(text):
    found = {}
    lines = text.splitlines()
    module_skip = any(PY_MODULE_SKIP_RE.match(ln) for ln in lines)
    classes = []  # [(indent, name, skipped)]
    decorators = []
    i = 0
    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if stripped.startswith("@"):
            decorators.append(stripped)
            i += 1
            continue
        m = PY_DEF_RE.match(raw)
        if not m:
            if decorators and (raw[:1].isspace() or stripped[:1] in ")]},"):
                i += 1  # continuation of a decorator spread over several lines
                continue
            decorators = []
            i += 1
            continue
        indent, kind, name = len(m.group(1).expandtabs(4)), m.group(2), m.group(3)
        marked = any(PY_DECORATOR_SKIP_RE.search(d) for d in decorators)
        decorators = []
        while classes and classes[-1][0] >= indent:
            classes.pop()
        if kind == "class":
            classes.append((indent, name, marked or any(c[2] for c in classes)))
            i += 1
            continue
        end = i + 1
        while end < len(lines):
            nxt = lines[end]
            if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= len(m.group(1)) and not nxt.lstrip().startswith(("#", ")")):
                break
            end += 1
        if name.startswith("test"):
            body = "\n".join(ln.split("#", 1)[0] for ln in lines[i + 1:end])
            skipped = module_skip or marked or any(c[2] for c in classes) or bool(PY_BODY_SKIP_RE.search(body))
            _add(found, ".".join([c[1] for c in classes] + [name]), skipped)
            i = end  # nested helpers are not tests
            continue
        i += 1
    return found


def _js_mask(text):
    """(text with comments and string contents blanked - same offsets -, {start of a string: its content})."""
    out, strings, last = [], {}, 0
    for m in JS_MASK_RE.finditer(text):
        tok = m.group(0)
        out.append(text[last:m.start()])
        if tok[0] == "/":
            out.append(re.sub(r"[^\n]", " ", tok))
        else:
            strings[m.start()] = tok[1:-1]
            out.append(tok[0] + re.sub(r"[^\n]", " ", tok[1:-1]) + tok[-1])
        last = m.end()
    out.append(text[last:])
    return "".join(out), strings


def _js_pairs(masked):
    """{index of an opening bracket: index of the one that closes it}, in one pass."""
    pairs, stack = {}, []
    for m in re.finditer(r"[()\[\]{}]", masked):
        if m.group(0) in "([{":
            stack.append(m.start())
        elif stack:
            pairs[stack.pop()] = m.start()
    return pairs


def _js_skip_ws(masked, i):
    while i < len(masked) and masked[i].isspace():
        i += 1
    return i


def extract_ts(text):
    masked, strings = _js_mask(text)
    pairs = _js_pairs(masked)
    calls = []  # (position, end of the call, is a group, title, skipped, only)
    for m in JS_CALL_RE.finditer(masked):
        word, mods = m.group(1), [x for x in m.group(2).split(".") if x]
        if any(x not in JS_MODS for x in mods):
            continue
        i = m.end()
        # curried forms: it.each(table)('title', ...), it.each`table`('title', ...), it.skipIf(cond)('title', ...)
        if masked[i] == "`":
            end = masked.find("`", i + 1)
            if end < 0:
                continue
            i = _js_skip_ws(masked, end + 1)
        elif masked[i] == "(":
            close = pairs.get(i, -1)
            after = _js_skip_ws(masked, close + 1) if close >= 0 else len(masked)
            if after < len(masked) and masked[after] == "(":
                i = after
        if i >= len(masked) or masked[i] != "(":
            continue
        q = _js_skip_ws(masked, i + 1)
        if q not in strings:
            continue  # title that is not a literal: not comparable
        close = pairs.get(i, len(masked) - 1)
        group = word in JS_GROUPS or "describe" in mods
        skipped = word[0] == "x" or any(x in JS_SKIP_MODS for x in mods)
        if not group and not skipped and JS_BODY_SKIP_RE.search(masked, i, close):
            skipped = True
        only = word in JS_ONLY or "only" in mods
        calls.append((m.start(), close, group, " ".join(strings[q].split()), skipped, only))
    any_only = any(c[5] for c in calls)
    found, stack = {}, []  # stack: [(end, title, skipped, only)]
    for pos, close, group, title, skipped, only in calls:
        while stack and stack[-1][0] < pos:
            stack.pop()
        skipped = skipped or any(s[2] for s in stack)
        only = only or any(s[3] for s in stack)
        if group:
            stack.append((close, title, skipped, only))
            continue
        # with a `.only` in the file, the runner executes just those: everything else stopped running
        _add(found, " > ".join([s[1] for s in stack] + [title]), skipped or (any_only and not only))
    return found


def extract_go(text):
    found = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = GO_FUNC_RE.match(lines[i])
        if not m:
            i += 1
            continue
        end = i + 1
        while end < len(lines) and not lines[end].startswith("}"):
            end += 1
        body = "\n".join(ln.split("//", 1)[0] for ln in lines[i + 1:end])
        skipped = bool(GO_SKIP_RE.search(body))
        _add(found, m.group(1), skipped)
        for sub in GO_RUN_RE.findall(body):
            _add(found, f"{m.group(1)}/{sub}", skipped)
        i = end
    return found


def extract_c(text):
    found = {}
    cls, cls_skipped = None, False
    pending = []  # annotation / attribute lines waiting for their declaration
    current = None  # name of the test whose body is being read
    in_block_comment = False
    open_parens = 0  # > 0 while inside the arguments of an annotation spread over several lines
    for raw in text.splitlines():
        line = raw.strip()
        if open_parens > 0:
            open_parens += line.count("(") - line.count(")")
            continue
        if in_block_comment:
            in_block_comment = "*/" not in line
            continue
        if not line or line.startswith("//") or line.startswith("*"):
            continue
        if line.startswith("/*"):
            in_block_comment = "*/" not in line
            continue
        line = line.split("//", 1)[0].rstrip()
        m = C_ANNOTATION_RE.match(line)
        if m:
            pending.append(m.group(0))
            current = None
            line = line[m.end():].strip()
            if line.startswith("("):
                open_parens = line.count("(") - line.count(")")
                if open_parens > 0:
                    continue
                line = ""
            if not line:
                continue
        marks = " ".join(pending)
        cm = C_CLASS_RE.search(line)
        if cm and "(" not in line.split(cm.group(0), 1)[0]:
            cls, cls_skipped = cm.group(1), bool(C_SKIP_MARK_RE.search(marks))
            pending, current = [], None
            continue
        if pending:
            if C_TEST_MARK_RE.search(marks):
                km = KT_FUN_RE.search(line)
                name = (km.group(1) or km.group(2)) if km else None
                if not name:
                    name = next((n for n in C_METHOD_RE.findall(line) if n not in C_KEYWORDS), None)
                if name:
                    full = f"{cls}.{name}" if cls else name
                    _add(found, full, cls_skipped or bool(C_SKIP_MARK_RE.search(marks)))
                    current = full
            pending = []
            continue
        if current and C_BODY_SKIP_RE.search(line) and found[current][1] < found[current][0]:
            found[current][1] += 1
    return found


EXTRACTORS = {"py": extract_py, "ts": extract_ts, "go": extract_go, "c": extract_c}


def extract(path, text):
    """{test name: [occurrences, skipped]} of a test file; {} when the language is not covered."""
    lang = code_graph.LANG_BY_EXT.get(os.path.splitext(path)[1].lower())
    fn = EXTRACTORS.get(lang)
    if not fn or not text:
        return {}
    try:
        return fn(text)
    except Exception:  # noqa: BLE001 - a file the reader cannot follow is not compared, never a crash of the gate
        return {}


def _running(entry):
    return entry[0] - entry[1]


# --------------------------------------------------------------------------- comparison

def compare(root, base_ref=None):
    """Tests of the base that are gone or skipped now.

    {"base", "base_ref", "reason", "files", "gone": ["path::name"], "skipped": [...], "uncovered": [paths]}
    `base` None = nothing compared (`reason` says why).
    """
    res = {"base": None, "base_ref": None, "reason": None, "files": 0, "gone": [], "skipped": [], "uncovered": []}
    top = (_git(root, "rev-parse", "--show-toplevel") or "").strip()
    if not top:
        res["reason"] = "not a git repository"
        return res
    base, ref, reason = resolve_base(top, base_ref)
    res["base_ref"] = ref
    if not base:
        res["reason"] = reason
        return res
    rows = _changed(top, base)
    if rows is None:
        res["reason"] = "git diff against the base failed"
        return res
    res["base"] = base[:12]

    gone, surplus = [], {}  # surplus: {name: running tests that appeared in some file}
    for status, old, new in rows:
        old_n, new_n = code_graph.norm(old) if old else None, code_graph.norm(new) if new else None
        ref_path = old_n or new_n
        ext = posixpath.splitext(ref_path)[1].lower()
        if ext in OTHER_CODE_EXTS and OTHER_TEST_RE.search(ref_path) and old_n:
            res["uncovered"].append(ref_path)
            continue
        was_test = bool(old_n) and code_graph.is_test(old_n)
        is_test = bool(new_n) and code_graph.is_test(new_n)
        if not was_test and not is_test:
            continue
        before = extract(old_n, _read_base(top, base, old)) if was_test else {}
        after = extract(new_n, _read_now(top, new)) if new_n and (is_test or was_test) else {}
        if before or after:
            res["files"] += 1
        for name, entry in before.items():
            now = after.get(name, [0, 0])
            drop = _running(entry) - _running(now)  # how many stopped running
            if drop <= 0:
                continue
            removed = min(drop, max(entry[0] - now[0], 0))
            gone += [(old_n, name)] * removed
            if drop > removed:
                res["skipped"].append(f"{new_n or old_n}{SEP}{name}")
        for name, entry in after.items():
            extra = _running(entry) - _running(before.get(name, [0, 0]))
            if extra > 0:
                surplus[name] = surplus.get(name, 0) + extra
    # untracked test files: a test may have moved there
    others = _git(top, "ls-files", "--others", "--exclude-standard", "-z") or ""
    for path in (code_graph.norm(p) for p in others.split("\0") if p):
        if code_graph.is_test(path):
            for name, entry in extract(path, _read_now(top, path)).items():
                if _running(entry) > 0:
                    surplus[name] = surplus.get(name, 0) + _running(entry)
    for path, name in gone:
        if surplus.get(name, 0) > 0:
            surplus[name] -= 1  # moved to another test file, and still running there
            continue
        res["gone"].append(f"{path}{SEP}{name}")
    for key in ("gone", "skipped", "uncovered"):
        res[key] = sorted(set(res[key]))
    return res


def main(argv=None):
    p = argparse.ArgumentParser(prog="tests_inventory.py", description="Tests of the base of the branch that are gone or skipped now.")
    p.add_argument("--root", default=".", help="repository (default: current directory)")
    p.add_argument("--base-ref", default=None, metavar="REF", help="ref to compare with (default: the remote's default branch)")
    p.add_argument("--json", action="store_true", help="prints the result as JSON")
    args = p.parse_args(argv)
    res = compare(os.path.abspath(args.root), args.base_ref)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif not res["base"]:
        print(f"tests_inventory: nothing compared - {res['reason']}")
    else:
        print(f"tests_inventory: base {res['base']} ({res['base_ref']}), {res['files']} test file(s) changed")
        for label, key in (("GONE", "gone"), ("SKIP", "skipped"), ("WARN  not covered (language)", "uncovered")):
            for item in res[key]:
                print(f"  {label}  {item}")
    return 1 if res["gone"] or res["skipped"] else 0


if __name__ == "__main__":
    sys.exit(main())
