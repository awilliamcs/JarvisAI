#!/usr/bin/env python3
"""
validate_docs.py - gate of the jarvis-docs documents (packages of docs_catalog.json).

Checks, per package document (latest version):
  - front matter with package, mode, language and status; a `# ` title
  - every required section of the catalog, in Portuguese OR English (the structure follows the configured language;
    both are accepted, and a heading may carry a suffix: "## C4 - Context (level 1)")
  - no `<!-- fill: ... -->` marker left by the skeleton and no empty section
  - As-Is: every section marked `evidence` has at least one `path:line` (or `N/A because ...` / `N/A porque ...`),
    and EVERY `path:line` cited in the document exists in the repository (--root) with the line inside the file - at
    the commit the run is pinned to (`jarvis_docs.py start --commit`), when it is, instead of the checkout
  - sections marked `diagram`: an image (`![...](assets/x.png)`) that exists, or N/A
  - sections marked `ids`: the IDs of the first column follow PREFIX-NNN and are unique in the mode
  - local links to assets/ exist
  - plain-language packages (`plain`, e.g. D12 Business rules guide): no code, file paths, `path:line`, field names,
    routes or HTTP status codes; each `#### BR-NNN` block of an `explains` section carries every label of `fields`; and
    every ID of the followed package (`follows`: D4) is explained - none missing, none that it does not define
  - --approved: `status: approved` (the gate before publishing)
  - --coverage: routes, tables and background jobs found in the code that no As-Is package mentions (warnings;
    --strict-coverage turns them into errors)
  - a structure in the other language than the configured one is a warning

Usage:
  validate_docs.py <as-is|to-be> [--package D1,D4 | --service <s>] [--approved] [--coverage [--strict-coverage]]
                   --root <repository> [--company <id>] [--language <code>]

Exit: 0 green, 1 errors (STOP and fix), 2 usage/configuration error. Standard library only.
"""

import argparse
import os
import re
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jarvis_docs as jd  # noqa: E402
import jarvis_paths as jp  # noqa: E402

IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\((?!https?://|mailto:|#)([^)\s]+)\)")
REQUIRED_FRONT = ("package", "mode", "language", "status")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)

# --- coverage scanners (inventory the As-Is must mention) -------------------------------------------------------------
ROUTE_PATTERNS = [
    re.compile(r"\[(?:Http(?:Get|Post|Put|Patch|Delete)|Route)\(\s*\"([^\"]+)\""),                      # ASP.NET
    re.compile(r"@(?:Get|Post|Put|Patch|Delete|Request)Mapping\(\s*(?:value\s*=\s*|path\s*=\s*)?\"([^\"]+)\""),  # Spring
    re.compile(r"\.Map(?:Get|Post|Put|Patch|Delete)\(\s*\"([^\"]+)\""),                                  # minimal APIs
    re.compile(r"@(?:app|router|bp|api)\.(?:get|post|put|patch|delete|route)\(\s*[\"']([^\"']+)[\"']"),  # Flask/FastAPI
    re.compile(r"\b(?:router|app|server|api|route)\.(?:get|post|put|patch|delete)\(\s*['\"`]([^'\"`]+)['\"`]"),  # Express
    re.compile(r"\bpath\(\s*[\"']([^\"']+)[\"']"),                                                     # Django
]
TABLE_PATTERNS = [
    re.compile(r"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\[\"`]?(?:\w+[\]\"`]?\.)?[\[\"`]?(\w+)", re.I),
    re.compile(r"\.ToTable\(\s*\"(\w+)\""),
    re.compile(r"\[Table\(\s*\"(\w+)\""),
    re.compile(r"@Table\(\s*name\s*=\s*\"(\w+)\""),
    re.compile(r"__tablename__\s*=\s*[\"'](\w+)[\"']"),
    re.compile(r"@@map\(\s*\"(\w+)\"\)"),
]
JOB_PATTERNS = [
    re.compile(r"class\s+(\w+)\s*(?:\([^)]*\))?\s*:\s*(?:[\w.<>]+\s*,\s*)*(?:BackgroundService|IHostedService|IJob|IInvocable)\b"),
    re.compile(r"RecurringJob\.AddOrUpdate(?:<(\w+)>)?\(\s*\"?([\w.-]+)"),
    re.compile(r"@Scheduled\([^)]*\)\s*(?:public\s+)?\w+\s+(\w+)\s*\("),
    re.compile(r"cron\.schedule\(\s*['\"][^'\"]+['\"]\s*,\s*(?:async\s*)?(\w+)"),
    re.compile(r"@(?:shared_task|app\.task|celery\.task)[^\n]*\n\s*def\s+(\w+)"),
]
SCAN_EXT = re.compile(r"\.(cs|java|kt|py|ts|js|go|sql|prisma|rb|php)$", re.I)
SKIP_DIRS = {".git", "node_modules", "bin", "obj", "dist", "build", "target", ".venv", "venv", "__pycache__", ".idea",
             ".vs", "vendor", "packages", "coverage", ".next"}
COVERAGE_TARGETS = {"routes": ("D8", "API inventory"), "tables": ("D7", "Data dictionary"), "jobs": ("D8", "Background jobs")}
# --- plain-language packages (D12) ----------------------------------------------------------------------------------
TECH_PATTERNS = [
    ("code block", re.compile(r"^\s*```", re.M)),
    ("inline code", re.compile(r"`[^`\n]+`")),
    ("file path", re.compile(r"\b[\w./\\-]+\.(?:cs|vb|java|kt|go|py|tsx?|jsx?|rb|php|scala|rs|sql|proto|ya?ml|csproj|xml)\b(?::\d+)?")),
    ("route", re.compile(r"\b(?:GET|POST|PUT|PATCH|DELETE)\s+/\S*")),
    ("HTTP status code", re.compile(r"\b(?:HTTP|status|código|code)\s*[1-5]\d\d\b", re.I)),
    ("identifier", re.compile(r"\b[a-z][a-z0-9]*_[a-z0-9_]*[a-z0-9]\b")),
]
LINK_TARGET_RE = re.compile(r"(!?\[[^\]]*\])\([^)]*\)")
REMOVED_RE = re.compile(r"\b(?:removed|removid[oa]s?)\b", re.I)


def plain_issues(body):
    """{kind: [examples]} of technical content in a plain-language document (title line, comments and link targets
    are ignored)."""
    text = COMMENT_RE.sub("", body)
    text = "\n".join(ln for ln in text.splitlines() if not re.match(r"^#\s", ln))
    text = LINK_TARGET_RE.sub(r"\1", text)
    out = {}
    for kind, rx in TECH_PATTERNS:
        found = []
        for m in rx.finditer(text):
            s = m.group(0).strip()
            if s not in found:
                found.append(s)
        if found:
            out[kind] = found
    return out


def explained_blocks(content, prefix):
    """{ID: block text} of the `### PREFIX-NNN ...` / `#### PREFIX-NNN ...` blocks of a section."""
    out, cur, buf = {}, None, []
    head = re.compile(r"^#{3,4}\s+\**(" + re.escape(prefix) + r"-\d{3,})\b")
    for ln in content.splitlines():
        m = head.match(ln.strip())
        if m or re.match(r"^#{3,4}\s", ln.strip()):
            if cur is not None:
                out[cur] = "\n".join(buf)
            cur, buf = (m.group(1) if m else None), []
            continue
        if cur is not None:
            buf.append(ln)
    if cur is not None:
        out[cur] = "\n".join(buf)
    return out


def live_ids(text, prefix):
    """IDs of the prefix defined in the first column of the tables, without the rows marked removed."""
    out, fence = [], False
    for ln in text.splitlines():
        if ln.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else jd.ID_CELL_RE.match(ln.strip())
        if m and m.group(1).startswith(prefix + "-") and not REMOVED_RE.search(ln) and m.group(1) not in out:
            out.append(m.group(1))
    return out


def _id_key(i):
    return (i.split("-")[0], int(i.split("-")[1]))


def check_explained(dp, pkg, path, mode, language):
    """(errors, warnings): every live ID of the followed package (D4) has its block in the `explains` section."""
    errors, warnings = [], []
    src_id = pkg.get("follows")
    if not src_id or not os.path.isfile(path):
        return errors, warnings
    name = f"{pkg['id']} {pkg['slug']}"
    src = jd.package(src_id, mode)
    secs = jd.sections(jd.read(path))
    for pt, en, s in jd.section_names(pkg):
        prefix = s.get("explains")
        sec = jd.find_section(secs, [pt, en]) if prefix else None
        if sec is None:
            continue
        if not jd.exists(dp, src):
            warnings.append(f"{name}: {src['id']} ({src['title'][jd.li(language)]}) does not exist - the {prefix} rules "
                            f"explained were not checked against it")
            continue
        wanted = live_ids(jd.read(jd.latest_path(dp, src)), prefix)
        got = explained_blocks(COMMENT_RE.sub("", sec), prefix)
        missing = [i for i in wanted if i not in got]
        extra = sorted((i for i in got if i not in wanted), key=_id_key)
        if missing:
            errors.append(f"{name}: {len(missing)} {prefix} of {src['id']} not explained in `{s['name'][jd.li(language)]}`: "
                          f"{', '.join(missing[:15])}{' ...' if len(missing) > 15 else ''} - one `#### {prefix}-NNN - <name>` block each")
        if extra:
            errors.append(f"{name}: explains {', '.join(extra[:10])}, not defined in {src['id']} - add the rule to "
                          f"{src['id']} first, or drop the block")
    return errors, warnings


TEST_PATH_RE = re.compile(r"(^|[\\/])(tests?|specs?|__tests__)([\\/]|$)|(_test|\.test|\.spec|Tests?)\.\w+$", re.I)


def inventory(root, max_files=20000):
    """{"routes": {name: file:line}, "tables": {...}, "jobs": {...}} found by pattern in the source (outside tests)."""
    found = {"routes": {}, "tables": {}, "jobs": {}}
    n = 0
    for dirpath, dirnames, files in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in files:
            if not SCAN_EXT.search(fn):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root).replace("\\", "/")
            if TEST_PATH_RE.search(rel):
                continue
            n += 1
            if n > max_files:
                return found
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read(2_000_000)
            except OSError:
                continue
            for kind, pats in (("routes", ROUTE_PATTERNS), ("tables", TABLE_PATTERNS), ("jobs", JOB_PATTERNS)):
                for rx in pats:
                    for m in rx.finditer(text):
                        name = next((g for g in reversed(m.groups()) if g), None) if kind == "jobs" else m.group(1)
                        if not name or (kind == "routes" and len(name) < 2):
                            continue
                        line = text.count("\n", 0, m.start()) + 1
                        found[kind].setdefault(name, f"{rel}:{line}")
    return found


