#!/usr/bin/env python3
"""
jarvis_docs.py - support of the jarvis-docs skill: packages, paths, runs, skeleton, sources and traceability.

The jarvis-docs flow documents a system as a whole (As-Is: what exists; To-Be: what is designed and then delivered),
independently of jarvis-dev. The documents live OUTSIDE the repository, in the documentation directory of the
configuration file, and are written in the configured language (Portuguese structure for `pt*`, English for any
other; English when nothing is set):

  <docs.dir>/                       # `docs.dir` of the configuration file; null = <folder of the config file>/docs
  └── <Group or Company>/<Project>/
      ├── as-is/
      │   ├── runs.json             # runs of the mode (N of the _vN versions; the open one)
      │   ├── .sources.json         # per package: commit and hash of each file cited as evidence (staleness, sync)
      │   ├── publish.json          # where each package was published (Confluence page ids) - publish_docs.py
      │   ├── architecture_v1.md    # one file per package (docs_catalog.json), versioned per run
      │   ├── ...
      │   ├── assets/               # PNG diagrams and attached files (openapi.yaml, asyncapi.yaml)
      │   └── published/            # last local publication: the latest versions without the suffix + index.md
      └── to-be/
          ├── (same files)
          └── services/<service>/   # service-spec_vN.md and runbook_vN.md of each microservice (+ assets/)

Nothing is written to the repository, except the optional copy (`docs.repo_copy`, command `copy-to-repo`), which
never commits.

Usage (always --company <id> when there is a company; --root <repository> when the cwd is somewhere else):
  jarvis_docs.py config                               documentation directory, project, language, repository copy
  jarvis_docs.py catalog [--mode as-is|to-be] [--json]  packages and sections (the language of the company)
  jarvis_docs.py start --mode <m> [--commit <sha>]    opens (or resumes) the run N of the mode; --commit pins the run to the
                                                      documented commit (stamp, hashes and the gate use it instead of
                                                      the checkout) - for a checkout that is not the documented code
  jarvis_docs.py path <package> --mode <m> [--service <s>] [--write]
                                                      latest version; --write: this run's version (copy of the latest,
                                                      or the skeleton when the package does not exist yet)
  jarvis_docs.py tasks --mode <m> [--packages D1,D4|all] [--service <s>]...
                                                      Tasks stage: writes the run's tasks_vN.md in the artifacts
                                                      (<artifacts>/<Project>/Plan/docs-<m>/) - one task per document, in
                                                      the waves; `path --write` and `stamp` check its boxes (dashboard)
  jarvis_docs.py status --mode <m>                    packages: version, status, staleness; warns when the checkout does not
                                                      contain the documented commit (branch diverged)
  jarvis_docs.py stamp <package|all> --mode <m> [--service <s>]
                                                      writes updated_at/source_commit and the hash of the cited files
  jarvis_docs.py approve <package|all> --mode <m> --by "<who>"   status: approved (after the user's approval)
  jarvis_docs.py sync-plan --mode <m> [--range A..B] [--json]   packages affected by the code changed since the stamp
  jarvis_docs.py trace [--json]                       migration status + traceability matrix As-Is -> To-Be (package T8)
  jarvis_docs.py copy-to-repo --mode <m> [--force]    copies the latest versions to <repo>/<docs.repo_copy.path>/<m>/
  jarvis_docs.py finish --mode <m>                    closes the run

Standard library only. Exit codes: 0 ok, 1 check failed / nothing to do, 2 usage or configuration error.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jarvis_paths as jp  # noqa: E402

CATALOG_FILE = os.path.join(HERE, "docs_catalog.json")
ENV_DOCS_DIR = "JARVIS_DOCS_DIR"
MODES = ("as-is", "to-be")
SERVICES_DIR = "services"
ASSETS_DIR = "assets"
PUBLISHED_DIR = "published"
RUNS_FILE = "runs.json"
SOURCES_FILE = ".sources.json"
DEFAULT_REPO_COPY_PATH = "docs"
FILL_MARK = "<!-- fill:"
STATUSES = ("draft", "approved")
SERVICE_STATUSES = ("planned", "in-progress", "delivered")

# `path:line` or `path:line-line` in backticks: the evidence of an As-Is statement (relative to the repository root).
EVIDENCE_RE = re.compile(r"`([A-Za-z0-9_.\-/\\]+?\.[A-Za-z0-9_]+):(\d+)(?:-(\d+))?`")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FRONT_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)
NA_RE = re.compile(r"^\s*(?:N/A|n/a)\s+(?:because|porque)\b", re.M)
ID_CELL_RE = re.compile(r"^\|\s*\**`?([A-Z]{2,4}-\d{3,})`?\**\s*\|")
SLUG_RE = re.compile(r"[^a-z0-9]+")


class DocsError(Exception):
    pass


# --------------------------------------------------------------------------- catalog

_CATALOG = None


def catalog():
    global _CATALOG
    if _CATALOG is None:
        with open(CATALOG_FILE, encoding="utf-8") as f:
            _CATALOG = json.load(f)
    return _CATALOG


def is_pt(language):
    return str(language or "").lower().startswith("pt")


def li(language):
    """Index of the [Portuguese, English] pairs for the language."""
    return 0 if is_pt(language) else 1


def packages(mode=None, service=None):
    """Packages of the mode; service=True only the per-service ones, False only the ecosystem ones, None all."""
    out = []
    for p in catalog()["packages"]:
        if mode and p["mode"] != mode:
            continue
        if service is not None and bool(p.get("service")) != bool(service):
            continue
        out.append(p)
    return out


def package(ref, mode=None):
    """Package by id (D1, T5, S1) or slug (architecture, service-spec)."""
    ref = str(ref or "").strip()
    for p in catalog()["packages"]:
        if (p["id"].lower() == ref.lower() or p["slug"] == ref.lower()) and (not mode or p["mode"] == mode):
            return p
    raise DocsError(f"unknown package '{ref}'" + (f" in {mode}" if mode else "") + ": use "
                    + ", ".join(f"{p['id']} ({p['slug']})" for p in packages(mode)))


def section_names(pkg):
    """All accepted names of the required sections: [(pt, en, section)]."""
    return [(s["name"][0], s["name"][1], s) for s in pkg["sections"]]


def title(pkg, language, service=None):
    t = pkg["title"][li(language)]
    return f"{t}: {service}" if service else t


def mode_title(mode, language):
    return catalog()["modes"][mode]["title"][li(language)]


def topic_title(mode, language):
    return catalog()["modes"][mode]["topic"][li(language)]


def service_slug(name):
    s = SLUG_RE.sub("-", str(name or "").lower()).strip("-")
    if not s:
        raise DocsError("empty service name")
    return s


# --------------------------------------------------------------------------- configuration and paths

def _config():
    """(path of the configuration file or None, configuration dict)."""
    import jarvis_company
    try:
        path, cfg, _ = jarvis_company.load()
        return path, cfg
    except jarvis_company.ConfigError:
        return None, {}


def docs_settings():
    """Settings of the `docs` block: dir (resolved), repo_copy {enabled, path}, config_path."""
    path, cfg = _config()
    block = cfg.get("docs") if isinstance(cfg.get("docs"), dict) else {}
    d = os.environ.get(ENV_DOCS_DIR, "").strip() or str(block.get("dir") or "").strip().strip('"')
    if not d:
        if not path:
            raise DocsError("documentation directory not configured: set `docs.dir` in the configuration file "
                            "(<install.project_dir>/jarvis.config.json) or run `python setups/setup.py`")
        d = os.path.join(os.path.dirname(path), "docs")
    rc = block.get("repo_copy") if isinstance(block.get("repo_copy"), dict) else {}
    return {
        "dir": os.path.abspath(os.path.expanduser(d)),
        "repo_copy": {"enabled": rc.get("enabled") is True,
                      "path": str(rc.get("path") or "").strip() or DEFAULT_REPO_COPY_PATH},
        "config_path": path,
    }


class DocPaths:
    def __init__(self, base, project, group, language, root):
        self.base = base
        self.project = project
        self.group = group
        self.language = language
        self.root = root
        self.company = None
        self.project_dir = os.path.join(base, group, project) if group else os.path.join(base, project)

    def mode_dir(self, mode, service=None):
        d = os.path.join(self.project_dir, mode)
        return os.path.join(d, SERVICES_DIR, service_slug(service)) if service else d

    def assets(self, mode, service=None):
        return os.path.join(self.mode_dir(mode, service), ASSETS_DIR)

    def services(self):
        d = os.path.join(self.mode_dir("to-be"), SERVICES_DIR)
        try:
            return sorted(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))
        except OSError:
            return []

    def as_dict(self):
        return {"base": self.base, "group": self.group or "(none)", "project": self.project,
                "project_dir": self.project_dir, "language": self.language, "root": self.root}


def resolve(root=".", company=None, project=None, language=None):
    """Documentation paths of the project: <docs.dir>/<group or company>/<project>."""
    settings = docs_settings()
    root = os.path.abspath(root or ".")
    company = (company or os.environ.get(jp.ENV_COMPANY, "")).strip()
    project = project or os.environ.get(jp.ENV_PROJECT, "").strip() or jp.detect_project(root)
    group = ""
    try:
        group = jp.resolve(root=root, project=project, company=company or None).group
    except jp.PathError:
        group = ""
    if not group and company:
        try:
            info = jp.company_info(company)
            group = info.get("group") or info.get("name") or company
        except jp.PathError as e:
            raise DocsError(str(e))
    lang = jp.resolve_language(company or None, language)
    dp = DocPaths(settings["dir"], jp._sanitize(project), group, lang, root)
    dp.company = company or None  # the artifacts of the company hold the run's tasks.md (tasks_dir)
    return dp


# --------------------------------------------------------------------------- runs

def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def git(root, *args):
    try:
        r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def git_blob(root, commit, path):
    """Bytes of <path> at <commit> (`git show <commit>:<path>`), or None when it does not exist there."""
    try:
        r = subprocess.run(["git", "-C", root, "show", f"{commit}:{path.replace(os.sep, '/')}"], capture_output=True,
                           timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def resolve_commit(root, ref):
    """Full SHA of a commit reference, or DocsError."""
    sha = git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if not sha:
        raise DocsError(f"commit '{ref}' not found in {root}")
    return sha


def runs(dp, mode):
    return _read_json(os.path.join(dp.mode_dir(mode), RUNS_FILE), {"runs": [], "open": None})


def start_run(dp, mode, commit=None):
    """Opens run N (or returns the open one): {"n", "started", "commit", "pinned", "resumed"}.

    commit: pins the run to the documented commit (`pinned: true`) - stamp, the hashes of the cited files and the
    evidence check of the gate read the code at that commit (git show) instead of the checkout. An open run not pinned
    yet is pinned by it; an open run pinned to another commit is an error (finish it first)."""
    path = os.path.join(dp.mode_dir(mode), RUNS_FILE)
    data = runs(dp, mode)
    sha = resolve_commit(dp.root, commit) if commit else None
    if data.get("open"):
        cur = next((r for r in data["runs"] if r["n"] == data["open"]), None)
        if cur:
            if sha and cur.get("pinned") and cur.get("commit") != sha:
                raise DocsError(f"run {cur['n']} of {mode} is pinned to {str(cur['commit'])[:12]}: finish it "
                                f"(`jarvis_docs.py finish --mode {mode}`) before pinning another commit")
            if sha and not cur.get("pinned"):
                cur.update(commit=sha, pinned=True)
                _write_json(path, data)
            return dict(cur, resumed=True)
    n = max([r["n"] for r in data["runs"]] + [0]) + 1
    run = {"n": n, "started": _now(), "finished": None, "commit": sha or git(dp.root, "rev-parse", "HEAD")}
    if sha:
        run["pinned"] = True
    data["runs"].append(run)
    data["open"] = n
    _write_json(path, data)
    return dict(run, resumed=False)


def pinned_commit(dp, mode):
    """Commit the open run is pinned to, or None (no open run, or not pinned: the checkout is the documented code)."""
    data = runs(dp, mode)
    cur = next((r for r in data.get("runs") or [] if r.get("n") == data.get("open")), None)
    return cur.get("commit") if cur and cur.get("pinned") else None


def documented_commit(dp, mode):
    """Commit of the latest stamp of the mode (.sources.json), or None."""
    recs = [r for r in _read_json(os.path.join(dp.mode_dir(mode), SOURCES_FILE), {}).values()
            if isinstance(r, dict) and r.get("commit")]
    if not recs:
        return None
    return max(recs, key=lambda r: _when(r.get("stamped_at")) or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc))["commit"]


def divergence(dp, mode):
    """{"documented", "head", "branch", "ahead", "behind"} when the checkout does NOT contain the documented commit (the
    branch diverged, or it is an older one) - the documentation then describes code that is not checked out; else None."""
    doc = documented_commit(dp, mode)
    head = git(dp.root, "rev-parse", "HEAD")
    if not doc or not head or doc == head:
        return None
    if git(dp.root, "merge-base", "--is-ancestor", doc, "HEAD") is not None:
        return None  # HEAD contains it: normal evolution, the sync handles it
    return {"documented": doc, "head": head, "branch": git(dp.root, "branch", "--show-current") or "(detached)",
            "ahead": int(git(dp.root, "rev-list", "--count", f"{doc}..HEAD") or 0),
            "behind": int(git(dp.root, "rev-list", "--count", f"HEAD..{doc}") or 0)}


def divergence_text(d, mode):
    return (f"WARNING: the checkout ({d['branch']} {d['head'][:7]}) does not contain the documented commit "
            f"{d['documented'][:7]} ({d['ahead']} commit(s) ahead, {d['behind']} behind) - the {mode} documents describe "
            f"code that is not checked out. Ask: pin the run to it (`jarvis_docs.py start --mode {mode} --commit "
            f"{d['documented'][:12]}`) or update the documentation to this branch (sync)")


def current_run(dp, mode):
    data = runs(dp, mode)
    if not data.get("open"):
        raise DocsError(f"no open run in {mode}: run `jarvis_docs.py start --mode {mode}` first")
    return data["open"]


def finish_run(dp, mode):
    path = os.path.join(dp.mode_dir(mode), RUNS_FILE)
    data = runs(dp, mode)
    n = data.get("open")
    if not n:
        return None
    for r in data["runs"]:
        if r["n"] == n:
            r["finished"] = _now()
    data["open"] = None
    _write_json(path, data)
    return n


# --------------------------------------------------------------------------- documents

def filename(pkg):
    return pkg["slug"] + ".md"


def _check_service(pkg, service):
    if pkg.get("service") and not service:
        raise DocsError(f"{pkg['id']} ({pkg['slug']}) is per service: pass --service <name>")
    if service and not pkg.get("service"):
        raise DocsError(f"{pkg['id']} ({pkg['slug']}) is not per service: drop --service")


def latest_path(dp, pkg, service=None):
    _check_service(pkg, service)
    return jp.latest(dp.mode_dir(pkg["mode"], service), filename(pkg))


def exists(dp, pkg, service=None):
    return bool(jp.versions(dp.mode_dir(pkg["mode"], service), filename(pkg)))


def skeleton(pkg, language, project, service=None):
    """New package document: front matter, title and the required sections with the fill markers."""
    i = li(language)
    lines = ["---", f"package: {pkg['id']}", f"mode: {pkg['mode']}"]
    if service:
        lines += [f"service: {service}", "service_status: planned", "wave: "]
    lines += [f"language: {language}", "status: draft", f"generated_at: {_now()}", "updated_at: ",
              "source_commit: ", "---", "", f"# {title(pkg, language, service)} - {project}", ""]
    for s in pkg["sections"]:
        lines += [f"## {s['name'][i]}", "", f"{FILL_MARK} {s['hint']}"
                  + (" - in plain business language: no code, file paths, field names, routes or status codes"
                     if pkg.get("plain") else "")
                  + (" - with `path:line` evidence" if s.get("evidence") and pkg["mode"] == "as-is" else "")
                  + (" - with a diagram (PNG in assets/)" if s.get("diagram") else "") + " -->", ""]
    return "\n".join(lines)


def write_path(dp, pkg, service=None):
    """Path of this run's version: copy of the latest earlier version, or the skeleton for a new package. Checks the
    first box (document opened for writing) of the package's task in the run's tasks.md - the dashboard shows it running."""
    _check_service(pkg, service)
    n = current_run(dp, pkg["mode"])
    directory = dp.mode_dir(pkg["mode"], service)
    target = jp.doc_for_write(directory, filename(pkg), n)
    if not os.path.exists(target):
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(skeleton(pkg, dp.language, dp.project, service))
    os.makedirs(dp.assets(pkg["mode"], service), exist_ok=True)
    check_task(dp, pkg, service, BOX_OPENED)
    return target


def run_doc_path(dp, pkg, n, service=None):
    """Path of version N of the package (without creating it)."""
    directory = dp.mode_dir(pkg["mode"], service)
    return os.path.join(directory, jp.versioned_name(jp.file_name(directory, filename(pkg), write=True), n))


# --------------------------------------------------------------------------- tasks (one per document of the run)

# The Tasks stage of the flow: tasks_vN.md (N = the run) lists the documents the run generates, one task per package
# (per service for S1/S2), grouped in the waves of the Generation. It lives in the artifacts of the company
# (<artifacts>/<Project>/Plan/docs-<mode>/), next to the run's statistics, where the dashboard reads it - never in the
# documentation directory (it is not a document). Each task has two boxes, checked by this script: `path --write`
# (document opened for writing - the dashboard shows the task running) and `stamp` (written and stamped - finished).
TASKS_FILE = "tasks.md"
BOX_OPENED, BOX_STAMPED = 0, 1
WAVES = {
    "as-is": [(["D2"], ["Descoberta", "Discovery"]),
              (["D1", "D3", "D7", "D8", "D9", "D10", "D11"], ["Pacotes independentes", "Independent packages"]),
              (["D4", "D5", "D6"], ["Dependem do domínio e dos dados (D3, D7)", "Need the domain and the data (D3, D7)"]),
              (["D12"], ["Explica as regras em linguagem de negócio (D4, D5, D6)",
                         "Explains the rules in business language (needs D4, D5, D6)"])],
    "to-be": [(["T1", "T2"], ["Alvo", "Target"]),
              (["T3", "T4", "T5", "T6", "T7", "S1", "S2"], ["Desenho e serviços", "Design and services"]),
              (["T8"], ["Rastreabilidade", "Traceability"])],
}
TASK_LABELS = {
    "title": ["Tasks - documentação {mode} - {project} (execução {n})", "Tasks - {mode} documentation - {project} (run {n})"],
    "intro": ["Uma task por documento desta execução, nas ondas da Geração (pacotes da mesma onda rodam em paralelo). "
              "As caixas são marcadas pelo `jarvis_docs.py`: `path --write` (documento aberto) e `stamp` (escrito e "
              "carimbado).",
              "One task per document of this run, in the waves of the Generation (packages of the same wave run in "
              "parallel). The boxes are checked by `jarvis_docs.py`: `path --write` (document opened) and `stamp` "
              "(written and stamped)."],
    "plan": ["Plano de execução", "Execution Plan"],
    "phase": ["Fase", "Phase"],
    "tasks": ["Tasks", "Tasks"],
    "package": ["Pacote", "Package"],
    "agents": ["Agentes", "Agents"],
    "script": ["script `jarvis_docs.py trace`", "script `jarvis_docs.py trace`"],
    "wave": ["Onda", "Wave"],
    "service": ["Serviço", "Service"],
    "document": ["Documento", "Document"],
    "sections": ["Seções", "Sections"],
    "done_when": ["Concluída quando:", "Done when:"],
    "opened": ["Documento aberto para escrita", "Document opened for writing"],
    "stamped": ["Documento escrito e carimbado", "Document written and stamped"],
}


def _tl(key, language, **fields):
    return TASK_LABELS[key][li(language)].format(**fields)


def task_id(pkg, service=None):
    """Task ID of a document: the package ID, plus the service slug for the per-service packages (S1-orders)."""
    return f"{pkg['id']}-{service_slug(service)}" if service else pkg["id"]


def tasks_dir(dp, mode):
    """<artifacts>/<Project>/Plan/docs-<mode>/ - the folder of the run's statistics (stats.py bind docs-<mode>)."""
    company = os.environ.get(jp.ENV_COMPANY, "").strip() or None
    paths = jp.resolve(root=dp.root, project=dp.project, company=dp.company or company)
    return paths.task(f"docs-{mode}")


