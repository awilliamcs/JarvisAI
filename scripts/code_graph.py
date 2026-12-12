#!/usr/bin/env python3
"""code_graph.py - code graph of the project, queried by command (never loaded whole into the context).

What it is for: the jarvis-dev phases spent ~38% of the content they read navigating code (cat/sed/grep/Read of
a whole file, the same file reread by several agents). This script keeps an index of the repository -
files, symbols with signature and line range, resolved imports, tests, routes - and answers
specific questions in a few lines.

Usage (always with --root <repository>; --company <id> puts the index in <artifacts>/Constitution/.code-graph.json):

  code_graph.py build                         (re)indexes and shows the summary
  code_graph.py outline <file>...             symbols of the file, with signature and lines (instead of reading the file)
  code_graph.py symbol <Name> [--file f]      where the symbol is defined and its body (instead of a blind cat/sed)
  code_graph.py usages <Name>                 who uses/calls the symbol (by name)
  code_graph.py impact <file>... | --range A..B     who depends on the files (imports, transitive) and the tests
  code_graph.py tests-for <file>... | --range A..B  tests reached by the files
  code_graph.py search <term>...              files and symbols whose name matches the terms (card, request)
  code_graph.py slice --where "<a, b>" | <feature> --task T3   context of a task for the worker's payload
  code_graph.py callers --range A..B          exported symbols changed in the range and who uses them outside it
  code_graph.py features <file>...            previous features (Refs:/tasks.md) that touched the files
  code_graph.py structure [--md | --hash]     folders, dependencies between them, most used files, routes
  code_graph.py check <architecture.md>       cited paths that do not exist and folders outside the document

The Portuguese names are still accepted as aliases: simbolo, usos, impacto, testes-de, buscar, recorte, chamadores,
estrutura, conferir; --arquivo, --corpo, --sem-corpo, --linhas, --nivel.

Languages: Go, TypeScript/JavaScript (ts, tsx, js, jsx, vue) and Python with symbols and imports; C#, Java and Kotlin
with approximate symbols. Other extensions stay outside the index (use rg/grep).

The index updates itself on every query (only the files that changed: size + mtime) - `--no-update` uses what
is stored and warns when it is stale.

DOUBT RULE (every answer carries the validity and the confidence):
  - confidence `exact`   : definitions, line ranges and imports - they come from the file itself.
  - confidence `by name` : uses/callers - they match by name within the reach of the imports; there may be extras or misses.
  - the graph LOCATES; it is never evidence. Reread the real code before editing a snippet, before citing
    `file:line` as evidence, when the answer is `by name` or `stale`, when the query comes back
    empty (absence from the graph does not prove absence from the code) and when the graph contradicts the Constitution.

Stdlib only. Exits with 0 when it answers (even empty), 2 on a usage error.
"""
import argparse
import ast
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
import unicodedata
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import jarvis_paths as jp  # noqa: E402

INDEX_NAME = ".code-graph.json"
# Portuguese subcommand names, still accepted on input -> official (English) name.
COMMAND_ALIASES = {"simbolo": "symbol", "usos": "usages", "impacto": "impact", "testes-de": "tests-for", "buscar": "search",
                   "recorte": "slice", "chamadores": "callers", "estrutura": "structure", "conferir": "check"}
INDEX_VERSION = 1
LANG_BY_EXT = {
    ".go": "go",
    ".ts": "ts", ".tsx": "ts", ".js": "ts", ".jsx": "ts", ".mjs": "ts", ".cjs": "ts", ".vue": "ts",
    ".py": "py",
    ".cs": "c", ".java": "c", ".kt": "c",
}
TS_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue")
APPROX_LANGS = {"c"}
IGNORED_DIRS = {"node_modules", ".git", "bin", "obj", "dist", "build", ".venv", "venv", "vendor", ".next", "coverage",
                "__pycache__", ".vs", ".idea", "out", "target"}
SKIP_SUFFIXES = (".min.js", ".d.ts", ".pb.go", ".g.cs", ".designer.cs", "_gen.go", ".generated.ts")
AUX_NAMES = {"go.mod", "tsconfig.json", "jsconfig.json", "tsconfig.base.json", "tsconfig.app.json"}
MAX_FILE_BYTES = 1_500_000
MAX_SYMBOL_LINES = 1500
MAX_INLINE_TESTS = 60  # above this {affected_tests} becomes the tests' directories
SIG_MAX = 150
KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "new", "using", "lock", "function", "else", "do", "try",
            "await", "throw", "typeof", "super", "foreach", "when", "constructor"}

TEST_TS_RE = re.compile(r"(\.(test|spec|cy|e2e)\.[cm]?[jt]sx?$)|(^|/)(__tests__|__mocks__|e2e|cypress)/")
TEST_C_RE = re.compile(r"(Tests?|IT|Spec)\.(cs|java|kt)$|(^|/)(tests?|[\w.]+\.Tests)/", re.IGNORECASE)

GO_FUNC_RE = re.compile(r"^func\s+(?:\(\s*(?:\w+\s+)?\*?(\w+)(?:\[[^\]]*\])?\s*\)\s+)?(\w+)\s*[(\[]")
GO_TYPE_RE = re.compile(r"^type\s+(\w+)(?:\[[^\]]*\])?\s+(\S+)")
GO_VAR_RE = re.compile(r"^(?:var|const)\s+(\w+)\b")
GO_IMPORT_BLOCK_RE = re.compile(r"^import\s*\((.*?)^\)", re.S | re.M)
GO_IMPORT_ONE_RE = re.compile(r'^import\s+(?:[\w.]+\s+)?"([^"]+)"', re.M)
GO_ROUTE_RE = re.compile(r'\.(GET|POST|PUT|PATCH|DELETE|Get|Post|Put|Patch|Delete|HandleFunc|Handle)\(\s*"(/[^"]*)"')