def coverage(dp, root):
    """[(kind, name, where)] of the inventory items that no As-Is document mentions."""
    docs = {pkg["id"]: jd.read(path) for pkg, _s, path in jd.all_docs(dp, "as-is")}
    alltext = "\n".join(docs.values()).lower()
    out = []
    for kind, items in inventory(root).items():
        target = docs.get(COVERAGE_TARGETS[kind][0], "").lower()
        for name, where in sorted(items.items()):
            key = name.lower().strip("/")
            if key and key not in target and key not in alltext:
                out.append((kind, name, where))
    return out


# --- checks ---------------------------------------------------------------------------------------------------------

def _count_lines(data):
    return None if data is None else data.count(b"\n") + (0 if not data or data.endswith(b"\n") else 1)


def _file_lines(path, cache, root=None, rel=None, commit=None):
    """Lines of the file in the checkout or, with commit, at that commit (git show); None when it does not exist."""
    key = (commit, rel) if commit else path
    if key not in cache:
        if commit:
            cache[key] = _count_lines(jd.git_blob(root, commit, rel))
        else:
            try:
                with open(path, "rb") as f:
                    cache[key] = _count_lines(f.read())
            except OSError:
                cache[key] = None
    return cache[key]


def _local_target(doc_dir, href):
    href = href.split("#", 1)[0].split("?", 1)[0]
    return os.path.normpath(os.path.join(doc_dir, href.replace("/", os.sep))) if href else None