DOCS_POINTER = "docs.json"  # stats.py reads it: the dashboard lists and serves the documents from this directory


def write_pointer(dp, mode):
    """Plan/docs-<mode>/docs.json in the artifacts: where the documents of the mode live (and their language), for the
    dashboard's list of artifacts. Best effort - without an artifacts directory it does nothing."""
    try:
        path = os.path.join(tasks_dir(dp, mode), DOCS_POINTER)
        _write_json(path, {"mode": mode, "dir": dp.mode_dir(mode), "project_dir": dp.project_dir, "language": dp.language})
        return path
    except (jp.PathError, OSError):
        return None


def tasks_path(dp, mode, n=None):
    """tasks_vN.md of the run N (the open run by default)."""
    return os.path.join(tasks_dir(dp, mode), jp.versioned_name(TASKS_FILE, n or current_run(dp, mode)))


def select_tasks(mode, selection=None, services=None):
    """[(pkg, service)] in the order of the waves. selection: package IDs (None or 'all' = every package of the mode);
    services: the services of S1/S2 (To-Be) - a per-service package selected without services is an error."""
    services = [s for s in (services or []) if str(s).strip()]
    wanted = None
    if selection and str(selection).strip().lower() != "all":
        wanted = {package(x.strip(), mode)["id"] for x in str(selection).split(",") if x.strip()}
    out = []
    for ids, _ in WAVES[mode]:
        for pid in ids:
            pkg = package(pid, mode)
            if wanted is not None and pid not in wanted:
                continue
            if pkg.get("service"):
                if not services:
                    if wanted is not None:
                        raise DocsError(f"{pid} is per service: pass --service <name> (one or more)")
                    continue
                out += [(pkg, s) for s in services]
            else:
                out.append((pkg, None))
    if not out:
        raise DocsError("no package selected")
    return out