TS_IMPORT_RES = (
    re.compile(r"""(?:^|[\s;])(?:import|export)\s[^'";]*?from\s*['"]([^'"\n]+)['"]"""),
    re.compile(r"""(?:^|[\s;])import\s*['"]([^'"\n]+)['"]"""),
    re.compile(r"""(?:require|import)\(\s*['"]([^'"\n]+)['"]\s*\)"""),
)
TS_FUNC_RE = re.compile(r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?function\*?\s+(\w+)")
TS_CLASS_RE = re.compile(r"^(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+(\w+)")
TS_TYPE_RE = re.compile(r"^(?:export\s+)?(?:declare\s+)?(interface|type|enum|const\s+enum|namespace)\s+(\w+)")
TS_CONST_RE = re.compile(r"^(?:export\s+)?(?:const|let|var)\s+(\w+)")
TS_MEMBER_RE = re.compile(r"^(?:(?:public|private|protected|static|async|readonly|override|get|set|abstract)\s+)*(#?\w+)\s*"
                          r"(?:<[^>()]*>)?\s*(\(|=\s*(?:async\s*)?(?:\(|\w+\s*=>|function))")
TS_ROUTE_RES = (
    re.compile(r"""\b(?:router|app|server|fastify|api|route|routes)\.(get|post|put|patch|delete)\(\s*['"`](/[^'"`]*)"""),
    re.compile(r"""@(Get|Post|Put|Patch|Delete)\(\s*['"`]?([^'"`)]*)"""),
)
TS_STRING_RE = re.compile(r"""'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\\n])*`""")

PY_DEF_RE = re.compile(r"^(\s*)(?:async\s+)?(def|class)\s+(\w+)")
PY_ROUTE_RE = re.compile(r"""@\w[\w.]*\.(get|post|put|patch|delete|route)\(\s*['"]([^'"]+)""")

C_PKG_RE = re.compile(r"^\s*(?:namespace|package)\s+([\w.]+)", re.M)
C_IMPORT_RE = re.compile(r"^\s*(?:using|import)\s+(?:static\s+)?([\w.]+)(?:\.\*)?\s*;?\s*$", re.M)
C_TYPE_RE = re.compile(r"^\s*(?:(?:public|private|protected|internal|abstract|sealed|static|final|partial|open|data|export)\s+)*"
                       r"(class|interface|record|struct|enum|object)\s+(\w+)")
C_METHOD_RE = re.compile(r"^\s+(?:(?:public|private|protected|internal|static|async|virtual|override|abstract|final|suspend|"
                         r"open|sealed|synchronized)\s+)+[\w<>\[\],.? ]*?\b(\w+)\s*\(")
KT_FUN_RE = re.compile(r"^\s*(?:\w+\s+)*fun\s+(?:<[^>]+>\s*)?(?:[\w.]+\.)?(\w+)\s*\(")

DIFF_FILE_RE = re.compile(r"^\+\+\+ (?:b/)?(.+)$")
DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
REMOVED_DEF_RE = re.compile(r"^-\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:func(?:tion)?\*?\s+(?:\([^)]*\)\s*)?|class\s+|def\s+|"
                            r"interface\s+|type\s+|(?:const|let|var)\s+)(\w+)")
PATH_TOKEN_RE = re.compile(r"`([^`\s]+)`")
HASH_LINE_RE = re.compile(r"^\*{0,2}Hash\*{0,2}\s*:\s*`?([0-9a-fA-F]{7,40})`?\s*$", re.IGNORECASE)


# --------------------------------------------------------------------------- utilities

def _git(root, *args):
    try:
        p = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "replace")


def _read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def norm(path):
    """Relative path with '/', without a leading './'."""
    p = (path or "").strip().strip("`'\"").replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/")


def is_test(path, lang=None):
    lang = lang or LANG_BY_EXT.get(os.path.splitext(path)[1].lower())
    base = posixpath.basename(path)
    if lang == "go":
        return base.endswith("_test.go")
    if lang == "ts":
        return bool(TEST_TS_RE.search(path))
    if lang == "py":
        return base.startswith("test_") or base.endswith("_test.py") or base == "conftest.py" or "/tests/" in "/" + path
    if lang == "c":
        return bool(TEST_C_RE.search(path))
    return False


def _sig(line):
    s = " ".join(line.strip().split())
    s = re.sub(r"\s*\{\s*$", "", s)
    return s if len(s) <= SIG_MAX else s[:SIG_MAX - 1] + "…"


def _strip_code(line):
    """Line without strings and without a line comment, to count braces and parentheses."""
    s = TS_STRING_RE.sub('""', line)
    i = s.find("//")
    return s if i < 0 else s[:i]


def _depth_delta(s):
    return sum(s.count(c) for c in "{([") - sum(s.count(c) for c in "})]")


def _block_end(lines, start, top):
    """Index (0-based) of the last line of the declaration that starts at `start`. top=True: declaration at column 0
    (ends when the depth returns to zero and the next line is not an indented continuation); top=False: indented
    member (ends when the open block closes)."""
    depth, opened = 0, False
    last = min(len(lines), start + MAX_SYMBOL_LINES)
    for i in range(start, last):
        s = _strip_code(lines[i])
        if any(c in s for c in "{(["):
            opened = True
        depth += _depth_delta(s)
        if depth > 0:
            continue
        if top:
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            if not nxt.strip() or not nxt[:1].isspace():
                return i
        else:
            if opened or s.rstrip().endswith(";") or i - start >= 6:
                return i
    return start