def check_doc(pkg, path, mode, root, language, service=None, approved=False, line_cache=None, commit=None):
    """(errors, warnings) of one package document."""
    errors, warnings = [], []
    line_cache = {} if line_cache is None else line_cache
    name = f"{pkg['id']} {service + '/' if service else ''}{pkg['slug']}"
    if not os.path.isfile(path):
        return [f"{name}: document missing ({path})"], []
    text = jd.read(path)
    fm = jd.front_matter(text)
    for k in REQUIRED_FRONT:
        if not fm.get(k):
            errors.append(f"{name}: front matter without `{k}`")
    if fm.get("package") and fm["package"] != pkg["id"]:
        errors.append(f"{name}: front matter `package: {fm['package']}` - expected {pkg['id']}")
    if fm.get("mode") and fm["mode"] != mode:
        errors.append(f"{name}: front matter `mode: {fm['mode']}` - expected {mode}")
    if fm.get("status") and fm["status"] not in jd.STATUSES:
        errors.append(f"{name}: status `{fm['status']}` - use {' or '.join(jd.STATUSES)}")
    if approved and fm.get("status") != "approved":
        errors.append(f"{name}: not approved (status {fm.get('status') or '-'}) - approve with the user, then "
                      f"`jarvis_docs.py approve {pkg['id']} --mode {mode} --by \"<who>\"`")
    if service and fm.get("service_status") and fm["service_status"] not in jd.SERVICE_STATUSES:
        errors.append(f"{name}: service_status `{fm['service_status']}` - use {', '.join(jd.SERVICE_STATUSES)}")
    body = jd.FRONT_RE.sub("", text, count=1)
    if not re.search(r"^#\s+\S", body, re.M):
        errors.append(f"{name}: no `# ` title")
    if jd.FILL_MARK in text:
        n = text.count(jd.FILL_MARK)
        errors.append(f"{name}: {n} `<!-- fill: ... -->` marker(s) left - write the section or `N/A because <reason>`")

    secs = jd.sections(text)
    i_lang = jd.li(language)
    other = 1 - i_lang
    doc_dir = os.path.dirname(path)
    for pt, en, s in jd.section_names(pkg):
        sec = jd.find_section(secs, [pt, en])
        expected = s["name"][i_lang]
        if sec is None:
            errors.append(f"{name}: section missing - `## {expected}`")
            continue
        if pt != en and jd.find_section(secs, [s["name"][other]]) is not None and jd.find_section(secs, [expected]) is None:
            warnings.append(f"{name}: `## {s['name'][other]}` is in the other language - the configured one is {language} (`## {expected}`)")
        content = COMMENT_RE.sub("", sec).strip()
        if not content:
            errors.append(f"{name}: section `{expected}` is empty")
            continue
        na = bool(jd.NA_RE.search(content))
        if s.get("evidence") and mode == "as-is" and not na and not jd.evidence(content):
            errors.append(f"{name}: section `{expected}` without `path:line` evidence (or `N/A because ...`)")
        if s.get("diagram") and not na:
            imgs = IMAGE_RE.findall(content)
            if not imgs:
                errors.append(f"{name}: section `{expected}` without a diagram (`![...](assets/<file>.png)`) or `N/A because ...`")
        if s.get("ids"):
            prefix = s["ids"]
            ids = [i for i in jd.defined_ids(content)]
            bad = [i for i in ids if not i.startswith(prefix + "-")]
            if bad:
                errors.append(f"{name}: section `{expected}` with IDs of another prefix ({', '.join(bad[:5])}) - use {prefix}-NNN")
            dup = sorted({i for i in ids if ids.count(i) > 1})
            if dup:
                errors.append(f"{name}: duplicated IDs in `{expected}`: {', '.join(dup)}")
            if not ids and not na:
                warnings.append(f"{name}: section `{expected}` without a table of {prefix}-NNN IDs in the first column")
        if s.get("explains") and not na:
            labels = s.get("fields") or []
            blocks = explained_blocks(content, s["explains"])
            for rid, block in blocks.items():
                low = block.lower()
                if not COMMENT_RE.sub("", block).strip():
                    errors.append(f"{name}: {rid} has an empty block in `{expected}`")
                    continue
                lacking = [f[i_lang] for f in labels if not any("**" + x.lower() in low for x in f)]
                if lacking:
                    errors.append(f"{name}: {rid} without {', '.join('**' + x + '**' for x in lacking)} in `{expected}`")

    if pkg.get("plain"):
        for kind, found in plain_issues(body).items():
            errors.append(f"{name}: {kind} in a plain-language document ({', '.join(found[:5])}"
                          f"{' ...' if len(found) > 5 else ''}) - write it in business language; the technical detail "
                          f"and the evidence live in {pkg.get('follows') or 'the technical packages'}")

    for href in IMAGE_RE.findall(body) + LINK_RE.findall(body):
        if re.match(r"^[a-z]+:", href):
            continue
        target = _local_target(doc_dir, href)
        if target and not os.path.exists(target):
            errors.append(f"{name}: link to `{href}` that does not exist ({target})")

    if mode == "as-is" and root:
        for f, a, b in jd.evidence(body):
            p = os.path.join(root, f.replace("/", os.sep))
            n = _file_lines(p, line_cache, root, f, commit)
            if n is None:
                errors.append(f"{name}: evidence `{f}:{a}` - file not found in {root}"
                              + (f" at commit {commit[:12]}" if commit else ""))
            elif b > n or a < 1 or b < a:
                errors.append(f"{name}: evidence `{f}:{a}{'-' + str(b) if b != a else ''}` - the file has {n} line(s)")
    return errors, warnings