def _stamped_in_run(dp, pkg, service, started):
    rec = _read_json(os.path.join(dp.mode_dir(pkg["mode"]), SOURCES_FILE), {}).get(source_key(pkg, service)) or {}
    try:
        return bool(rec.get("stamped_at")) and (not started or datetime.datetime.fromisoformat(rec["stamped_at"])
                                                >= datetime.datetime.fromisoformat(started))
    except ValueError:
        return False


def _existing_boxes(path):
    """{task ID: [checked, ...]} of an existing tasks file (re-running `tasks` keeps what was already done)."""
    out, cur = {}, None
    try:
        lines = read(path).splitlines()
    except OSError:
        return out
    for ln in lines:
        m = re.match(r"^#{2,4}\s+([DTS]\d+(?:-[a-z0-9-]+)?)\s*:", ln.strip())
        if m:
            cur = out.setdefault(m.group(1), [])
            continue
        if ln.startswith("#"):
            cur = None
            continue
        b = re.match(r"^\s*[-*]\s+\[([ xX])\]", ln)
        if b and cur is not None:
            cur.append(b.group(1).lower() == "x")
    return out


def write_tasks(dp, mode, selection=None, services=None):
    """Writes the run's tasks_vN.md (the Tasks stage). A package whose document of this run already exists starts with
    the first box checked; already stamped in this run, with both. Returns (path, [task IDs])."""
    n = current_run(dp, mode)
    run = next((r for r in runs(dp, mode)["runs"] if r["n"] == n), {})
    chosen = select_tasks(mode, selection, services)
    lang = dp.language
    path = tasks_path(dp, mode, n)
    previous = _existing_boxes(path)
    by_wave = []
    for w, (ids, name) in enumerate(WAVES[mode], 1):
        items = [(p, s) for p, s in chosen if p["id"] in ids]
        if items:
            by_wave.append((w, name[li(lang)], items))
    lines = ["---", f"mode: {mode}", f"run: {n}", f"project: {dp.project}", f"language: {lang}",
             f"generated_at: {_now()}", "---", "",
             f"# {_tl('title', lang, mode=mode_title(mode, lang), project=dp.project, n=n)}", "",
             _tl("intro", lang), "", f"## {_tl('plan', lang)}", ""]
    for w, name, items in by_wave:
        lines += [f"### {_tl('phase', lang)} {w}: {name}", "", " · ".join(task_id(p, s) for p, s in items), ""]
    lines += [f"## {_tl('tasks', lang)}", ""]
    ids = []
    for w, name, items in by_wave:
        for pkg, svc in items:
            tid = task_id(pkg, svc)
            ids.append(tid)
            doc = run_doc_path(dp, pkg, n, svc)
            opened = os.path.isfile(doc)
            stamped = opened and _stamped_in_run(dp, pkg, svc, run.get("started"))
            prev = previous.get(tid) or []
            opened = opened or (len(prev) > BOX_OPENED and prev[BOX_OPENED])
            stamped = stamped or (len(prev) > BOX_STAMPED and prev[BOX_STAMPED])
            agents = ", ".join(f"`{a}`" for a in pkg["agents"]) or _tl("script", lang)
            svc_arg = f" --service {svc}" if svc else ""
            lines += [f"### {tid}: {title(pkg, lang, svc)}", "",
                      f"- **{_tl('package', lang)}:** {pkg['id']} · **{_tl('agents', lang)}:** {agents}",
                      f"- **{_tl('wave', lang)}:** {w} - {name}"]
            if svc:
                lines.append(f"- **{_tl('service', lang)}:** {svc}")
            lines += [f"- **{_tl('document', lang)}:** `{doc}`",
                      f"- **{_tl('sections', lang)}:** " + " · ".join(s["name"][li(lang)] for s in pkg["sections"]),
                      "", _tl("done_when", lang),
                      f"- [{'x' if opened or stamped else ' '}] {_tl('opened', lang)} "
                      f"(`jarvis_docs.py path {pkg['id']} --mode {mode}{svc_arg} --write`)",
                      f"- [{'x' if stamped else ' '}] {_tl('stamped', lang)} "
                      f"(`jarvis_docs.py stamp {pkg['id']} --mode {mode}{svc_arg}`)", ""]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_text(path, "\n".join(lines))
    write_pointer(dp, mode)
    return path, ids