def fold(text):
    """lowercase without accents, for the search by terms."""
    t = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def subtokens(name):
    """Pieces of an identifier or path: camelCase, snake_case, kebab-case, slashes and dots."""
    parts = re.split(r"[^A-Za-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name))
    return {fold(p) for p in parts if len(p) > 1}


# --------------------------------------------------------------------------- extractors

def extract_go(text, lines):
    m = re.search(r"^package\s+(\w+)", text, re.M)
    imports = set(GO_IMPORT_ONE_RE.findall(text))
    for block in GO_IMPORT_BLOCK_RE.findall(text):
        imports.update(re.findall(r'"([^"]+)"', block))
    syms = []
    for i, ln in enumerate(lines):
        if not ln or ln[0] not in "ftvc":
            continue
        fm = GO_FUNC_RE.match(ln)
        tm = None if fm else GO_TYPE_RE.match(ln)
        vm = None if (fm or tm) else GO_VAR_RE.match(ln)
        if not (fm or tm or vm):
            continue
        end = i
        s = ln.rstrip()
        if _depth_delta(_strip_code(s)) > 0:
            # gofmt: the body closes at the `}` in column 0; only a `var (`/`const (` block closes at `)`. A function with
            # a multi-line signature has a `) type {` in column 0 before the body - that is not the end.
            closers = (")",) if not fm and s.endswith("(") else ("}",)
            for j in range(i + 1, min(len(lines), i + MAX_SYMBOL_LINES)):
                if lines[j][:1] in closers:
                    end = j
                    break
        if fm:
            syms.append([fm.group(2), "method" if fm.group(1) else "func", i + 1, end + 1, _sig(ln), fm.group(1) or ""])
        elif tm:
            kind = tm.group(2).rstrip("{") if tm.group(2).rstrip("{") in ("struct", "interface") else "type"
            syms.append([tm.group(1), kind, i + 1, end + 1, _sig(ln), ""])
        else:
            syms.append([vm.group(1), "var", i + 1, end + 1, _sig(ln), ""])
    routes = [[m2.group(1).upper(), m2.group(2), text.count("\n", 0, m2.start()) + 1] for m2 in GO_ROUTE_RE.finditer(text)]
    return {"pkg": m.group(1) if m else "", "imp": sorted(imports), "sym": syms, "rt": routes}


def extract_ts(text, lines):
    imports = set()
    for rx in TS_IMPORT_RES:
        imports.update(rx.findall(text))
    syms = []
    i, n = 0, len(lines)
    while i < n:
        ln = lines[i]
        if not ln or ln[0].isspace() or ln[0] in "/*})]@":
            i += 1
            continue
        kind = name = None
        m = TS_FUNC_RE.match(ln)
        if m:
            kind, name = "func", m.group(1)
        if not m:
            m = TS_CLASS_RE.match(ln)
            if m:
                kind, name = "class", m.group(1)
        if not m:
            m = TS_TYPE_RE.match(ln)
            if m:
                kind, name = m.group(1).split()[-1], m.group(2)
        if not m:
            m = TS_CONST_RE.match(ln)
            if m:
                rest = ln[m.end():]
                name = m.group(1)
                kind = "func" if ("=>" in rest or re.search(r"=\s*(?:async\s+)?(?:function\b|\()", rest)) else "const"
        if not name:
            i += 1
            continue
        end = _block_end(lines, i, True)
        syms.append([name, kind, i + 1, end + 1, _sig(ln), ""])
        if kind == "class":
            syms.extend(_ts_members(lines, i, end, name))
        i = end + 1
    for k in range(len(syms) - 1):  # a template string with braces may stretch the end: it never goes past the next symbol
        nxt = syms[k + 1]
        if not syms[k][5] and not nxt[5] and syms[k][3] >= nxt[2]:
            syms[k][3] = max(syms[k][2], nxt[2] - 1)
    routes = []
    for rx in TS_ROUTE_RES:
        for m2 in rx.finditer(text):
            routes.append([m2.group(1).upper(), m2.group(2) or "/", text.count("\n", 0, m2.start()) + 1])
    return {"pkg": "", "imp": sorted(imports), "sym": syms, "rt": routes}


def _ts_members(lines, start, end, cls):
    out, indent = [], None
    j = start + 1
    while j < end:
        ln = lines[j]
        st = ln.strip()
        if not st or st[0] in "/*@}":
            j += 1
            continue
        cur = len(ln) - len(ln.lstrip())
        if indent is None:
            indent = cur
        if cur != indent:
            j += 1
            continue
        m = TS_MEMBER_RE.match(st)
        if m and m.group(1) not in KEYWORDS | {"if", "for"} or (m and m.group(1) == "constructor"):
            e = min(_block_end(lines, j, False), end - 1)
            out.append([m.group(1), "method", j + 1, e + 1, _sig(ln), cls])
            j = e + 1
        else:
            j += 1
    return out


def extract_py(text, lines):
    imports, syms = set(), []
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        tree = None
    if tree is None:
        for i, ln in enumerate(lines):
            m = PY_DEF_RE.match(ln)
            if m and len(m.group(1)) <= 4:
                syms.append([m.group(3), "class" if m.group(2) == "class" else "func", i + 1, i + 1, _sig(ln), ""])
    else:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = "." * (node.level or 0) + (node.module or "")
                imports.add(base)
                for a in node.names:
                    if a.name != "*":
                        imports.add(base + ("" if base.endswith(".") or not base else ".") + a.name)

        def add(node, parent):
            kind = "class" if isinstance(node, ast.ClassDef) else ("method" if parent else "func")
            line = lines[node.lineno - 1] if node.lineno - 1 < len(lines) else node.name
            syms.append([node.name, kind, node.lineno, getattr(node, "end_lineno", node.lineno) or node.lineno, _sig(line), parent])

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                add(node, "")
                if isinstance(node, ast.ClassDef):
                    for sub in node.body:
                        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            add(sub, node.name)
    routes = [[m.group(1).upper(), m.group(2), text.count("\n", 0, m.start()) + 1] for m in PY_ROUTE_RE.finditer(text)]
    return {"pkg": "", "imp": sorted(imports), "sym": syms, "rt": routes}


def extract_c(text, lines):
    pm = C_PKG_RE.search(text)
    imports = set(C_IMPORT_RE.findall(text))
    syms, current = [], None  # current = (name, end)
    for i, ln in enumerate(lines):
        if current and i + 1 > current[1]:
            current = None
        tm = C_TYPE_RE.match(ln)
        if tm:
            end = _block_end(lines, i, False)
            syms.append([tm.group(2), tm.group(1), i + 1, end + 1, _sig(ln), current[0] if current else ""])
            if current is None or end + 1 <= current[1]:
                current = (tm.group(2), end + 1)
            continue
        mm = KT_FUN_RE.match(ln) or (C_METHOD_RE.match(ln) if current else None)
        if mm and mm.group(1) not in KEYWORDS and not ln.rstrip().endswith(";"):
            end = _block_end(lines, i, False)
            syms.append([mm.group(1), "method" if current else "func", i + 1, end + 1, _sig(ln), current[0] if current else ""])
    return {"pkg": pm.group(1) if pm else "", "imp": sorted(imports), "sym": syms, "rt": []}


EXTRACTORS = {"go": extract_go, "ts": extract_ts, "py": extract_py, "c": extract_c}


def is_exported(lang, sym):
    name, sig = sym[0], sym[4]
    if lang == "go":
        return name[:1].isupper()
    if lang == "ts":
        return sig.startswith("export") or bool(sym[5])
    if lang == "py":
        return not name.startswith("_")
    return "private" not in sig


# --------------------------------------------------------------------------- the graph

def default_store(root):
    """Index outside the artifacts (project without a Constitution or without configuration): temporary cache per root."""
    key = hashlib.sha1(os.path.abspath(root).lower().encode("utf-8")).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), "jarvis-code-graph", key + ".json")


def store_for(args):
    """Path of the index for the skill's common arguments: <artifacts>/Constitution/.code-graph.json when the
    project has an artifacts folder; otherwise the temporary cache."""
    try:
        paths = jp.resolve(args.root, getattr(args, "project", None), getattr(args, "base", None),
                           getattr(args, "group", None), getattr(args, "company", None))
        if os.path.isdir(paths.constitution):
            return os.path.join(paths.constitution, INDEX_NAME)
    except (jp.PathError, SystemExit, Exception):  # no configuration: the graph keeps working
        pass
    return default_store(args.root)