def run(args):
    dp = jd.resolve(args.root, args.company, args.project, args.language)
    mode = args.mode
    targets = []
    wanted = {p.strip().upper() for p in args.package.split(",")} if args.package else None
    for pkg in jd.packages(mode, service=False):
        if args.service:
            break
        if wanted and pkg["id"] not in wanted and pkg["slug"].upper() not in wanted:
            continue
        if wanted or jd.exists(dp, pkg):
            targets.append((pkg, None, jd.latest_path(dp, pkg)))
    if mode == "to-be":
        svcs = [args.service] if args.service else ([] if wanted and not any(w.startswith("S") for w in wanted) else dp.services())
        for svc in svcs:
            for pkg in jd.packages(mode, service=True):
                if wanted and pkg["id"] not in wanted and pkg["slug"].upper() not in wanted and not args.service:
                    continue
                targets.append((pkg, svc, jd.latest_path(dp, pkg, svc)))
    if not targets:
        print(f"validate_docs: no {mode} document in {dp.mode_dir(mode)} - create them with `jarvis_docs.py path <package> --mode {mode} --write`")
        return 1
    errors, warnings, cache = [], [], {}
    pin = jd.pinned_commit(dp, mode)
    sources = jd._read_json(os.path.join(dp.mode_dir(mode), jd.SOURCES_FILE), {})
    if pin:
        print(f"  evidence checked at the pinned commit {pin[:12]} (not the checkout)")
    for pkg, svc, path in targets:
        rec = sources.get(jd.source_key(pkg, svc)) or {}
        commit = pin or (rec.get("commit") if rec.get("pinned") else None)
        e, w = check_doc(pkg, path, mode, dp.root, dp.language, svc, args.approved, cache, commit)
        if pkg.get("follows"):
            e2, w2 = check_explained(dp, pkg, path, mode, dp.language)
            e, w = e + e2, w + w2
        errors += e
        warnings += w
        print(f"  {'FAIL' if e else 'ok  '} {pkg['id']:<4} {(svc + '/' if svc else '') + pkg['slug']:<28} {path}")
    # IDs unique across the mode (a BR-012 defined in two packages is ambiguous for the traceability)
    seen = {}
    for pkg, svc, path in targets:
        if os.path.isfile(path) and not pkg.get("plain"):
            for i in set(jd.defined_ids(jd.read(path))):
                seen.setdefault(i, []).append(f"{svc + '/' if svc else ''}{pkg['id']}")
    for i, where in sorted(seen.items()):
        if len(where) > 1 and not i.startswith(("EV-", "SVC-")):
            warnings.append(f"ID {i} defined in {', '.join(where)} - define it once and cite it elsewhere")
    if args.coverage and mode == "as-is":
        missing = coverage(dp, dp.root)
        for kind, nm, where in missing:
            msg = f"coverage: {kind[:-1]} `{nm}` ({where}) is not mentioned in any As-Is package (expected in {COVERAGE_TARGETS[kind][0]} - {COVERAGE_TARGETS[kind][1]})"
            (errors if args.strict_coverage else warnings).append(msg)
        print(f"  coverage: {len(missing)} item(s) of the code inventory not documented")
    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")
    print(f"\nvalidate_docs {mode}: {len(errors)} error(s), {len(warnings)} warning(s) in {len(targets)} document(s)")
    return 1 if errors else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="validate_docs.py", description="Gate of the jarvis-docs documents.")
    ap.add_argument("mode", choices=jd.MODES)
    ap.add_argument("--package", default=None, help="comma-separated ids or slugs (default: every existing document)")
    ap.add_argument("--service", default=None, help="only the documents of one service (to-be)")
    ap.add_argument("--approved", action="store_true", help="also require status: approved (before publishing)")
    ap.add_argument("--coverage", action="store_true", help="routes, tables and jobs of the code not documented (as-is)")
    ap.add_argument("--strict-coverage", action="store_true", help="coverage gaps are errors")
    ap.add_argument("--root", default=".")
    ap.add_argument("--company", default=None)
    ap.add_argument("--project", default=None)
    ap.add_argument("--language", default=None)
    args = ap.parse_args(argv)
    try:
        return run(args)
    except (jd.DocsError, jp.PathError) as e:
        print(f"validate_docs: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