def check_task(dp, pkg, service, box):
    """Checks box `box` (and the ones before it) of the package's task in the open run's tasks.md. Without a tasks file
    (run opened before the Tasks stage, or no artifacts directory) it does nothing - the documents never depend on it."""
    try:
        path = tasks_path(dp, pkg["mode"])
    except (DocsError, jp.PathError):
        return False
    if not os.path.isfile(path):
        return False
    tid = task_id(pkg, service)
    head = re.compile(r"^#{2,4}\s+" + re.escape(tid) + r"\s*:", re.IGNORECASE)
    with jp._DirLock(path + ".lock"):
        lines = read(path).split("\n")
        inside, k, changed = False, 0, False
        for i, ln in enumerate(lines):
            if head.match(ln.strip()):
                inside, k = True, 0
                continue
            if inside and ln.startswith("#"):
                break
            if inside and re.match(r"^\s*[-*]\s+\[[ xX]\]", ln):
                if k <= box and re.match(r"^\s*[-*]\s+\[ \]", ln):
                    lines[i] = re.sub(r"\[ \]", "[x]", ln, count=1)
                    changed = True
                k += 1
        if changed:
            write_text(path, "\n".join(lines))
    return changed


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def front_matter(text):
    m = FRONT_RE.match(text)
    out = {}
    if m:
        for ln in m.group(1).splitlines():
            k, sep, v = ln.partition(":")
            if sep:
                out[k.strip()] = v.strip()
    return out