class Graph:
    def __init__(self, root, store=None):
        self.root = os.path.abspath(root)
        self.store = store or default_store(self.root)
        self.files = {}   # path -> record
        self.aux = []     # go.mod, tsconfig.json...
        self.reindexed = 0
        self.stale = 0    # files that differ from the index when --no-update
        self._deps = self._rdeps = self._by_dir = None

    # ---- index on disk

    def load(self):
        try:
            with open(self.store, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return self
        if data.get("versao") == INDEX_VERSION and isinstance(data.get("arquivos"), dict):
            self.files = data["arquivos"]
            self.aux = data.get("aux") or []
        return self

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.store), exist_ok=True)
            tmp = self.store + f".{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump({"versao": INDEX_VERSION, "raiz": self.root, "aux": self.aux, "arquivos": self.files},
                          f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.store)
        except OSError:
            pass  # not saved: the query still holds, it just reindexes again next time

    def _listing(self):
        out = _git(self.root, "ls-files", "-co", "--exclude-standard", "-z")
        if out is not None:
            paths = [p for p in out.split("\0") if p]
        else:
            paths = []
            for base, dirs, names in os.walk(self.root):
                dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
                for n in names:
                    paths.append(os.path.relpath(os.path.join(base, n), self.root).replace(os.sep, "/"))
        src, aux = [], []
        for p in paths:
            parts = p.split("/")
            if any(d in IGNORED_DIRS for d in parts[:-1]):
                continue
            if parts[-1] in AUX_NAMES:
                aux.append(p)
            if os.path.splitext(p)[1].lower() in LANG_BY_EXT and not p.lower().endswith(SKIP_SUFFIXES):
                src.append(p)
        return src, sorted(aux)

    def update(self, write=True):
        """Reindexes only what changed (size + mtime). write=False: only counts what differs (stale)."""
        listing, aux = self._listing()
        seen, changed = set(), 0
        for rel in listing:
            full = os.path.join(self.root, rel)
            try:
                st = os.stat(full)
            except OSError:
                continue
            if st.st_size > MAX_FILE_BYTES:
                continue
            seen.add(rel)
            old = self.files.get(rel)
            if old and old.get("s") == st.st_size and old.get("m") == st.st_mtime_ns:
                continue
            changed += 1
            if not write:
                continue
            text = _read(full)
            if text is None:
                seen.discard(rel)
                continue
            lang = LANG_BY_EXT[os.path.splitext(rel)[1].lower()]
            lines = text.splitlines()
            try:
                rec = EXTRACTORS[lang](text, lines)
            except Exception:  # an extractor never brings down the query: the file goes in without symbols
                rec = {"pkg": "", "imp": [], "sym": [], "rt": []}
            rec.update(s=st.st_size, m=st.st_mtime_ns, lang=lang, n=len(lines), t=1 if is_test(rel, lang) else 0)
            self.files[rel] = rec
        removed = [f for f in self.files if f not in seen]
        if write:
            for f in removed:
                del self.files[f]
            self.reindexed = changed
            if changed or removed or aux != self.aux:
                self.aux = aux
                self.save()
            self._deps = None
        else:
            self.stale = changed + len(removed)
        return self

    # ---- resolved imports

    @property
    def by_dir(self):
        if self._by_dir is None:
            self._by_dir = defaultdict(list)
            for f in self.files:
                self._by_dir[posixpath.dirname(f)].append(f)
        return self._by_dir

    def _go_modules(self):
        mods = []
        for a in self.aux:
            if posixpath.basename(a) == "go.mod":
                m = re.search(r"^module\s+(\S+)", _read(os.path.join(self.root, a)) or "", re.M)
                if m:
                    mods.append((posixpath.dirname(a), m.group(1)))
        return sorted(mods, key=lambda x: -len(x[0]))

    def _ts_aliases(self):
        aliases, bases = [], []
        for a in self.aux:
            if not posixpath.basename(a).startswith(("tsconfig", "jsconfig")):
                continue
            raw = _read(os.path.join(self.root, a)) or ""
            raw = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
            raw = re.sub(r"^\s*//.*$", "", raw, flags=re.M)
            raw = re.sub(r",(\s*[}\]])", r"\1", raw)
            try:
                opts = (json.loads(raw).get("compilerOptions") or {})
            except (ValueError, AttributeError):
                continue
            d = posixpath.dirname(a)
            base = posixpath.normpath(posixpath.join(d, opts.get("baseUrl") or "."))
            if opts.get("baseUrl"):
                bases.append("" if base == "." else base)
            for key, targets in (opts.get("paths") or {}).items():
                prefix = key[:-1] if key.endswith("*") else key
                dirs = []
                for t in targets if isinstance(targets, list) else []:
                    t = t[:-1] if t.endswith("*") else t
                    r = posixpath.normpath(posixpath.join(base, t))
                    dirs.append("" if r == "." else r)
                if dirs:
                    aliases.append((prefix, dirs))
        known = {p for p, _ in aliases}
        for prefix in ("@/", "~/"):
            if prefix not in known:
                aliases.append((prefix, ["src", ""]))
        return sorted(aliases, key=lambda x: -len(x[0])), bases

    def _ts_file(self, base):
        base = posixpath.normpath(base)
        if base in self.files:
            return base
        stem, ext = posixpath.splitext(base)
        for cand in ([stem] if ext in (".js", ".jsx", ".mjs", ".cjs") else []) + [base]:
            for e in TS_EXTS:
                if cand + e in self.files:
                    return cand + e
            for e in TS_EXTS:
                if cand + "/index" + e in self.files:
                    return cand + "/index" + e
        return None

    def _resolve(self):
        files = self.files
        go_mods = self._go_modules() if any(r["lang"] == "go" for r in files.values()) else []
        aliases, bases = self._ts_aliases() if any(r["lang"] == "ts" for r in files.values()) else ([], [])
        c_pkgs = defaultdict(list)
        for f, r in files.items():
            if r["lang"] == "c" and r.get("pkg"):
                c_pkgs[r["pkg"]].append(f)
        deps = {}
        for f, r in files.items():
            out, lang, d = set(), r["lang"], posixpath.dirname(f)
            for spec in r.get("imp") or []:
                if lang == "go":
                    for moddir, modpath in go_mods:
                        if (f.startswith(moddir + "/") or not moddir) and (spec == modpath or spec.startswith(modpath + "/")):
                            target = posixpath.normpath(posixpath.join(moddir, spec[len(modpath):].lstrip("/")))
                            target = "" if target == "." else target
                            out.update(g for g in self.by_dir.get(target, ()) if g.endswith(".go") and not files[g]["t"])
                            break
                elif lang == "ts":
                    hit = None
                    if spec.startswith("."):
                        hit = self._ts_file(posixpath.join(d, spec))
                    else:
                        for prefix, dirs in aliases:
                            if spec.startswith(prefix):
                                for t in dirs:
                                    hit = self._ts_file(posixpath.join(t, spec[len(prefix):]))
                                    if hit:
                                        break
                            if hit:
                                break
                        if not hit:
                            for b in bases:
                                hit = self._ts_file(posixpath.join(b, spec))
                                if hit:
                                    break
                    if hit:
                        out.add(hit)
                elif lang == "py":
                    level = len(spec) - len(spec.lstrip("."))
                    mod = spec.lstrip(".").replace(".", "/")
                    if level:
                        base = d
                        for _ in range(level - 1):
                            base = posixpath.dirname(base)
                        roots = [base]
                    else:
                        roots = ["", "src"]
                    for b in roots:
                        cand = posixpath.normpath(posixpath.join(b, mod)) if mod else b
                        for c in (cand + ".py", cand + "/__init__.py"):
                            if c in files:
                                out.add(c)
                else:
                    if spec in c_pkgs:
                        out.update(c_pkgs[spec])
                    elif "." in spec:
                        pkg, name = spec.rsplit(".", 1)
                        out.update(g for g in c_pkgs.get(pkg, ()) if any(s[0] == name for s in files[g]["sym"]))
            out.discard(f)
            deps[f] = out
        rdeps = defaultdict(set)
        for f, out in deps.items():
            for g in out:
                rdeps[g].add(f)
        self._deps, self._rdeps = deps, rdeps

    @property
    def deps(self):
        if self._deps is None:
            self._resolve()
        return self._deps

    @property
    def rdeps(self):
        if self._deps is None:
            self._resolve()
        return self._rdeps

    # ---- queries

    def match(self, path):
        """Files of the index that match a path (exact or suffix); [] when it does not exist in the index."""
        p = norm(path)
        if p in self.files:
            return [p]
        return sorted(f for f in self.files if f.endswith("/" + p))

    def defs(self, name, only=None):
        """[(file, symbol)] for a name; accepts `Type.method`."""
        parent = None
        if "." in name:
            parent, name = name.rsplit(".", 1)
        out = []
        for f, r in self.files.items():
            if only and f not in only:
                continue
            for s in r["sym"]:
                if s[0] == name and (parent is None or s[5] == parent):
                    out.append((f, s))
        return sorted(out, key=lambda x: (self.files[x[0]]["t"], x[0], x[1][2]))

    def dependents(self, files, depth=3):
        """{file: distance} of who depends on the files, through imports, up to `depth`."""
        seen = {f: 0 for f in files if f in self.files}
        frontier = list(seen)
        for dist in range(1, depth + 1):
            nxt = []
            for f in frontier:
                for g in self.rdeps.get(f, ()):
                    if g not in seen:
                        seen[g] = dist
                        nxt.append(g)
            frontier = nxt
            if not frontier:
                break
        return {f: d for f, d in seen.items() if d > 0}

    def tests_of(self, files, depth=2):
        """Tests reached by the files: the test itself, the ones in the same package (Go), the ones that import the
        file (up to `depth`) and the same-name neighbors."""
        files = [norm(f) for f in files]
        res = set()
        for f in files:
            d, base = posixpath.dirname(f), posixpath.basename(f)
            stem = base.split(".")[0]
            rec = self.files.get(f)
            if rec and rec["t"]:
                res.add(f)
            if f.endswith(".go"):
                res.update(g for g in self.by_dir.get(d, ()) if self.files[g]["t"])
            for sub in (d, posixpath.join(d, "__tests__"), posixpath.join(d, "tests"), posixpath.join(posixpath.dirname(d), "tests")):
                for g in self.by_dir.get(sub, ()):
                    gb = posixpath.basename(g)
                    if self.files[g]["t"] and (gb.startswith(stem + ".") or gb in ("test_" + stem + ".py", stem + "_test.py", stem + "_test.go")
                                               or gb.startswith(stem + "Test")):
                        res.add(g)
        reach = self.dependents(files, depth)
        for g, dist in reach.items():
            if self.files[g]["t"]:
                res.add(g)
            elif g.endswith(".go") and dist <= 1:
                res.update(h for h in self.by_dir.get(posixpath.dirname(g), ()) if self.files[h]["t"])
        return sorted(res)

    def uses(self, name, limit=40, exclude=()):
        """Uses of a name (by name): [(file, line, text)], total, and the definitions found."""
        short = name.rsplit(".", 1)[-1]
        defs = self.defs(name)
        if defs:
            cand = set()
            for f, _ in defs:
                cand.add(f)
                cand.update(self.rdeps.get(f, ()))
                if self.files[f]["lang"] in ("go", "c"):
                    cand.update(self.by_dir.get(posixpath.dirname(f), ()))
        else:
            cand = set(self.files)
        rx = re.compile(r"(?<![\w$])" + re.escape(short) + r"(?![\w$])")
        def_lines = {(f, s[2]) for f, s in defs}
        hits = []
        for f in sorted(cand, key=lambda x: (self.files[x]["t"], x)):
            if f in exclude:
                continue
            text = _read(os.path.join(self.root, f))
            if text is None or short not in text:
                continue
            for i, ln in enumerate(text.splitlines(), 1):
                if (f, i) in def_lines or not rx.search(ln):
                    continue
                st = ln.strip()
                if st.startswith(("//", "#", "*", "/*", "import ", "from ")):
                    continue
                hits.append((f, i, st if len(st) <= 140 else st[:139] + "…"))
        return hits[:limit], len(hits), defs

    def groups(self, depth=2, min_files=1):
        """Folder (up to `depth` levels) -> {arquivos, testes, simbolos}; code only, without the root."""
        acc = defaultdict(lambda: {"arquivos": 0, "testes": 0, "simbolos": 0})
        for f, r in self.files.items():
            g = self.group_of(f, depth)
            if r["t"]:
                acc[g]["testes"] += 1
            else:
                acc[g]["arquivos"] += 1
                acc[g]["simbolos"] += len(r["sym"])
        return {g: v for g, v in acc.items() if v["arquivos"] >= min_files}

    @staticmethod
    def group_of(path, depth=2):
        parts = posixpath.dirname(path).split("/") if posixpath.dirname(path) else []
        return "/".join(parts[:depth]) if parts else "."

    def group_edges(self, depth=2):
        edges = defaultdict(int)
        for f, out in self.deps.items():
            if self.files[f]["t"]:
                continue
            a = self.group_of(f, depth)
            for g in out:
                b = self.group_of(g, depth)
                if a != b:
                    edges[(a, b)] += 1
        return edges

    def routes(self):
        out = []
        for f, r in self.files.items():
            if r["t"]:
                continue
            for method, path, line in r.get("rt") or []:
                out.append((method, path, f, line))
        return sorted(out, key=lambda x: (x[1], x[0], x[2]))

    def structure_hash(self):
        """Fingerprint of the STRUCTURE (folders with code up to 3 levels, dependencies between them and routes).
        A new file in an existing folder does not change the hash; a new folder, dependency between folders or route does."""
        if not self.files:
            return ""
        h = hashlib.sha256()
        for g in sorted(self.groups(3)):
            h.update(f"g\0{g}\n".encode("utf-8"))
        for a, b in sorted(self.group_edges(3)):
            h.update(f"e\0{a}\0{b}\n".encode("utf-8"))
        for method, path, _f, _l in self.routes():
            h.update(f"r\0{method}\0{path}\n".encode("utf-8"))
        return h.hexdigest()[:12]