def set_front(text, values):
    """Text with the front matter keys set (added at the end when missing)."""
    m = FRONT_RE.match(text)
    if not m:
        head = "\n".join(f"{k}: {v}" for k, v in values.items())
        return f"---\n{head}\n---\n\n" + text
    lines = m.group(1).splitlines()
    seen = set()
    for idx, ln in enumerate(lines):
        k = ln.partition(":")[0].strip()
        if k in values:
            lines[idx] = f"{k}: {values[k]}"
            seen.add(k)
    lines += [f"{k}: {v}" for k, v in values.items() if k not in seen]
    return "---\n" + "\n".join(lines) + "\n---\n" + text[m.end():]


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def evidence(text):
    """[(path, line_start, line_end)] cited in the text (outside fenced code)."""
    out, fence = [], False
    for ln in text.splitlines():
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        for m in EVIDENCE_RE.finditer(ln):
            a = int(m.group(2))
            out.append((m.group(1).replace("\\", "/"), a, int(m.group(3) or a)))
    return out


def sections(text):
    """{heading text: body} of the `##` sections (the body stops at the next `#`/`##` heading)."""
    out, cur, buf, fence = {}, None, [], False
    for ln in text.splitlines():
        if ln.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else HEADING_RE.match(ln)
        if m and len(m.group(1)) <= 2:
            if cur is not None:
                out[cur] = "\n".join(buf)
            cur, buf = (m.group(2).strip() if len(m.group(1)) == 2 else None), []
            continue
        if cur is not None:
            buf.append(ln)
    if cur is not None:
        out[cur] = "\n".join(buf)
    return out


def find_section(secs, names):
    """Body of the section whose heading is one of the names (exact or followed by ` (`, ` -`, `:`), else None."""
    for head, body in secs.items():
        h = head.strip().lower()
        for n in names:
            n = n.lower()
            if h == n or h.startswith(n + " (") or h.startswith(n + " -") or h.startswith(n + ":") or h.startswith(n + " —"):
                return body
    return None


def all_docs(dp, mode):
    """[(pkg, service, path)] of the existing documents of the mode (latest versions)."""
    out = []
    for p in packages(mode, service=False):
        if exists(dp, p):
            out.append((p, None, latest_path(dp, p)))
    if mode == "to-be":
        for svc in dp.services():
            for p in packages(mode, service=True):
                if exists(dp, p, svc):
                    out.append((p, svc, latest_path(dp, p, svc)))
    return out


# --------------------------------------------------------------------------- sources (staleness and sync)

def sha1_bytes(data, norm=False):
    """SHA-1 of the bytes; norm: line endings normalized to LF (a blob of git and a CRLF checkout hash the same)."""
    if data is None:
        return None
    return hashlib.sha1(data.replace(b"\r\n", b"\n") if norm else data).hexdigest()


def sha1_file(path, norm=False):
    try:
        with open(path, "rb") as f:
            return sha1_bytes(f.read(), norm)
    except OSError:
        return None


def source_key(pkg, service=None):
    return f"{SERVICES_DIR}/{service_slug(service)}/{pkg['slug']}" if service else pkg["slug"]


def stamp(dp, pkg, service=None):
    """updated_at + source_commit in the front matter; hash of every cited file in .sources.json."""
    path = latest_path(dp, pkg, service)
    if not os.path.isfile(path):
        raise DocsError(f"{pkg['id']} has no document yet: {path}")
    text = read(path)
    files = sorted({e[0] for e in evidence(text)})
    pinned = pinned_commit(dp, pkg["mode"])
    head = pinned or git(dp.root, "rev-parse", "HEAD") or ""
    if pinned:  # the documented code is the pinned commit, not the checkout
        hashes = {f: sha1_bytes(git_blob(dp.root, pinned, f), norm=True) for f in files}
    else:
        hashes = {f: sha1_file(os.path.join(dp.root, f), norm=True) for f in files}
    write_text(path, set_front(text, {"updated_at": _now(), "source_commit": head}))
    spath = os.path.join(dp.mode_dir(pkg["mode"]), SOURCES_FILE)
    data = _read_json(spath, {})
    data[source_key(pkg, service)] = {"commit": head, "stamped_at": _now(), "files": hashes, "norm": True}
    if pinned:
        data[source_key(pkg, service)]["pinned"] = True
    _write_json(spath, data)
    check_task(dp, pkg, service, BOX_STAMPED)  # the task of the document is finished on the dashboard
    return path, len(files)