def open_graph(root, store=None, update=True):
    g = Graph(root, store).load()
    g.update(write=update)
    return g


def structure_hash(root, store=None):
    """Hash of the project structure, or '' when there is no indexable code (used by validate_constitution.py)."""
    try:
        return open_graph(root, store).structure_hash()
    except Exception:
        return ""


def affected_tests(root, changed, store=None):
    """(tests reached by the changed files, None) or (None, reason) when the graph does not answer."""
    try:
        g = open_graph(root, store)
        if not g.files:
            return None, "no indexable code file"
        return g.tests_of(changed), None
    except Exception as e:  # the gate never fails because of the graph
        return None, f"{type(e).__name__}: {e}"


# --------------------------------------------------------------------------- fidelity of the Constitution

def cited_paths(text, root, graph):
    """Paths cited in backticks that do not exist in the repository. Only checks what looks like a project
    path: the first segment exists at the root, or it ends in a code extension."""
    missing, seen = [], set()
    for token in PATH_TOKEN_RE.findall(text):
        t = norm(token.split(":")[0].split("#")[0])
        if not t or t in seen or t.startswith(("/", "http", "-", "@", "~", "$", "<")) or any(c in t for c in "*{}<>|=()[]"):
            continue
        seen.add(t)
        first = t.split("/")[0]
        ext = os.path.splitext(t)[1].lower()
        looks = ("/" in t and os.path.exists(os.path.join(root, first))) or (ext in LANG_BY_EXT and "/" in t)
        if not looks:
            continue
        if os.path.exists(os.path.join(root, t)) or graph.match(t) or any(f.startswith(t + "/") for f in graph.files):
            continue
        missing.append(t)
    return missing


def uncovered_groups(text, graph, min_files=3):
    """Folders with code (2 levels, >= min_files files) that the document does not cite anywhere."""
    body = text.replace("\\", "/")
    out = []
    for g, v in sorted(graph.groups(2, min_files).items()):
        if g == ".":
            continue
        if g in body or (g + "/") in body:
            continue
        if "/" not in g and re.search(r"(?<![\w/])" + re.escape(g) + r"(?![\w])", body):
            continue
        out.append((g, v["arquivos"]))
    return out


# --------------------------------------------------------------------------- output

def footer(g, conf, empty=False):
    val = f"stale ({g.stale} file(s) changed since the index - run without --no-update)" if g.stale else \
        f"current ({len(g.files)} files" + (f", {g.reindexed} reindexed now)" if g.reindexed else ")")
    # A single line: the graph output also enters the context, and a three-line footer per query weighed on it.
    if empty:
        rule = "nothing found: absence from the graph does NOT prove absence from the code (confirm with rg/grep)"
    elif conf != "exact" or g.stale:
        rule = "confirm in the real code before using it as a fact"
    else:
        rule = "locates, does not prove: reread the real snippet before editing or citing"
    return f"-- graph: {val} · confidence: {conf} · {rule}"


SIG_PRINT = 110  # the full signature stays in the index; in the listing it is cut


def _fmt_sym(s, indent="  "):
    rng = f"L{s[2]}" if s[2] == s[3] else f"L{s[2]}-{s[3]}"
    sig = s[4] if len(s[4]) <= SIG_PRINT else s[4][:SIG_PRINT - 1] + "…"
    return f"{indent}{rng:<11} {s[1]:<9} {sig}"


def _short_list(items, limit):
    items = list(items)
    extra = f" (+{len(items) - limit})" if len(items) > limit else ""
    return ", ".join(items[:limit]) + extra


def _range_files(g, rng):
    out = _git(g.root, "diff", "--name-only", "--relative", "--diff-filter=ACMR", rng)
    if out is None:
        print(f"code_graph: invalid git range: {rng}", file=sys.stderr)
        raise SystemExit(2)
    return [x for x in out.splitlines() if x.strip()]


def _targets(g, args):
    files = [norm(f) for f in (args.arquivos or [])]
    if getattr(args, "range", None):
        files += _range_files(g, args.range)
    resolved, unknown = [], []
    for f in files:
        m = g.match(f)
        if len(m) == 1:
            resolved.append(m[0])
        elif m:
            resolved.extend(m)
        else:
            (resolved if os.path.exists(os.path.join(g.root, f)) else unknown).append(f)
    return sorted(set(resolved)), unknown


def cmd_build(g, args):
    langs = defaultdict(int)
    for r in g.files.values():
        langs[r["lang"]] += 1
    nsym = sum(len(r["sym"]) for r in g.files.values())
    nt = sum(r["t"] for r in g.files.values())
    nedges = sum(len(v) for v in g.deps.values())
    print(f"code_graph: {len(g.files)} files ({', '.join(f'{k} {v}' for k, v in sorted(langs.items())) or 'none'}), "
          f"{nsym} symbols, {nedges} resolved imports, {nt} tests, {len(g.routes())} routes")
    print(f"  index: {g.store}")
    print(f"  structure: {g.structure_hash() or 'empty'}")
    print(footer(g, "exact", empty=not g.files))
    return 0


def cmd_outline(g, args):
    files, unknown = _targets(g, args)
    shown = 0
    for f in files:
        r = g.files.get(f)
        if not r:
            print(f"{f}: outside the index (unsupported extension) - read the file")
            continue
        shown += 1
        pkg = f", package {r['pkg']}" if r.get("pkg") else ""
        approx = " · approximate symbols" if r["lang"] in APPROX_LANGS else ""
        print(f"{f} ({r['lang']}{pkg}, {r['n']} lines{', test' if r['t'] else ''}{approx})")
        for s in r["sym"][:args.max]:
            print(_fmt_sym(s, "    " if s[5] else "  "))
        if len(r["sym"]) > args.max:
            print(f"  … +{len(r['sym']) - args.max} symbols (--max {len(r['sym'])})")
        if not r["sym"]:
            print("  (no symbol recognized - read the file)")
        deps = sorted(g.deps.get(f, ()))
        if deps:
            dirs = sorted({posixpath.dirname(d) or "." for d in deps}) if r["lang"] == "go" else deps
            print(f"  imports: {_short_list(dirs, 4)}")
        used = sorted(x for x in g.rdeps.get(f, ()) if not g.files[x]["t"])
        tests = g.tests_of([f], 1)
        if used:
            print(f"  used by: {_short_list(used, 4)}")
        if tests and not r["t"]:
            print(f"  tests: {_short_list(tests, 3)}")
    for f in unknown:
        print(f"{f}: does not exist in the repository")
    print(footer(g, "exact", empty=not shown))
    return 0


def cmd_simbolo(g, args):
    only = set(g.match(args.arquivo)) if args.arquivo else None
    defs = g.defs(args.nome, only)
    if not defs:
        print(f"{args.nome}: no definition in the index")
        print(footer(g, "exact", empty=True))
        return 0
    body = args.corpo or len(defs) == 1
    for f, s in defs[:args.max]:
        parent = f" (in {s[5]})" if s[5] else ""
        print(f"{f}:{s[2]}-{s[3]} {s[1]}{parent}  {s[4]}")
        if body and not args.sem_corpo:
            text = _read(os.path.join(g.root, f)) or ""
            lines = text.splitlines()[s[2] - 1:s[3]]
            for i, ln in enumerate(lines[:args.linhas], s[2]):
                print(f"{i:>5}: {ln}")
            if len(lines) > args.linhas:
                print(f"       … +{len(lines) - args.linhas} lines (read {f} L{s[2] + args.linhas}-{s[3]})")
    if len(defs) > args.max:
        print(f"… +{len(defs) - args.max} definitions (use --file <path> or `Type.method`)")
    elif len(defs) > 1 and not args.corpo:
        print("several definitions: repeat with --file <path> (or --body) to see the body")
    print(footer(g, "exact"))
    return 0


def cmd_usos(g, args):
    hits, total, defs = g.uses(args.nome, args.max)
    if defs:
        print(f"{args.nome}: defined in " + _short_list([f"{f}:{s[2]}" for f, s in defs], 4))
    else:
        print(f"{args.nome}: no definition in the index - searching all the indexed files")
    for f, i, text in hits:
        print(f"  {f}:{i}: {text}")
    if total > len(hits):
        print(f"  … +{total - len(hits)} uses (--max {total})")
    print(footer(g, "by name", empty=not hits))
    return 0


def cmd_impacto(g, args):
    files, unknown = _targets(g, args)
    reach = g.dependents(files, args.depth)
    prod = sorted((d, f) for f, d in reach.items() if not g.files[f]["t"])
    tests = g.tests_of(files, args.depth)
    print(f"impact of {len(files)} file(s): {len(prod)} dependent(s) up to {args.depth} level(s), {len(tests)} test(s)")
    for d, f in prod[:args.max]:
        print(f"  d{d} {f}")
    if len(prod) > args.max:
        print(f"  … +{len(prod) - args.max} dependents (--max {len(prod)})")
    if tests:
        print("tests: " + _short_list(tests, 5))
    for f in unknown:
        print(f"  ? {f}: does not exist in the repository (new file?)")
    print(footer(g, "exact", empty=not (prod or tests)))
    return 0


def cmd_testes(g, args):
    files, _unknown = _targets(g, args)
    tests = g.tests_of(files, args.depth)
    for t in tests:
        print(t)
    print(footer(g, "exact", empty=not tests))
    return 0


def cmd_buscar(g, args):
    terms = set()
    for t in args.termos:
        terms |= subtokens(t) | {fold(t)}
    terms = {t for t in terms if len(t) > 2}
    scored = []
    for f, r in g.files.items():
        ptoks = subtokens(f)
        score = 2 * len(terms & ptoks)
        matched = []
        for s in r["sym"]:
            hit = terms & subtokens(s[0])
            if hit or any(t in fold(s[0]) for t in terms):
                score += 3 if hit else 1
                matched.append(s)
        if score:
            scored.append((score, f, matched))
    scored.sort(key=lambda x: (g.files[x[1]]["t"], -x[0], x[1]))  # code before the tests
    top = min(args.max, 8)
    for score, f, matched in scored[:top]:
        print(f"{f}  (score {score})")
        for s in matched[:3]:
            print(_fmt_sym(s, "    "))
        if len(matched) > 3:
            print(f"    … +{len(matched) - 3} symbols")
    if len(scored) > top:
        print(f"… +{len(scored) - top} files")
    print("search by file and symbol NAME; for the content (messages, strings, SQL), use rg/grep")
    print(footer(g, "by name", empty=not scored))
    return 0


def _task_where(args):
    """Files of the `Where` of a task of the tasks.md (feature + --task)."""
    import validate_tasks as vt
    plan_dir = None if os.path.exists(args.feature) else jp.from_args(args, "code_graph").plan
    path = vt.resolve_tasks(args.feature, plan_dir)
    if not path:
        print(f"code_graph: tasks.md of '{args.feature}' not found", file=sys.stderr)
        raise SystemExit(2)
    with open(path, "r", encoding="utf-8") as f:
        tasks = vt.parse_tasks(f.read().splitlines())
    t = tasks.get((args.task or "").upper())
    if not t:
        print(f"code_graph: task {args.task} does not exist in {path}", file=sys.stderr)
        raise SystemExit(2)
    return sorted(vt.where_files(t["where"]))