# Path patterns -> packages the change can affect (As-Is). Ordered; a file may hit several categories.
CATEGORIES = [
    ("data", re.compile(r"(^|/)(migrations?|db|database|sql|schema|entities|entity|models?|persistence|repositor(y|ies)|"
                        r"infrastructure/data)(/|$)|\.sql$|dbcontext|schema\.prisma$|\.edmx$", re.I), ["D7", "D3"]),
    ("api", re.compile(r"(^|/)(controllers?|routes?|handlers?|endpoints?|api|graphql|grpc)(/|$)|controller\.|\.proto$|"
                       r"openapi|swagger", re.I), ["D8", "D5"]),
    ("jobs", re.compile(r"(^|/)(jobs?|workers?|schedulers?|cron|tasks|background)(/|$)|job\.|worker\.|hostedservice|"
                        r"backgroundservice", re.I), ["D8", "D6"]),
    ("events", re.compile(r"(^|/)(events?|messag\w*|consumers?|producers?|subscribers?|publishers?|integration)(/|$)|"
                          r"kafka|rabbit|sqs|sns|servicebus|eventhub|masstransit|nservicebus", re.I), ["D8"]),
    ("auth", re.compile(r"auth|identity|security|permission|polic(y|ies)|roles?|jwt|oauth|claims", re.I), ["D9"]),
    ("tests", re.compile(r"(^|/)(tests?|specs?|__tests__|e2e|cypress)(/|$)|(_test|\.test|\.spec|tests?)\.\w+$", re.I), ["D11"]),
    ("infra", re.compile(r"dockerfile|docker-compose|(^|/)(k8s|kubernetes|helm|charts|terraform|infra|deploy\w*|"
                         r"\.github/workflows)(/|$)|\.tf$|\.bicep$|azure-pipelines|jenkinsfile|gitlab-ci", re.I), ["D1", "D10"]),
    ("domain", re.compile(r"(^|/)(domain|core|aggregates?|valueobjects?|services?|usecases?|application)(/|$)", re.I),
     ["D3", "D4", "D5"]),
    ("config", re.compile(r"appsettings|\.config$|application\.(ya?ml|properties)$|\.env\.example$|settings\.py$", re.I),
     ["D1", "D10"]),
]
CODE_EXT_RE = re.compile(r"\.(cs|vb|java|kt|go|py|ts|tsx|js|jsx|rb|php|scala|rs|cpp|c|h|sql|xml|json|ya?ml|proto)$", re.I)
TO_BE_CATEGORY = {"data": ["T2"], "api": ["T4"], "events": ["T4"], "jobs": ["T4"], "auth": [], "tests": ["T6"],
                  "infra": ["T7"], "domain": ["T2"], "config": ["T7"]}


def classify_path(path):
    return [name for name, rx, _ in CATEGORIES if rx.search(path.replace("\\", "/"))]


def changed_files(root, rng=None, since=None):
    """[(status, path)] changed in the range (A..B) or since the commit, plus uncommitted changes."""
    out = []
    spec = rng or (f"{since}..HEAD" if since else None)
    if spec:
        txt = git(root, "diff", "--name-status", "--no-renames", spec)
        if txt is None:
            raise DocsError(f"git diff {spec} failed in {root}")
        for ln in txt.splitlines():
            st, _, p = ln.partition("\t")
            if p:
                out.append((st.strip()[:1], p.strip()))
    if not rng:
        txt = git(root, "status", "--porcelain", "--untracked-files=all") or ""
        for ln in txt.splitlines():
            p = ln[3:].strip().strip('"')
            if p and not any(p == q for _, q in out):
                out.append(("?" if ln.startswith("??") else "M", p))
    return out


def _when(stamp_text):
    try:
        return datetime.datetime.fromisoformat(stamp_text) if stamp_text else None
    except (TypeError, ValueError):
        return None


def sync_plan(dp, mode, rng=None):
    """{package key: {"pkg", "service", "reasons": [...], "files": [...]}} of the documents the code changes affect."""
    spath = os.path.join(dp.mode_dir(mode), SOURCES_FILE)
    stored = _read_json(spath, {})
    docs = all_docs(dp, mode)
    plan = {}

    def hit(pkg, service, reason, f=None):
        k = source_key(pkg, service)
        e = plan.setdefault(k, {"package": pkg["id"], "slug": pkg["slug"], "service": service, "reasons": [], "files": []})
        if reason not in e["reasons"]:
            e["reasons"].append(reason)
        if f and f not in e["files"]:
            e["files"].append(f)

    commits = []
    for pkg, svc, _path in docs:
        rec = stored.get(source_key(pkg, svc))
        if not rec:
            hit(pkg, svc, "never stamped")
            continue
        if rec.get("commit"):
            commits.append(rec["commit"])
        for f, h in (rec.get("files") or {}).items():
            cur = sha1_file(os.path.join(dp.root, f), norm=bool(rec.get("norm")))
            if cur != h:
                hit(pkg, svc, "cited file changed" if cur else "cited file removed", f)
    since = None
    if not rng and commits:
        # the oldest stamp that is an ancestor of HEAD: everything after it may be undocumented
        for c in commits:
            if git(dp.root, "merge-base", "--is-ancestor", c, "HEAD") is not None:
                if since is None or git(dp.root, "merge-base", "--is-ancestor", c, since) is not None:
                    since = c
    by_id = {p["id"]: p for p in packages(mode)}
    services = dp.services() if mode == "to-be" else []
    for st, f in changed_files(dp.root, rng, since):
        cats = classify_path(f)
        if mode == "as-is":
            targets = {t for name, _rx, ts in CATEGORIES if name in cats for t in ts}
            if CODE_EXT_RE.search(f) and st in ("A", "D", "?"):
                targets.add("D2")  # a file added or removed changes the inventory
            for t in sorted(targets):
                if t in by_id and exists(dp, by_id[t]):
                    hit(by_id[t], None, f"{'/'.join(cats) or 'code'} changed", f)
        else:
            for t in sorted({t for c in cats for t in TO_BE_CATEGORY.get(c, [])}):
                if t in by_id and exists(dp, by_id[t]):
                    hit(by_id[t], None, f"{'/'.join(cats)} changed", f)
            low = f.lower().replace("\\", "/")
            for svc in services:
                if svc in low:
                    for p in packages("to-be", service=True):
                        if exists(dp, p, svc):
                            hit(p, svc, "service code changed", f)
            if "T8" in by_id and exists(dp, by_id["T8"]) and services:
                hit(by_id["T8"], None, "status may have changed")
    # a package that explains another one (D12 follows D4) is stale when that one is affected or was stamped after it
    for p in packages(mode, service=False):
        src = by_id.get(p.get("follows") or "")
        if not src or not exists(dp, p):
            continue
        if source_key(src) in plan:
            hit(p, None, f"{src['id']} ({src['slug']}) affected")
        mine = _when((stored.get(source_key(p)) or {}).get("stamped_at"))
        theirs = _when((stored.get(source_key(src)) or {}).get("stamped_at"))
        if mine and theirs and theirs > mine:
            hit(p, None, f"{src['id']} ({src['slug']}) updated after this document")
    return plan, since


# --------------------------------------------------------------------------- traceability (package T8)

def defined_ids(text):
    """IDs defined in the first column of the tables (PREFIX-NNN)."""
    out, fence = [], False
    for ln in text.splitlines():
        if ln.lstrip().startswith("```"):
            fence = not fence
        if not fence:
            m = ID_CELL_RE.match(ln.strip())
            if m:
                out.append(m.group(1))
    return out