def cmd_recorte(g, args):
    if args.where:
        files = [norm(x) for x in re.split(r"[,;\s]+", args.where) if "." in x or "/" in x]
    elif args.feature and args.task:
        files = _task_where(args)
    else:
        print('code_graph: slice needs --where "<files>" or <feature> --task T[N]', file=sys.stderr)
        return 2
    any_hit = False
    for raw in files:
        m = g.match(raw)
        if not m:
            d = posixpath.dirname(raw)
            sibs = sorted(g.by_dir.get(d, ()))
            if not sibs:  # partial path: look for the folder by the suffix
                cands = [k for k in g.by_dir if k.endswith("/" + d) or k == d] if d else []
                sibs = sorted(g.by_dir.get(cands[0], ())) if len(cands) == 1 else []
            print(f"{raw}: NEW (does not exist)")
            if sibs:
                print(f"  neighbors to follow the pattern: {_short_list(sibs, 4)}")
            continue
        for f in m[:2]:
            any_hit = True
            r = g.files[f]
            print(f"{f} ({r['n']} lines)")
            for s in r["sym"][:args.max]:
                print(_fmt_sym(s, "    " if s[5] else "  "))
            if len(r["sym"]) > args.max:
                print(f"  … +{len(r['sym']) - args.max} symbols (code_graph.py outline {f})")
            used = sorted(x for x in g.rdeps.get(f, ()) if not g.files[x]["t"])
            if used:
                print(f"  used by ({len(used)}): {_short_list(used, 3)}")
            tests = g.tests_of([f], 1)
            if tests:
                print(f"  tests: {_short_list(tests, 3)}")
        if len(m) > 2:
            print(f"  ? {raw} matches {len(m)} files - use the full path")
    print(footer(g, "exact", empty=not any_hit))
    return 0


def _diff_changes(g, rng):
    """{file: [(start, end) on the new side]} and the names of the definitions removed in the range."""
    out = _git(g.root, "diff", "-U0", "--no-color", "--relative", rng)
    if out is None:
        print(f"code_graph: invalid git range: {rng}", file=sys.stderr)
        raise SystemExit(2)
    hunks, removed, cur = defaultdict(list), set(), None
    for ln in out.splitlines():
        m = DIFF_FILE_RE.match(ln)
        if m:
            cur = None if m.group(1) == "/dev/null" else norm(m.group(1))
            continue
        m = DIFF_HUNK_RE.match(ln)
        if m and cur:
            start, count = int(m.group(1)), int(m.group(2) or "1")
            if count:
                hunks[cur].append((start, start + count - 1))
            continue
        if ln.startswith("-") and not ln.startswith("---"):
            m = REMOVED_DEF_RE.match(ln)
            if m:
                removed.add(m.group(1))
    return hunks, removed


def cmd_chamadores(g, args):
    hunks, removed = _diff_changes(g, args.range)
    changed = set(hunks)
    shown = 0
    for f in sorted(hunks):
        r = g.files.get(f)
        if not r or r["t"]:
            continue
        for s in r["sym"]:
            if not is_exported(r["lang"], s) or not any(a <= s[3] and b >= s[2] for a, b in hunks[f]):
                continue
            name = f"{s[5]}.{s[0]}" if s[5] else s[0]
            hits, total, _ = g.uses(name, 400, exclude=changed)
            if not total:
                continue
            # Production code only: a test that uses the symbol breaks at compile time or in the gate, it needs no reviewer.
            prod = [h for h in hits if not g.files[h[0]]["t"]]
            in_tests = total - len(prod)
            if not prod:
                continue
            shown += 1
            print(f"{f}:{s[2]} {s[1]} {name} - {len(prod)} use(s) outside the diff" + (f" (+{in_tests} in tests)" if in_tests else ""))
            for hf, i, text in prod[:5]:
                print(f"    {hf}:{i}: {text}")
            if len(prod) > 5:
                print(f"    … +{len(prod) - 5}")
    gone = [n for n in sorted(removed) if not g.defs(n)]
    for n in gone:
        hits, total, _ = g.uses(n, 5)
        if total:
            shown += 1
            print(f"REMOVED in the range and still used: {n} - {total} use(s)")
            for hf, i, text in hits:
                print(f"    {hf}:{i}: {text}")
    if not shown:
        print("no changed exported symbol has a use outside the diff")
    print(footer(g, "by name", empty=not shown))
    return 0


def _hash_index(plan_dir):
    """short commit hash -> feature ID, read from the **Hash** lines of the tasks*.md."""
    idx = {}
    if not plan_dir or not os.path.isdir(plan_dir):
        return idx
    for feat in os.listdir(plan_dir):
        d = os.path.join(plan_dir, feat)
        if not os.path.isdir(d):
            continue
        for name in os.listdir(d):
            if name.startswith("tasks") and name.endswith(".md"):
                for ln in (_read(os.path.join(d, name)) or "").splitlines():
                    m = HASH_LINE_RE.match(ln.strip())
                    if m:
                        idx[m.group(1).lower()[:7]] = feat
    return idx


def cmd_features(g, args):
    files, _unknown = _targets(g, args)
    if not files:
        print("no existing file given")
        print(footer(g, "exact", empty=True))
        return 0
    out = _git(g.root, "log", f"-n{args.commits}", "--date=short",
               "--format=%h%x1f%ad%x1f%s%x1f%(trailers:key=Refs,valueonly,separator=%x2c)", "--", *files)
    try:
        paths = jp.resolve(args.root, args.project, args.base, args.group, args.company)
    except (jp.PathError, SystemExit, Exception):
        paths = None
    by_hash = _hash_index(paths.plan if paths else None)
    feats = {}
    for ln in (out or "").splitlines():
        parts = ln.split("\x1f")
        if len(parts) < 4:
            continue
        h, date, subject, refs = parts[0], parts[1], parts[2], parts[3].strip()
        key = refs.split(",")[0].strip() or by_hash.get(h[:7]) or "(no feature)"
        f = feats.setdefault(key, {"commits": [], "ultima": date})
        f["commits"].append((h, date, subject))
    order = sorted(feats.items(), key=lambda kv: kv[1]["ultima"], reverse=True)
    for key, f in order[:args.max]:
        docs = ""
        if paths and key != "(no feature)":
            tdir = paths.task(key)
            found = [n for n in ("spec.md", "plan.md", "tasks.md") if jp.has_doc(tdir, n)]
            if found:
                docs = "  artifacts: " + ", ".join(jp.latest(tdir, n) for n in found[:1]) + (f" (+{', '.join(found[1:])})" if found[1:] else "")
        print(f"{key}: {len(f['commits'])} commit(s), last on {f['ultima']}{docs}")
        for h, date, subject in f["commits"][:2]:
            print(f"    {h} {date} {subject}")
        if len(f["commits"]) > 2:
            print(f"    … +{len(f['commits']) - 2} commits")
    if not feats:
        print("no commit touches these files (new file or outside git)")
    elif paths and os.path.isfile(paths.state):
        print(f"project decisions: {paths.state}")
    print(footer(g, "exact", empty=not feats))
    return 0


def _mermaid_id(name):
    return "n_" + re.sub(r"\W", "_", name)