def trace(dp):
    """{"services": [...], "matrix": [...]} - migration status and where each As-Is ID is covered in the To-Be."""
    asis = {}
    for pkg, _svc, path in all_docs(dp, "as-is"):
        if pkg.get("plain"):
            continue  # a plain-language package explains the IDs of another one; it defines none
        for i in defined_ids(read(path)):
            asis.setdefault(i, pkg["id"])
    tobe_docs = [(pkg, svc, read(path)) for pkg, svc, path in all_docs(dp, "to-be")]
    matrix = []
    for i, where in sorted(asis.items(), key=lambda kv: (kv[0].split("-")[0], int(kv[0].split("-")[1]))):
        rx = re.compile(r"\b" + re.escape(i) + r"\b")
        cov = [(f"{svc}/{pkg['slug']}" if svc else pkg["id"]) for pkg, svc, txt in tobe_docs
               if pkg["id"] != "T8" and rx.search(txt)]
        matrix.append({"id": i, "defined_in": where, "covered_by": cov})
    services = []
    for svc in dp.services():
        p = package("S1")
        st, wave = "", ""
        if exists(dp, p, svc):
            fm = front_matter(read(latest_path(dp, p, svc)))
            st, wave = fm.get("service_status", ""), fm.get("wave", "")
        services.append({"service": svc, "status": st or "planned", "wave": wave})
    return {"services": services, "matrix": matrix}


def trace_md(data, language):
    pt = is_pt(language)
    out = ["### " + ("Status da migração" if pt else "Migration status"), ""]
    out += ["| " + (" | ".join(["Serviço", "Status", "Onda"] if pt else ["Service", "Status", "Wave"])) + " |", "| --- | --- | --- |"]
    out += [f"| {s['service']} | {s['status']} | {s['wave'] or '-'} |" for s in data["services"]] or ["| - | - | - |"]
    out += ["", "### " + ("Matriz de rastreabilidade" if pt else "Traceability matrix"), ""]
    out += ["| " + (" | ".join(["ID As-Is", "Definido em", "Coberto em (To-Be)"] if pt else ["As-Is ID", "Defined in", "Covered in (To-Be)"]))
            + " |", "| --- | --- | --- |"]
    none = "não coberto" if pt else "not covered"
    out += [f"| {m['id']} | {m['defined_in']} | {', '.join(m['covered_by']) or '⚠ ' + none} |" for m in data["matrix"]]
    total = len(data["matrix"])
    cov = sum(1 for m in data["matrix"] if m["covered_by"])
    out += ["", (f"Cobertura: {cov}/{total} IDs do As-Is citados no To-Be." if pt
                 else f"Coverage: {cov}/{total} As-Is IDs cited in the To-Be.")]
    return "\n".join(out)


# --------------------------------------------------------------------------- repository copy

def copy_to_repo(dp, mode, dest_rel):
    """Copies the latest version of each document (without the _vN suffix) and the assets to <root>/<dest_rel>/<mode>/."""
    dest = os.path.join(dp.root, dest_rel, mode)
    n = 0
    for pkg, svc, path in all_docs(dp, mode):
        d = os.path.join(dest, SERVICES_DIR, service_slug(svc)) if svc else dest
        os.makedirs(d, exist_ok=True)
        shutil.copy2(path, os.path.join(d, filename(pkg)))
        n += 1
        src_assets = dp.assets(mode, svc)
        if os.path.isdir(src_assets):
            shutil.copytree(src_assets, os.path.join(d, ASSETS_DIR), dirs_exist_ok=True)
    return dest, n


# --------------------------------------------------------------------------- CLI

def _dp(args):
    return resolve(args.root, args.company, args.project, getattr(args, "language", None))


def cmd_config(args):
    s = docs_settings()
    dp = _dp(args)
    print(f"Configuration: {s['config_path'] or '(none)'}")
    print(f"Documentation directory: {s['dir']}{'' if s['config_path'] and s['dir'] != os.path.join(os.path.dirname(s['config_path']), 'docs') else ' (default: <folder of the config file>/docs)'}")
    print(f"Project: {dp.project} · group: {dp.group or '(none)'} -> {dp.project_dir}")
    print(f"Language: {dp.language} ({'Portuguese' if is_pt(dp.language) else 'English'} structure)")
    rc = s["repo_copy"]
    print(f"Repository copy: {'enabled' if rc['enabled'] else 'disabled'} -> <repo>/{rc['path']}/<mode>/")
    return 0


def cmd_catalog(args):
    lang = jp.resolve_language(args.company or None, args.language)
    sel = packages(args.mode)
    if args.json:
        print(json.dumps(sel, ensure_ascii=False, indent=2))
        return 0
    i = li(lang)
    for p in sel:
        print(f"{p['id']:<4} {p['mode']:<6} {p['slug']:<20} {p['title'][i]}{' (per service)' if p.get('service') else ''}"
              f"{' (plain business language, explains ' + p['follows'] + ')' if p.get('plain') else ''}"
              f" - agents: {', '.join(p['agents']) or '(script: jarvis_docs.py trace)'}")
        for s in p["sections"]:
            flags = [f for f, on in (("evidence", s.get("evidence") and p["mode"] == "as-is"), ("diagram", s.get("diagram")),
                                     (f"ids {s.get('ids')}", s.get("ids")),
                                     (f"explains every {s.get('explains')}", s.get("explains"))) if on]
            print(f"       - {s['name'][i]}{' [' + ', '.join(flags) + ']' if flags else ''}")
    return 0


def cmd_start(args):
    dp = _dp(args)
    run = start_run(dp, args.mode, args.commit)
    print(f"{'Resumed' if run['resumed'] else 'Opened'} run {run['n']} of {args.mode} - {dp.mode_dir(args.mode)}"
          f" (commit {str(run.get('commit') or '-')[:12]}{' - PINNED: read the code at this commit, not the checkout' if run.get('pinned') else ''},"
          f" language {dp.language})")
    d = None if run.get("pinned") else divergence(dp, args.mode)
    if d:
        print(divergence_text(d, args.mode))
    write_pointer(dp, args.mode)  # the dashboard finds the documents of the run (list of artifacts)
    return 0


def cmd_path(args):
    dp = _dp(args)
    pkg = package(args.package, args.mode)
    print(write_path(dp, pkg, args.service) if args.write else latest_path(dp, pkg, args.service))
    return 0


def cmd_tasks(args):
    dp = _dp(args)
    services = [x.strip() for s in (args.service or []) for x in s.split(",") if x.strip()]
    path, ids = write_tasks(dp, args.mode, args.packages, services)
    print(f"{len(ids)} task(s) - one per document: {', '.join(ids)}")
    print(f"tasks: {path}")
    return 0