def cmd_estrutura(g, args):
    if args.hash:
        print(g.structure_hash() or "empty")
        return 0
    groups = g.groups(args.nivel)
    edges = g.group_edges(args.nivel)
    out_of, in_of = defaultdict(list), defaultdict(list)
    for (a, b), w in sorted(edges.items(), key=lambda kv: -kv[1]):
        out_of[a].append(b)
        in_of[b].append(a)
    fan = sorted(((len([x for x in g.rdeps.get(f, ()) if not g.files[x]["t"]]), f) for f in g.files if not g.files[f]["t"]), reverse=True)
    routes = g.routes()
    if args.md:
        # The block goes into architecture.md, so it follows the artifacts' language (Portuguese for pt*, else English).
        pt = str(jp.resolve_language(getattr(args, "company", None), None)).strip().lower().startswith("pt")
        routes_title, routes_more = ("Rotas", "rotas") if pt else ("Routes", "routes")
        if pt:
            print(f"<!-- gerado por code_graph.py structure --md (estrutura {g.structure_hash() or 'vazio'}) - revise os textos, não os números -->")
            print("| Pasta | Arquivos | Testes | Depende de | Usado por |")
            print("| ----- | -------- | ------ | ---------- | --------- |")
        else:
            print(f"<!-- generated by code_graph.py structure --md (structure {g.structure_hash() or 'empty'}) - review the texts, not the numbers -->")
            print("| Folder | Files | Tests | Depends on | Used by |")
            print("| ------ | ----- | ----- | ---------- | ------- |")
        for name in sorted(groups):
            v = groups[name]
            print(f"| `{name}` | {v['arquivos']} | {v['testes']} | {_short_list([f'`{x}`' for x in out_of[name]], 5) or '-'} | "
                  f"{_short_list([f'`{x}`' for x in in_of[name]], 5) or '-'} |")
        top = sorted(edges.items(), key=lambda kv: -kv[1])[:args.max]
        if top:
            print("\n```mermaid\ngraph TD")
            for (a, b), w in top:
                print(f'  {_mermaid_id(a)}["{a}"] -->|{w}| {_mermaid_id(b)}["{b}"]')
            print("```")
        if routes:
            print(f"\n{routes_title} ({len(routes)}):")
            for method, path, f, line in routes[:args.max]:
                print(f"- `{method} {path}` → `{f}:{line}`")
            if len(routes) > args.max:
                print(f"- … +{len(routes) - args.max} {routes_more}")
        return 0
    print(f"structure {g.structure_hash() or 'empty'}: {len(groups)} folder(s) with code, {len(edges)} dependency(ies) between folders, {len(routes)} route(s)")
    for name in sorted(groups):
        v = groups[name]
        dep = f" → {_short_list(out_of[name], 5)}" if out_of[name] else ""
        print(f"  {name:<40} {v['arquivos']:>4} files {v['testes']:>4} tests{dep}")
    hot = [(n, f) for n, f in fan[:10] if n > 1]
    if hot:
        print("most used files (a change here has a large blast radius):")
        for n, f in hot:
            print(f"  {n:>4} dependents  {f}")
    for method, path, f, line in routes[:args.max]:
        print(f"  route {method:<6} {path}  {f}:{line}")
    if len(routes) > args.max:
        print(f"  … +{len(routes) - args.max} routes (--max {len(routes)})")
    print(footer(g, "exact", empty=not groups))
    return 0


def cmd_conferir(g, args):
    text = _read(args.documento)
    if text is None:
        print(f"code_graph: could not read {args.documento}", file=sys.stderr)
        return 2
    missing = cited_paths(text, g.root, g)
    uncovered = uncovered_groups(text, g)
    for m in missing:
        print(f"  WARN  cited path does not exist in the repository: `{m}`")
    for name, n in uncovered:
        print(f"  WARN  folder with code outside the document: `{name}` ({n} files)")
    print(f"check: {len(missing)} nonexistent path(s), {len(uncovered)} folder(s) not mentioned")
    print(footer(g, "exact"))
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    common = argparse.ArgumentParser(add_help=False)
    jp.add_arguments(common)
    common.add_argument("--no-update", action="store_true", help="uses the stored index, without reindexing (warns if it is stale)")
    common.add_argument("--max", type=int, default=20, help="limit of lines per list (default 20)")
    p = argparse.ArgumentParser(prog="code_graph.py", description="Code graph of the project: index of symbols, imports, tests and routes, queried by command.")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def command(name, helptext):
        return sub.add_parser(name, aliases=[a for a, official in COMMAND_ALIASES.items() if official == name],
                              parents=[common], help=helptext)

    command("build", "(re)indexes and shows the summary")
    sp = command("outline", "symbols of a file, with signature and lines")
    sp.add_argument("arquivos", nargs="+", metavar="FILE")
    sp = command("symbol", "definition and body of a symbol")
    sp.add_argument("nome", metavar="NAME")
    sp.add_argument("--file", "--arquivo", dest="arquivo", metavar="FILE", default=None, help="restricts to one file (path or suffix)")
    sp.add_argument("--body", "--corpo", dest="corpo", action="store_true", help="shows the body even with several definitions")
    sp.add_argument("--no-body", "--sem-corpo", dest="sem_corpo", action="store_true", help="only the location")
    sp.add_argument("--lines", "--linhas", dest="linhas", metavar="N", type=int, default=60, help="maximum body lines per definition (default 60)")
    sp = command("usages", "who uses/calls a symbol (by name)")
    sp.add_argument("nome", metavar="NAME")
    for name, helptext in (("impact", "who depends on the files and the tests"), ("tests-for", "tests reached by the files")):
        sp = command(name, helptext)
        sp.add_argument("arquivos", nargs="*", metavar="FILE")
        sp.add_argument("--range", default=None, metavar="A..B", help="files changed in the commit range")
        sp.add_argument("--depth", type=int, default=3 if name == "impact" else 2, help="dependency levels")
    sp = command("search", "files and symbols by name")
    sp.add_argument("termos", nargs="+", metavar="TERM")
    sp = command("slice", "context of a task for the worker's payload")
    sp.add_argument("feature", nargs="?", default=None)
    sp.add_argument("--task", default=None)
    sp.add_argument("--where", default=None)
    sp = command("callers", "exported symbols changed in the range and who uses them")
    sp.add_argument("--range", required=True, metavar="A..B")
    sp = command("features", "previous features that touched the files")
    sp.add_argument("arquivos", nargs="*", metavar="FILE")
    sp.add_argument("--range", default=None, metavar="A..B")
    sp.add_argument("--commits", type=int, default=200, help="commits to examine (default 200)")
    sp = command("structure", "folders, dependencies between them, most used files, routes")
    sp.add_argument("--md", action="store_true", help="Markdown block for the architecture.md")
    sp.add_argument("--hash", action="store_true", help="only the fingerprint of the structure")
    sp.add_argument("--level", "--nivel", dest="nivel", metavar="N", type=int, default=2, help="folder levels (default 2)")
    sp = command("check", "checks a document against the repository")
    sp.add_argument("documento", metavar="DOCUMENT")

    args = p.parse_args(argv)
    args.cmd = COMMAND_ALIASES.get(args.cmd, args.cmd)
    if not os.path.isdir(args.root):
        print(f"code_graph: --root is not a directory: {args.root}", file=sys.stderr)
        return 2
    g = open_graph(args.root, store_for(args), update=not args.no_update)
    handlers = {"build": cmd_build, "outline": cmd_outline, "symbol": cmd_simbolo, "usages": cmd_usos, "impact": cmd_impacto,
                "tests-for": cmd_testes, "search": cmd_buscar, "slice": cmd_recorte, "callers": cmd_chamadores,
                "features": cmd_features, "structure": cmd_estrutura, "check": cmd_conferir}
    return handlers[args.cmd](g, args)


if __name__ == "__main__":
    raise SystemExit(main())