def cmd_status(args):
    dp = _dp(args)
    plan, _ = sync_plan(dp, args.mode) if git(dp.root, "rev-parse", "HEAD") else ({}, None)
    data = runs(dp, args.mode)
    pin = pinned_commit(dp, args.mode)
    print(f"{args.mode} - {dp.mode_dir(args.mode)} - open run: {data.get('open') or '-'}"
          + (f" (pinned to {pin[:12]})" if pin else ""))
    d = divergence(dp, args.mode)
    if d and d["documented"] != pin:
        print(divergence_text(d, args.mode))
    rows = 0
    for p in packages(args.mode, service=False):
        rows += _status_row(dp, p, None, plan)
    for svc in (dp.services() if args.mode == "to-be" else []):
        for p in packages(args.mode, service=True):
            rows += _status_row(dp, p, svc, plan)
    return 0 if rows else 1


def _status_row(dp, p, svc, plan):
    vs = jp.versions(dp.mode_dir(p["mode"], svc), filename(p))
    name = f"{svc}/{p['slug']}" if svc else p["slug"]
    if not vs:
        print(f"  {p['id']:<4} {name:<28} -")
        return 0
    fm = front_matter(read(vs[-1][1]))
    stale = plan.get(source_key(p, svc))
    print(f"  {p['id']:<4} {name:<28} v{vs[-1][0]:<3} {fm.get('status', '?'):<9} updated {fm.get('updated_at') or '-'}"
          + (f"  STALE ({'; '.join(stale['reasons'])})" if stale else ""))
    return 1


def _targets(dp, args):
    if args.package == "all":
        return [(p, s) for p, s, _ in all_docs(dp, args.mode)]
    return [(package(args.package, args.mode), args.service)]


def cmd_stamp(args):
    dp = _dp(args)
    for pkg, svc in _targets(dp, args):
        path, n = stamp(dp, pkg, svc)
        print(f"stamped {pkg['id']}{' ' + svc if svc else ''}: {n} cited file(s) - {path}")
    return 0


def cmd_approve(args):
    dp = _dp(args)
    for pkg, svc in _targets(dp, args):
        path = latest_path(dp, pkg, svc)
        if not os.path.isfile(path):
            raise DocsError(f"{pkg['id']} has no document yet")
        write_text(path, set_front(read(path), {"status": "approved", "approved_by": args.by, "approved_at": _now()}))
        print(f"approved {pkg['id']}{' ' + svc if svc else ''} - {path}")
    return 0


def cmd_sync_plan(args):
    dp = _dp(args)
    plan, since = sync_plan(dp, args.mode, args.range)
    if args.json:
        print(json.dumps({"since": since, "range": args.range, "packages": list(plan.values())}, ensure_ascii=False, indent=2))
        return 0 if plan else 1
    print(f"sync-plan {args.mode} - changes {'in ' + args.range if args.range else 'since ' + (since[:12] if since else 'the last stamp (none: only uncommitted)')}")
    if not plan:
        print("  nothing affected: the documentation is up to date")
        return 1
    for e in plan.values():
        files = e["files"][:8]
        more = len(e["files"]) - len(files)
        print(f"  {e['package']:<4} {(e['service'] + '/' if e['service'] else '') + e['slug']:<28} {'; '.join(e['reasons'])}"
              + (f" - {', '.join(files)}" + (f" (+{more})" if more > 0 else "") if files else ""))
    return 0


def cmd_trace(args):
    dp = _dp(args)
    data = trace(dp)
    print(json.dumps(data, ensure_ascii=False, indent=2) if args.json else trace_md(data, dp.language))
    return 0


def cmd_copy(args):
    dp = _dp(args)
    s = docs_settings()
    if not (s["repo_copy"]["enabled"] or args.force):
        print("repository copy disabled (`docs.repo_copy.enabled` in the configuration file) - nothing copied")
        return 1
    dest, n = copy_to_repo(dp, args.mode, args.path or s["repo_copy"]["path"])
    print(f"{n} document(s) copied to {dest} (not committed)")
    return 0 if n else 1


def cmd_finish(args):
    dp = _dp(args)
    n = finish_run(dp, args.mode)
    print(f"run {n} of {args.mode} closed" if n else f"no open run in {args.mode}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="jarvis_docs.py", description="Support of the jarvis-docs skill.")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--company", default=None, help="company id of the configuration file")
    common.add_argument("--root", default=".", help="root of the documented repository (default: current directory)")
    common.add_argument("--project", default=None, help="project name (default: the repository folder)")
    common.add_argument("--language", default=None, help="language different from the configured one")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, mode=False, mode_required=True):
        sp = sub.add_parser(name, parents=[common], help=help_)
        if mode:
            sp.add_argument("--mode", choices=MODES, required=mode_required)
        sp.set_defaults(fn=fn)
        return sp

    add("config", cmd_config, "documentation directory, project and language")
    sp = add("catalog", cmd_catalog, "packages and sections", mode=True, mode_required=False)
    sp.add_argument("--json", action="store_true")
    sp = add("start", cmd_start, "opens (or resumes) the run of the mode", mode=True)
    sp.add_argument("--commit", default=None, help="pins the run to the documented commit (a checkout that is not it)")
    sp = add("path", cmd_path, "path of a package document", mode=True)
    sp.add_argument("package")
    sp.add_argument("--service", default=None)
    sp.add_argument("--write", action="store_true")
    sp = add("tasks", cmd_tasks, "writes the run's tasks.md: one task per document, in the waves (Tasks stage)", mode=True)
    sp.add_argument("--packages", default="all", help="package IDs separated by commas (default: all of the mode)")
    sp.add_argument("--service", action="append", default=None, help="service of S1/S2 (To-Be); repeat or separate by commas")
    add("status", cmd_status, "packages of the mode", mode=True)
    sp = add("stamp", cmd_stamp, "records the sources of a package (after writing it)", mode=True)
    sp.add_argument("package")
    sp.add_argument("--service", default=None)
    sp = add("approve", cmd_approve, "marks packages as approved by the user", mode=True)
    sp.add_argument("package")
    sp.add_argument("--service", default=None)
    sp.add_argument("--by", required=True)
    sp = add("sync-plan", cmd_sync_plan, "packages affected by the code changed", mode=True)
    sp.add_argument("--range", default=None)
    sp.add_argument("--json", action="store_true")
    sp = add("trace", cmd_trace, "migration status and traceability matrix (package T8)")
    sp.add_argument("--json", action="store_true")
    sp = add("copy-to-repo", cmd_copy, "copies the documents to the repository (never commits)", mode=True)
    sp.add_argument("--path", default=None)
    sp.add_argument("--force", action="store_true", help="copy even with docs.repo_copy.enabled false")
    add("finish", cmd_finish, "closes the run of the mode", mode=True)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except (DocsError, jp.PathError) as e:
        print(f"jarvis_docs: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
