#!/usr/bin/env python3
"""
validate_constitution.py - deterministic plan and gate of the Constitution stage.

The Constitution (guidelines.md, business.md, architecture.md in
<JARVIS_ARTIFACTS_DIR>/<Project>/Constitution/, plus the optional card in
Constitution/jira/<key>.md, lowercase name) is the immutable context of all the
following phases. This script turns the contract of these files into a verifiable
pass/fail, instead of trusting the model to remember the format, and decides
deterministically which documents need to be generated or updated. Standard
library only; reuses the functions of validate_jira.py (same directory).
Works only on the markdown artifacts - never on the target codebase.

Modes:
  --plan   Reports, per document, GENERATE (missing), UPDATE (header missing/invalid,
           atualizado_em older than --max-age days, or 'fontes_hash' missing or different from the
           current hash of the sources OF THAT document outside the grace period) or KEEP (up to date,
           or sources changed within the grace period of --min-age days). For UPDATE by sources, lists
           the files changed/new/removed since the last --stamp and the sections they
           feed (incremental update). Always exits with 0.
  --stamp  Writes to the header of the given documents (e.g. --stamp guidelines.md,business.md)
           'atualizado_em: <today>' and 'fontes_hash: <current of the document>' (inserts the line when
           it does not exist; keeps criado_em and the other lines) and records the hash of each source
           file in Constitution/.sources.json (a Constitution that already has the older .fontes.json keeps
           using it). Use it after generating or reviewing a document.
  --digest Prints the cut of the Constitution for a phase and exits (does not depend on fontes_hash).
           With --for "<summary of the feature>", JEV (TypeSafe, block of the company of --company) omits
           the business rules and the glossary terms irrelevant to the feature (specify and resume
           phases; the other sections come out whole). Unavailable or in shadow mode =
           full digest, with an informative line. Never a gate.
           With --area <path>[,<path>] (folders or files the feature touches, relative to the repository),
           "Components and responsibilities" and "Folder structure and layers" of architecture.md keep only
           the items that cite a path of that area (or cite no path at all); the omitted ones are listed by
           name. No item of the section in the area = the section comes out whole. Deterministic, no JEV.
           The guidelines.md rules whose origin is an instruction file that the tool of the session loads by
           itself (CLAUDE.md in Claude Code, plus AGENTS.md when CLAUDE.md imports it; AGENTS.md in Codex; AGENTS.md
           and GEMINI.md in Google Antigravity)
           are omitted and listed by name: the session already has that text. Security rules, Definition of
           Done and the AI operating rules are never omitted. --all prints everything.
  (gate)   Validates all the documents (default).

Source files (fontes_hash): SOURCE_GROUPS lists, relative to --root, the files of the
repository that feed each document of the Constitution and the sections each group
feeds (dependency and build manifests, Dockerfile/compose, k8s/terraform/bicep, CI,
lint/formatting, test configuration, local execution, README/CONTRIBUTING,
CLAUDE.md/AGENTS.md/GEMINI.md, .claude/memory memory, ADRs). Lockfiles are left out: they change on every
transitive update without changing anything in the Constitution (the manifest stays in the hash). The
hash of a document is the sha256 (12 hex) of the sorted list 'path\\0sha256(content)\\n'
of its files; with no file, 'vazio'. Ignores node_modules, .git, bin, obj, dist,
build, .venv and vendor. When it differs from the 'fontes_hash' written in the header and the document
is older than --min-age days (grace period, default 4), it needs a review.

Code structure (graph, code_graph.py): besides the files, architecture.md has a computed
source - `grafo:estrutura`, the fingerprint of the folders with code (up to 3 levels), of the
dependencies between them and of the routes. A new folder, dependency between folders or route changes
the fontes_hash of architecture.md and calls for the review of Componentes, Estrutura de pastas and
Integrações; a new file in an existing folder changes nothing. A document stamped before this
source is still accepted (--plan migrates the header, without changing the date). Without indexable
code, or with --no-graph, the source does not exist and everything works as before.

What the gate checks (heuristic inspection of markdown, not a full parser):
  All the documents:
    ERROR  - file missing
    ERROR  - header (front matter) without valid criado_em/atualizado_em, with inconsistent
             dates or dates in the future
    ERROR  - outdated: atualizado_em older than --max-age days (default 45);
             WARN with --resuming (feature in progress, Constitution frozen)
    ERROR  - sources changed: 'fontes_hash' of the header missing or different from the current hash
             of the source files of the document; WARN with --resuming or within the grace period
             (atualizado_em up to --min-age days old)
    ERROR  - a required section is missing or empty (use 'N/A - <reason>')
    WARN   - 'documento' of the header differs from the file
    WARN   - template placeholders still present
    WARN   - the text seems to be in English when the language of the artifacts is Portuguese, or in
             Portuguese when the language is English (the language comes from the `language` of the company
             of --company, English by default; other languages have no content check)
  guidelines.md:
    ERROR  - Regras de segurança without one of the fronts: authentication/authorization,
             input validation, secrets, sensitive data/LGPD
    ERROR  - Estratégia de testes without a minimum coverage in %
    ERROR  - Definition of Done without checklist items
    ERROR  - Regras de operação da IA without one of the three rules: read the Constitution,
             do not add dependencies outside the approved ones, ask when in doubt
    WARN   - Versionamento does not cover branches, commits and PRs
  business.md:
    ERROR  - Regras de negócio without any BR-NNN ID, with a malformed or duplicated ID
    ERROR  - Glossário do domínio without any term
    ERROR  - Escopo without '### Dentro do escopo' or '### Fora do escopo'
    WARN   - business rule without a normative verb (must / cannot / ...)
  architecture.md:
    ERROR  - Tech stack without a table, or a row without a version
    ERROR  - Dependências without '### Permitidas' or '### Proibidas' filled in
    WARN   - Componentes without a diagram (mermaid/code block or image)
    WARN   - fidelity (code graph): path cited between backticks that does not exist in the
             repository; folder with code (2 levels, 3+ files) that the document does not cite
             anywhere - cite it or list it in "Fora do mapa", with the reason. ERROR with
             --strict-fidelity
    WARN   - Requisitos não funcionais without performance, availability,
             scalability or observability
  Card (--card KEY, former name --jira; a Jira card or a GitHub issue, GH-<number>):
    all the checks of validate_jira.py (includes the header with the dates)

Structure in both languages: the section headings, the columns and the header keys may be in
Portuguese or in English (pairs in labels/guidelines.json, business.json and architecture.json); the
documents are read through the canonical form (artifact_labels.canon) and never rewritten in it: --stamp
keeps the keys the document already uses (updated_at / sources_hash in an English document). The names
above are the canonical (Portuguese) ones; the messages cite both forms.

Usage:
  python3 <jarvis-root>/scripts/validate_constitution.py [--plan | --stamp DOC[,DOC] | --digest PHASE] [--card KEY]
                                                       [--root DIR] [--project NAME] [--base DIR] [--max-age 45]
                                                       [--min-age 4] [--today YYYY-MM-DD] [--language pt] [--resuming] [--strict]
                                                       [--no-graph] [--strict-fidelity]

  Invoke it from the directory of the skill that ships this script (not from the project root).
  --root     Project repository, used to detect the project name and to compute the
             fontes_hash (default: current directory - pass the root of the repository).
  --project  Project name (default: $JARVIS_PROJECT or the root folder of the git repository).
  --base     Base directory of the artifacts (default: $JARVIS_ARTIFACTS_DIR).
  --card     Key of the card given in the request (Jira NN-1234, or GH-123 for a GitHub issue); validates
             Constitution/jira/<key>.md (e.g. nn-1234.md, gh-123.md). --jira is the former name, still accepted.
  --stamp    Document(s) to stamp, separated by commas (guidelines.md, business.md,
             architecture.md); writes atualizado_em and fontes_hash (+ .sources.json) and exits with 0.
  --digest   Phase (specify|plan|tasks|execute|verifier|resume|tests): prints the cut and exits.
  --area     With --digest: path(s) of the area of the feature; cuts the component and folder sections to it.
  --all      With --digest: nothing is omitted (no --area cut, no rule left to the instruction file).
  --max-age  Maximum age in days of atualizado_em before requiring an update (default 45).
  --min-age  Grace period in days: changed sources only call for an update when the document is
             OLDER than that (default 4). 0 = any source change calls for an update.
  --today    Reference date (default: today). Applies to the gate, the plan and --stamp.
  --language Language of the content of the artifacts (default: the `language` of the company of --company, else English).
             Only Portuguese and English have a check of the content language; another language turns it off.
  --resuming Feature in progress: a document that is outdated or has changed sources becomes a warning;
             the Constitution stays frozen until the feature closes.
  --strict   Treats warnings as errors.
  --no-graph Does not consult the code graph (without the `grafo:estrutura` source and without the fidelity check).
  --strict-fidelity  The fidelity warnings of architecture.md become errors.

  Portuguese spellings still accepted as aliases: --idioma, --retomada, --strict-fidelidade, --digest testes.

Exit codes: 0 passed, 1 errors found (or warnings with --strict), 2 usage error.
"""

import argparse
import datetime
import fnmatch
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import validate_jira as vj  # noqa: E402

# Ensures UTF-8 output (the Windows console uses cp1252 by default and corrupts accents).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

MAX_AGE_DAYS = 45
MIN_AGE_DAYS = 4  # grace period: changed sources only call for an update after that
GRAPH_SOURCE = "grafo:estrutura"  # computed source of architecture.md (code_graph.py › structure_hash)
GRAPH_SECTIONS = ["Componentes e responsabilidades", "Estrutura de pastas e camadas", "Integrações externas e contratos"]
FIDELITY_MAX = 8  # fidelity warnings listed per type
DOCS = ["guidelines.md", "business.md", "architecture.md"]
MANIFEST_NAME = ".sources.json"  # hash per source file of each document, written by --stamp
LEGACY_MANIFEST_NAME = ".fontes.json"  # older name: still read, and kept while it is the only one

# Source files of the Constitution, relative to the project root (--root), grouped by what they
# feed: (globs, {document: [sections] | None = the whole document}). Format of
# glob.glob(recursive=True); the '**' are restricted to specific subfolders so that the search
# stays cheap. Lockfiles are left out on purpose (see the docstring).
SOURCE_GROUPS = [
    # Manifests that also carry lint, test and coverage configuration.
    (["package.json", "pyproject.toml", "pom.xml", "build.gradle", "build.gradle.kts", "*.csproj",
      "Directory.Build.props", "Cargo.toml"],
     {"architecture.md": ["Tech stack", "Dependências permitidas e proibidas"],
      "guidelines.md": ["Padrões de código", "Estratégia de testes"]}),
    (["go.mod", "*.sln", "Directory.Packages.props", "requirements*.txt", "Gemfile", "composer.json"],
     {"architecture.md": ["Tech stack", "Dependências permitidas e proibidas"]}),
    (["Dockerfile*", "docker-compose*.yml", "docker-compose*.yaml", "k8s/**/*.y*ml", "terraform/**/*.tf",
      "bicep/**/*.bicep"],
     {"architecture.md": ["Tech stack", "Arquitetura de dados", "Ambientes e CI/CD"]}),
    (["Makefile", ".env.example", ".env.sample"],
     {"architecture.md": ["Ambientes e CI/CD"]}),
    ([".github/workflows/*.y*ml", "azure-pipelines.yml", ".gitlab-ci.yml"],
     {"architecture.md": ["Ambientes e CI/CD"],
      "guidelines.md": ["Estratégia de testes", "Versionamento", "Definition of Done"]}),
    ([".editorconfig", ".eslintrc*", "eslint.config.*", ".prettierrc*", "ruff.toml", ".golangci.yml", ".flake8",
      "biome.json"],
     {"guidelines.md": ["Padrões de código"]}),
    (["jest.config.*", "vitest.config.*", "pytest.ini", "tox.ini"],
     {"guidelines.md": ["Estratégia de testes"]}),
    (["docs/adr/**/*.md"],
     {"architecture.md": ["Decisões arquiteturais"]}),
    (["README*", "CONTRIBUTING*", "CLAUDE.md", "AGENTS.md", "GEMINI.md", ".github/copilot-instructions.md"],
     {"guidelines.md": None, "business.md": None, "architecture.md": None}),
    ([".claude/memory/guidelines.md"], {"guidelines.md": None}),
    ([".claude/memory/business.md"], {"business.md": None}),
    ([".claude/memory/architecture.md"], {"architecture.md": None}),
]
SOURCE_GLOBS = [g for globs, _ in SOURCE_GROUPS for g in globs]

IGNORED_DIRS = {"node_modules", ".git", "bin", "obj", "dist", "build", ".venv", "vendor"}
MAX_SOURCE_DEPTH = 8  # components of the relative path (limit for the globs with **)
NO_SOURCES_HASH = "vazio"


def source_files(root, globs=None):
    """Relative paths (separator '/') of the source files in root, sorted and without repetition."""
    root = os.path.abspath(root)
    found = set()
    for pattern in (SOURCE_GLOBS if globs is None else globs):
        for path in glob.glob(os.path.join(root, pattern), recursive=True):
            if not os.path.isfile(path):
                continue
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            parts = rel.split("/")
            if len(parts) > MAX_SOURCE_DEPTH or any(p in IGNORED_DIRS for p in parts[:-1]):
                continue
            found.add(rel)
    return sorted(found)


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def sources_hash(root, files=None):
    """sha256 (12 hex) of 'path\\0sha256(content)\\n' of the source files, in order; no files -> 'vazio'."""
    root = os.path.abspath(root)
    files = source_files(root) if files is None else files
    if not files:
        return NO_SOURCES_HASH
    return hash_of({rel: _file_sha256(os.path.join(root, rel)) for rel in files})


def hash_of(file_shas):
    """fontes_hash of a map {path: sha256 of the content}; empty -> 'vazio'."""
    if not file_shas:
        return NO_SOURCES_HASH
    h = hashlib.sha256()
    for rel in sorted(file_shas):
        h.update(f"{rel}\0{file_shas[rel]}\n".encode("utf-8"))
    return h.hexdigest()[:12]


class Sources:
    """Source files of the project per document: files[doc] = {path: sha256}, hashes[doc] = fontes_hash."""

    def __init__(self, root, structure=None):
        """structure: fingerprint of the code structure (code_graph.py); None or '' = without this source."""
        self.root = os.path.abspath(root)
        self.files = {d: {} for d in DOCS}
        self._sections = {d: {} for d in DOCS}  # doc -> path -> set(sections) | None (whole document)
        shas = {}
        for globs, targets in SOURCE_GROUPS:
            for rel in source_files(self.root, globs):
                sha = shas.get(rel) or shas.setdefault(rel, _file_sha256(os.path.join(self.root, rel)))
                for doc, sections in targets.items():
                    self.files[doc][rel] = sha
                    _merge_sections(self._sections[doc], rel, sections)
        self.plain = {d: hash_of(self.files[d]) for d in DOCS}  # files only, without the graph source
        self.structure = structure or ""
        if self.structure:
            self.files["architecture.md"][GRAPH_SOURCE] = self.structure
            _merge_sections(self._sections["architecture.md"], GRAPH_SOURCE, GRAPH_SECTIONS)
        self.hashes = {d: hash_of(self.files[d]) for d in DOCS}
        self.count = len(shas)

    def accepts(self, doc, stamped):
        """True when the stamped fontes_hash matches the current one of the document or the files-only hash (document
        stamped without the graph source)."""
        return bool(stamped) and stamped in (self.hashes[doc], self.plain[doc])

    def feeds(self, doc, rel):
        """True when the file (existing or removed) is a source of the document."""
        return rel in self.files[doc] or any(
            doc in targets and any(_glob_match(rel, g) for g in globs) for globs, targets in SOURCE_GROUPS)

    def sections_for(self, doc, rel):
        """Sections of the document that the file feeds (None = the whole document)."""
        if rel in self._sections[doc]:
            return self._sections[doc][rel]
        found = {}
        for globs, targets in SOURCE_GROUPS:  # removed file: matched by the pattern
            if doc in targets and any(_glob_match(rel, g) for g in globs):
                _merge_sections(found, rel, targets[doc])
        return found.get(rel)


def _merge_sections(acc, rel, sections):
    if sections is None or (rel in acc and acc[rel] is None):
        acc[rel] = None
    else:
        acc.setdefault(rel, set()).update(sections)


def _glob_match(rel, pattern):
    """Matches a relative path against a pattern of SOURCE_GROUPS ('**/' also matches zero folders)."""
    if "/" not in pattern and "/" in rel:
        return False
    return fnmatch.fnmatchcase(rel, pattern) or ("**/" in pattern and fnmatch.fnmatchcase(rel, pattern.replace("**/", "")))


def manifest_path(paths):
    """Path of the per-file record: the English name, unless the Constitution already has only the older file (it keeps
    using it, so there is never one record under each name)."""
    path = os.path.join(paths.constitution, MANIFEST_NAME)
    legacy = os.path.join(paths.constitution, LEGACY_MANIFEST_NAME)
    return legacy if not os.path.isfile(path) and os.path.isfile(legacy) else path


def read_manifest(paths):
    path = manifest_path(paths)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data.get("documentos"), dict) else {"documentos": {}}
    except (OSError, ValueError, AttributeError):
        return {"documentos": {}}


def write_manifest(paths, sources, docs, today):
    """Records in .sources.json (or the older .fontes.json it replaces) the hash per file of the stamped documents (the
    others stay as they were)."""
    data = read_manifest(paths)
    data["versao"] = 1
    for name in docs:
        data["documentos"][name] = {"fontes_hash": sources.hashes[name], "carimbado_em": str(today),
                                    "arquivos": dict(sorted(sources.files[name].items()))}
    path = manifest_path(paths)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def source_changes(manifest, sources, doc, stamped):
    """(changed, new, removed) since the last --stamp of the document, or None without a reliable record."""
    entry = manifest.get("documentos", {}).get(doc)
    if not entry or entry.get("fontes_hash") != stamped or not isinstance(entry.get("arquivos"), dict):
        return None
    old, new = entry["arquivos"], sources.files[doc]
    changed = sorted(r for r in new if r in old and old[r] != new[r])
    added = sorted(r for r in new if r not in old)
    removed = sorted(r for r in old if r not in new)
    return changed, added, removed

REQUIRED_SECTIONS = {
    "guidelines.md": [
        "Princípios de engenharia",
        "Padrões de código",
        "Tratamento de erros e logs",
        "Estratégia de testes",
        "Regras de segurança",
        "Padrões de API",
        "Versionamento",
        "Definition of Done",
        "Regras de operação da IA",
        "Histórico de alterações",
    ],
    "business.md": [
        "Visão do produto",
        "Objetivos e métricas de sucesso",
        "Perfis de usuários e permissões",
        "Escopo",
        "Regras de negócio",
        "Glossário do domínio",
        "Restrições regulatórias e de compliance",
        "Stakeholders",
        "Histórico de alterações",
    ],
    "architecture.md": [
        "Tech stack",
        "Estilo arquitetural e padrões",
        "Componentes e responsabilidades",
        "Estrutura de pastas e camadas",
        "Integrações externas e contratos",
        "Arquitetura de dados",
        "Requisitos não funcionais",
        "Ambientes e CI/CD",
        "Decisões arquiteturais",
        "Dependências permitidas e proibidas",
        "Histórico de alterações",
    ],
}

# Cut of the Constitution per phase (--digest): what each phase really needs to read,
# instead of the three whole documents. None = the whole document.
DIGEST_SECTIONS = {
    "specify": {
        "business.md": ["Visão do produto", "Escopo", "Regras de negócio", "Glossário do domínio", "Restrições regulatórias e de compliance"],
        # Map of the code: the light scan of Specify and the one of jira-history go straight to the area of the feature.
        "architecture.md": ["Componentes e responsabilidades", "Estrutura de pastas e camadas"],
    },
    "plan": {
        "architecture.md": None,
        "guidelines.md": ["Princípios de engenharia", "Padrões de código", "Padrões de API", "Versionamento"],
    },
    "tasks": {
        "guidelines.md": ["Estratégia de testes", "Definition of Done"],
        "architecture.md": ["Ambientes e CI/CD"],
    },
    "execute": {
        "guidelines.md": ["Padrões de código", "Tratamento de erros e logs", "Estratégia de testes", "Regras de segurança", "Definition of Done", "Regras de operação da IA"],
        "architecture.md": ["Dependências permitidas e proibidas"],
    },
    "verifier": {
        "guidelines.md": ["Regras de segurança", "Definition of Done"],
        "architecture.md": ["Dependências permitidas e proibidas"],
    },
    "resume": {
        "business.md": ["Regras de negócio", "Glossário do domínio"],
        "guidelines.md": ["Padrões de API", "Versionamento", "Definition of Done"],
        "architecture.md": ["Tech stack"],
    },
    # Acceptance tests (acceptance-tester, and whoever fills in the company's tests file): how the system starts,
    # authenticates and which integrations and data it depends on.
    "tests": {
        "architecture.md": ["Ambientes e CI/CD", "Integrações externas e contratos", "Arquitetura de dados"],
        "guidelines.md": ["Regras de segurança"],
    },
}
DIGEST_ALIASES = {"testes": "tests"}  # Portuguese phase names still accepted by --digest


def digest_phase(value):
    """--digest value in the official (English) form; the Portuguese alias is accepted."""
    v = str(value).strip().lower()
    return DIGEST_ALIASES.get(v, v)


# Sections of the digest that JEV may filter by relevance to the feature (--digest ... --for "<feature>").
DIGEST_FILTERABLE = {"Regras de negócio": "business rule", "Glossário do domínio": "glossary term"}
TABLE_SEP_RE = re.compile(r"^\|[\s:|-]+\|$")


def _digest_items(block):
    """Content lines of a section of the digest: (index, text). Headings, empty lines and the first two
    lines of a table (header and separator) never become items."""
    items = []
    table_rows = 0
    in_fence = False
    for i, ln in enumerate(block):
        s = ln.strip()
        if s.startswith("```"):   # a diagram or a folder tree is one piece: its lines never become items
            in_fence = not in_fence
            table_rows = 0
            continue
        if in_fence:
            continue
        if not s or s.startswith("#"):
            table_rows = 0
            continue
        if s.startswith("|"):
            table_rows += 1
            if table_rows <= 2 or TABLE_SEP_RE.match(s.replace(" ", "")):
                continue
        items.append((i, s))
    return items


def _filter_digest_section(block, section, kind, cfg, feature):
    """(kept lines, omitted: [label]) of a section filtered by JEV; the JevUnavailable exception is propagated."""
    import jev_decide
    items = _digest_items(block)
    if not items:
        return block, []
    minimum = jev_decide.thresholds_for("filter-items", cfg)["act"]
    relevance = jev_decide.filter_items(cfg, feature, [{"id": f"i{i}", "text": s} for i, s in items], kind)
    drop = set()
    labels = []
    for i, s in items:
        p = relevance.get(f"i{i}", 1.0)
        if p < minimum:
            drop.add(i)
            m = BR_ANY_RE.search(s)
            labels.append(m.group(0).upper() if m else (s.lstrip("-*| ").split("|")[0].strip()[:30] or f"line {i + 1}"))
    if cfg["shadow"]:
        return block, labels  # shadow: nothing omitted, only the record of what would be
    return [ln for i, ln in enumerate(block) if i not in drop], labels


# Sections of architecture.md cut to the area of the feature (--digest ... --area <path>[,<path>]).
DIGEST_AREA_SECTIONS = ("Componentes e responsabilidades", "Estrutura de pastas e camadas")
AREA_PATH_RE = re.compile(r"`([^`\s]*/[^`\s]*)`")
# Instruction files of the repository that a tool loads into every session by itself.
INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md", "GEMINI.md")
# JARVIS_TOOL names the tool of the session when it exports no variable of its own (Antigravity; jarvis-sdlc sets it)
TOOL_ENV = "JARVIS_TOOL"
# Sections of guidelines.md that are always printed whole: what the Verifier and the reviewers check against the
# digest (security, Definition of Done) and the rules of the flow itself never depend on another file being loaded.
INSTRUCTION_KEEP_SECTIONS = ("Regras de segurança", "Definition of Done", "Regras de operação da IA")
INSTRUCTION_IMPORT_RE = re.compile(r"(?m)(?:^|\s)@(?:\./)?AGENTS\.md\b")


def _item_label(text):
    """Short name of an item of the digest, for the list of what was omitted."""
    return text.lstrip("-*| ").split("|")[0].strip()[:40] or "?"


def _area_path(value):
    """Path in the form that is compared: forward slashes, no ./, no :line, no glob tail, no trailing slash."""
    v = str(value).strip().strip("`'\"").replace("\\", "/")
    v = re.sub(r":\d+$", "", v)
    while v.startswith("./"):
        v = v[2:]
    v = re.sub(r"(/\*+|/<[^>/]*>)+/?$", "", v)   # modules/* and modules/<ctx>/ are the folder itself
    return v.strip("/").lower()


def parse_areas(value):
    """--area value -> list of normalized paths (empty = no cut)."""
    return [a for a in (_area_path(v) for v in re.split(r"[,;]", value or "")) if a]


def _in_area(path, areas):
    """True when the path is one of the areas, is inside one of them or contains one of them."""
    return any(path == a or path.startswith(a + "/") or a.startswith(path + "/") for a in areas)


def _filter_area(block, areas):
    """(kept lines, omitted: [label]) of a section cut to the area of the feature. An item that cites no path is
    kept (a rule between layers, a note); when no item of the section is in the area, the section is kept whole -
    a wrong --area must never empty the map."""
    drop, labels, hit = set(), [], False
    for i, s in _digest_items(block):
        cited = [c for c in (_area_path(m) for m in AREA_PATH_RE.findall(s)) if c]
        if not cited:
            continue
        if any(_in_area(c, areas) for c in cited):
            hit = True
        else:
            drop.add(i)
            labels.append(_item_label(s))
    if not hit:
        return block, []
    return [ln for i, ln in enumerate(block) if i not in drop], labels


def loaded_instruction_files(root, env=None):
    """Instruction files of the repository that the tool of THIS session loads by itself, so their rules are
    already in the context: CLAUDE.md in Claude Code (and AGENTS.md when CLAUDE.md imports it with @AGENTS.md);
    AGENTS.md in Codex; AGENTS.md and GEMINI.md in Google Antigravity (known by JARVIS_TOOL=antigravity, which it does not
    export by itself). Tool unknown, or file missing = nothing (the digest prints every rule)."""
    env = os.environ if env is None else env
    present = {n for n in INSTRUCTION_FILES if root and os.path.isfile(os.path.join(root, n))}
    tool = str(env.get(TOOL_ENV) or "").strip().lower()
    if tool == "antigravity":
        return sorted(present & {"AGENTS.md", "GEMINI.md"})
    if tool == "codex":
        return sorted(present & {"AGENTS.md"})
    if tool == "claude" or env.get("CLAUDECODE") or env.get("CLAUDE_CODE_SESSION_ID"):
        loaded = present & {"CLAUDE.md"}
        if loaded and "AGENTS.md" in present:
            try:
                with open(os.path.join(root, "CLAUDE.md"), "r", encoding="utf-8", errors="replace") as f:
                    if INSTRUCTION_IMPORT_RE.search(f.read()):
                        loaded.add("AGENTS.md")
            except OSError:
                pass
        return sorted(loaded)
    if env.get("CODEX_THREAD_ID") or env.get("CODEX_HOME"):
        return sorted(present & {"AGENTS.md"})
    return []


def _filter_loaded(block, loaded):
    """(kept lines, omitted: [label]) of a guidelines.md section without the rules whose origin is an instruction
    file the session already has. The item must name the file (the origin column, or the citation in the line)."""
    cite = re.compile(r"(?<![\w./-])(?:" + "|".join(re.escape(n) for n in loaded) + r")(?![\w-])")
    drop, labels = set(), []
    for i, s in _digest_items(block):
        if cite.search(s):
            drop.add(i)
            labels.append(_item_label(s))
    return [ln for i, ln in enumerate(block) if i not in drop], labels


def _cut_whole_document(raw, lines, areas):
    """Whole document (plan phase) with the area sections cut. Returns (lines to print, {section label: [omitted]})."""
    out, omitted, pos = [], {}, 0
    bounds = sorted((b, c) for c in DIGEST_AREA_SECTIONS for b in [vj.section_bounds(lines, c)] if b)
    for (start, end), _canonical in bounds:
        kept, labels = _filter_area(raw[start:end], areas)
        out += raw[pos:start] + kept
        if labels:
            note = f"({len(labels)} item(s) outside the area of the feature omitted - run without --area to see them all: {', '.join(labels)})"
            while out and not out[-1].strip():
                out.pop()
            out += ["", note, ""]
            omitted[raw[start - 1].lstrip("#").strip()] = labels
        pos = end
    return out + raw[pos:], omitted


def print_digest(paths, fase, feature=None, company=None, config=None, args=None, areas=None, root=None, everything=False):
    """Prints the cut of the Constitution for the phase. Returns the exit code.

    feature: summary of the feature; with it, the filterable sections go through JEV (relevance per item).
    areas: normalized paths of the area of the feature (parse_areas); cuts DIGEST_AREA_SECTIONS of architecture.md.
    root: repository, to know which instruction files the session already loads (loaded_instruction_files).
    everything: True = no cut by area and no rule left to the instruction file (--all).
    """
    areas = [] if everything else (areas or [])
    loaded = [] if everything else loaded_instruction_files(root)
    spec = DIGEST_SECTIONS[fase]
    missing = []
    cfg = None
    jev_note = None
    jev_mod = None
    if feature:
        import jev as jev_mod
        try:
            cfg = jev_mod.resolve(company, False, config)
        except jev_mod.JevUnavailable as e:
            jev_note = f"(JEV unavailable: {e} - full digest)"
    omitted_total = 0
    print(f"# Constitution - digest for the {fase} phase\n")
    for name, sections in spec.items():
        path = os.path.join(paths.constitution, name)
        if not os.path.isfile(path):
            missing.append(name)
            continue
        _, lines = read_lines(path)   # canonical: locates the sections
        _, raw = read_raw(path)       # what is printed: the document as it was written
        if len(raw) != len(lines):
            raw = lines
        if sections is None:
            print(f"## {name} (whole document)\n")
            body = raw
            if areas and name == "architecture.md":
                body, _ = _cut_whole_document(raw, lines, areas)
            print("\n".join(body))
            print()
            continue
        for canonical in sections:
            b = vj.section_bounds(lines, canonical)
            section = section_label(canonical, raw, doc_kind(name))
            if b is None:
                print(f"## {name} › {section}\n\n(section missing - run the Constitution gate)\n")
                continue
            block = raw[b[0]:b[1]]
            note = None
            notes = []
            if areas and name == "architecture.md" and canonical in DIGEST_AREA_SECTIONS:
                block, labels = _filter_area(block, areas)
                if labels:
                    notes.append(f"({len(labels)} item(s) outside the area of the feature omitted - run without --area to see them all: {', '.join(labels)})")
            if loaded and name == "guidelines.md" and canonical not in INSTRUCTION_KEEP_SECTIONS:
                block, labels = _filter_loaded(block, loaded)
                if labels:
                    notes.append(f"({len(labels)} rule(s) omitted: they come from {' / '.join(loaded)}, which this session already loads - follow that file; --all prints them here: {', '.join(labels)})")
            if cfg and canonical in DIGEST_FILTERABLE:
                try:
                    kept, labels = _filter_digest_section(block, section, DIGEST_FILTERABLE[canonical], cfg, feature)
                except jev_mod.JevUnavailable as e:
                    kept, labels = block, []
                    jev_note = jev_note or f"(JEV unavailable in the middle of the digest: {e} - remaining sections in full)"
                    cfg = None
                else:
                    omitted_total += len(labels)
                    if labels and cfg["shadow"]:
                        note = f"(JEV in shadow mode: would omit {len(labels)} item(s) for low relevance: {', '.join(labels)})"
                    elif labels:
                        note = f"(JEV: {len(labels)} item(s) omitted for low relevance to the feature - run without --for to see them all: {', '.join(labels)})"
                block = kept
            print(f"## {name} › {section}\n")
            print("\n".join(block).strip())
            for extra in notes + ([note] if note else []):
                print(f"\n{extra}")
            print()
    if cfg and jev_mod:
        jev_mod.record_calls(args, cfg, "filter-items", "shadow" if cfg["shadow"] else "act", answer=f"{omitted_total} omitidos")
    if jev_note:
        print(jev_note)
    if missing:
        print(f"validate_constitution: missing document(s): {', '.join(missing)} - run the Constitution stage.", file=sys.stderr)
        return 2
    return 0


# Required security fronts: (label shown in the message, regex that proves the presence).
SECURITY_TOPICS = [
    ("authentication/authorization", r"autentica|autoriza|authn|authz|authenticat|authoriz"),
    ("input validation (OWASP)", r"valida[çc][ãa]o de entrada|input validation|owasp|sanitiz"
                                 r"|inputs? (?:is|are|must be|shall be) validated"
                                 r"|validat\w+ (?:of )?(?:all |every |the |any )?(?:external |user )?inputs?"),
    ("secrets management", r"segredo|secret|cofre|vault|credencia|credential"),
    ("protection of sensitive data / LGPD", r"lgpd|dados? (pessoa|sens[ií]ve)|pii|gdpr|(?:personal|sensitive) data|personally identifiable"),
]

# Required AI operating rules.
AI_RULES = [
    ("always read the Constitution before acting", r"(ler|leia|lê|consultar)\b.{0,40}constitution|constitution.{0,40}antes de agir"
                                                   r"|\b(?:read|reads|reading|consult|consults)\b.{0,40}constitution|constitution.{0,40}before acting"),
    ("do not add dependencies outside the approved ones", r"depend[êe]ncia|dependenc"),
    ("ask when in doubt", r"pergunt|\bask"),
]

NFR_TOPICS = [
    ("performance", r"performance|desempenho|lat[êe]ncia|latency"),
    ("availability", r"disponibilidade|availability|uptime"),
    ("scalability", r"escalabilidade|scalab"),
    ("observability", r"observabilidade|observability|log|m[ée]trica|metric|tracing"),
]

BR_ANY_RE = re.compile(r"\bBR-?\d+\b", re.IGNORECASE)
BR_OK_RE = re.compile(r"^BR-\d{3,}$")
NORMATIVE_RE = re.compile(r"\b(deve|devem|n[ãa]o pode|n[ãa]o podem|pode|podem|[ée] obrigat[óo]rio|[ée] proibido|somente|apenas|s[óo]"
                          r"|must|shall|cannot|can|may|is required|is mandatory|is forbidden|is prohibited|only|never)\b", re.IGNORECASE)
REVOKED_RE = re.compile(r"revogada|revoked", re.IGNORECASE)
NA_RE = re.compile(r"^\s*[-*]?\s*N/?A\b", re.IGNORECASE)


def read_raw(path):
    """(text, lines) of the document as it is on disk."""
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return text, text.splitlines()


def doc_kind(path_or_name):
    """Kind of the document for the pairs of names (guidelines, business, architecture)."""
    return al.kind_of(path_or_name)


def read_lines(path):
    """(text, lines) of the document in the canonical structure: headings, columns, labels and header keys in
    English become the Portuguese names only in memory (the number of lines does not change; the content of the
    cells stays as it is). A Portuguese document passes through unchanged."""
    text = al.read(path, doc_kind(path), values=False)
    return text, text.splitlines()


def uses_english_structure(raw_lines, kind):
    """True when the document has at least one heading or header key in the English form."""
    canon = al.canon("\n".join(raw_lines), kind, values=False).split("\n")
    front = bool(raw_lines) and raw_lines[0].strip() == "---"
    for i, (a, b) in enumerate(zip(raw_lines, canon)):
        if front:
            if i > 0 and a.strip() == "---":
                front = False
            elif a != b:
                return True
        elif a != b and a.lstrip().startswith("#"):
            return True
    return False


def section_label(section, raw_lines, kind):
    """Name of the section as the document writes it: the English name when that is the heading in the file (or,
    section missing, when the document uses the English structure); otherwise the Portuguese name."""
    english = al.name(section, kind, "en")
    if english == section or vj.section_bounds(raw_lines, section) is not None:
        return section
    if vj.section_bounds(raw_lines, english) is not None or uses_english_structure(raw_lines, kind):
        return english
    return section


def content(lines):
    """Lines with content that is really filled in.

    Stricter than vj.meaningful: discards headings, table headers, quotes of the
    template ('> ...') and table rows with fewer than two filled cells (the
    fixed label of a template row does not count as content).
    """
    out = []
    for idx, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("|"):
            if vj.is_separator(s):
                continue
            nxt = lines[idx + 1].strip() if idx + 1 < len(lines) else ""
            if vj.is_separator(nxt):
                continue  # table header
            if sum(1 for c in vj.split_row(s) if filled(c)) >= 2:
                out.append(s)
            continue
        if s.startswith(">"):
            continue
        if vj.meaningful([ln]):
            out.append(s)
    return out


def body_text(lines, bounds):
    """Filled-in text of the section (without headings and placeholders), for keyword searches."""
    if not bounds:
        return ""
    return vj.PLACEHOLDER_RE.sub("", "\n".join(content(lines[bounds[0]:bounds[1]])))


def is_na(lines, bounds):
    """True when the section explicitly declares 'N/A - reason'."""
    return any(NA_RE.match(ln) for ln in vj.meaningful(lines[bounds[0]:bounds[1]]))


def table_rows(lines, bounds):
    """Data rows of markdown tables (without header and separator) inside the range."""
    rows, header_seen = [], False
    for i in range(*bounds):
        s = lines[i].strip()
        if not s.startswith("|"):
            header_seen = False
            continue
        if vj.is_separator(s):
            continue
        if not header_seen:
            header_seen = True  # first row of each table = header
            header = [c.lower() for c in vj.split_row(s)]
            rows.append(("header", header, i + 1))
            continue
        rows.append(("row", vj.split_row(s), i + 1))
    return rows


def filled(cell):
    return bool(cell) and not vj.PLACEHOLDER_RE.fullmatch(cell.strip()) and cell.strip() not in ("-", "?")


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------

def grace_until(updated, min_age):
    """First day on which changed sources call for an update again (age > min_age)."""
    return updated + datetime.timedelta(days=min_age + 1)


def sources_drift(meta, doc, sources):
    """Reason why the sources of the document differ, or None when up to date (sources None = no comparison).

    Both texts carry the word "sources": the plan uses it to tell an update by sources from an update by age."""
    if sources is None:
        return None
    stamped = (meta or {}).get("fontes_hash", "")
    if not stamped:
        return f"no {al.both('fontes_hash')} in the header (current {sources.hashes[doc]})"
    if sources.accepts(doc, stamped):
        return None
    return f"sources changed (hash {stamped} → {sources.hashes[doc]})"


def plan_action(path, today, max_age, sources=None, min_age=MIN_AGE_DAYS):
    """(action, reason) per document. sources: Sources of the project (None turns the comparison of sources off).

    Missing = GENERATE; invalid header or age > max_age = UPDATE; changed sources = UPDATE only
    after the grace period (age > min_age) - before that, KEEP without looking anything up in the code.
    """
    if not os.path.isfile(path):
        return "GENERATE", "file missing"
    _, lines = read_lines(path)
    meta, _ = vj.parse_frontmatter(lines)
    updated = vj.parse_date(meta.get("atualizado_em")) if meta else None
    if not updated:
        return "UPDATE", f"header without a valid '{al.both('atualizado_em')}'"
    doc = os.path.basename(path)
    drift = sources_drift(meta, doc, sources)
    age = (today - updated).days
    if age > max_age:
        return "UPDATE", f"updated on {updated}, {age} days > {max_age}" + (f"; {drift}" if drift else "")
    if drift and min_age and age <= min_age:
        return "KEEP", (f"grace period: {drift}, but updated {age} day(s) ago (<= {min_age}) - nothing to look up in the "
                        f"code now; review released from {grace_until(updated, min_age)}")
    if drift:
        return "UPDATE", drift
    return "KEEP", f"updated on {updated}, {age} day(s) <= {max_age}" + (", sources up to date" if sources else "")


def _git(root, *args):
    try:
        r = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def git_changes_since(sources, doc, since):
    """Sources of the document touched by commits since 'since' (the whole day, to be safe) or pending in the tree.

    Alternative to .sources.json for documents stamped before the per-file record. None = no git.
    """
    log = _git(sources.root, "log", f"--since={since} 00:00:00", "--name-only", "--relative", "--pretty=format:")
    status = _git(sources.root, "status", "--porcelain", "--untracked-files=all", ".")
    prefix = (_git(sources.root, "rev-parse", "--show-prefix") or "").strip()
    if log is None or status is None:
        return None
    touched = {ln.strip() for ln in log.splitlines() if ln.strip()}
    for ln in status.splitlines():
        rel = ln[3:].split(" -> ")[-1].strip().strip('"')
        touched.add(rel[len(prefix):] if prefix and rel.startswith(prefix) else rel)
    return sorted(r for r in touched if sources.feeds(doc, r))


def describe_changes(manifest, sources, doc, stamped, updated=None, raw_lines=None):
    """Lines of the plan with what changed in the sources of the document and the sections to review (incremental update).

    raw_lines: lines of the document as it is on disk; with them, the sections come out with the name the document
    uses (English or Portuguese)."""
    delta = source_changes(manifest, sources, doc, stamped)
    out = []
    if delta is None:
        touched = git_changes_since(sources, doc, updated) if updated else None
        if not touched:
            return [f"no per-file record in {MANIFEST_NAME} nor history in git - full review this time; "
                    "--stamp starts recording it"]
        out.append(f"no per-file record in {MANIFEST_NAME}; from git (commits since {updated} and local tree):")
        changed, added, removed = touched, [], []
    else:
        changed, added, removed = delta
    if GRAPH_SOURCE in changed + added + removed:
        out.append("code structure changed (folder with code, dependency between folders or route): run "
                   "`code_graph.py structure --md` and compare with the document")
    for label, items in (("changed", changed), ("new", added), ("removed", removed)):
        if items:
            out.append(f"{label}: {', '.join(items)}")
    whole = False
    sections = set()
    for rel in changed + added + removed:
        s = sources.sections_for(doc, rel)
        if s is None:
            whole = True
        else:
            sections.update(s)
    if whole:
        out.append("review: the whole document, but only in the light of the files above (context documentation changed)")
    elif sections:
        if raw_lines is not None:
            sections = {section_label(s, raw_lines, doc_kind(doc)) for s in sections}
        out.append("review only the sections: " + ", ".join(sorted(sections)))
    if not out:
        out.append("no source file of the document changed (old hash) - check it and run --stamp")
    return out


def restamp_without_graph(paths, sources, manifest, today):
    """Headers stamped without the graph source, with the files unchanged, get the current hash (without changing the date).

    Returns the rewritten documents. Equality with the files-only hash proves that no source file of the document
    changed since the stamp, so the per-file record written now is faithful to what the document reflects.
    """
    migrated = []
    for name in DOCS:
        path = os.path.join(paths.constitution, name)
        if not os.path.isfile(path):
            continue
        meta, _ = vj.parse_frontmatter(read_lines(path)[1])
        stamped = (meta or {}).get("fontes_hash", "")
        if stamped and stamped == sources.plain[name] and stamped != sources.hashes[name]:
            if set_frontmatter(path, {"fontes_hash": sources.hashes[name]}) == 0:
                migrated.append(name)
    if migrated:
        write_manifest(paths, sources, migrated, today)
    return migrated


def _key_forms(kind):
    """(English -> Portuguese, Portuguese -> English) of the header keys, in lowercase."""
    to_pt, to_en = {}, {}
    for pt, en in al.pairs(kind, "keys"):
        to_pt[en.lower()] = pt.lower()
        to_en[pt.lower()] = en.lower()
    return to_pt, to_en


def set_frontmatter(path, values, insert_after=None, language=None):
    """Replaces (or inserts) front matter keys, preserving the other lines and the line ending. 0 = ok.

    values and insert_after use the canonical (Portuguese) names. An existing line keeps the key the document
    already uses (`updated_at` stays `updated_at`); a missing key goes in the form of the header: in English when
    its known keys are in English, in Portuguese when they are in Portuguese and, with no known key
    (or with a tie), in the structure of the given language (language; None = the language in effect)."""
    with open(path, "r", encoding="utf-8", newline="") as f:
        lines = f.read().splitlines(keepends=True)
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None) if lines and lines[0].strip() == "---" else None
    if end is None:
        return 2
    nl = "\r\n" if lines[0].endswith("\r\n") else "\n"
    to_pt, to_en = _key_forms(doc_kind(path))

    def key_of(line):
        return line.partition(":")[0].strip().lower()

    pending = dict(values)
    english = portuguese = 0
    for i in range(1, end):
        key = key_of(lines[i])
        english += key in to_pt
        portuguese += key in to_en
        canonical = to_pt.get(key, key)
        if canonical in pending:
            lines[i] = f"{key}: {pending.pop(canonical)}{nl}"
    if pending and english == portuguese:
        english = int(al.structure_language(vj.resolved_language(language)) == "en")
        portuguese = 1 - english
    for canonical, value in pending.items():  # missing keys: after insert_after (or at the end of the header)
        idx = end
        if insert_after:
            idx = next((i + 1 for i in range(1, end) if to_pt.get(key_of(lines[i]), key_of(lines[i])) == insert_after), end)
        key = to_en.get(canonical, canonical) if english > portuguese else canonical
        lines.insert(idx, f"{key}: {value}{nl}")
        end += 1
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("".join(lines))
    return 0


def stamp_docs(paths, docs, today, sources, language=None):
    """--stamp: writes atualizado_em = today and the fontes_hash of the document to the front matter + .sources.json. Exit code.

    The keys stay in the form the document already uses (updated_at / sources_hash in an English document); language
    only decides the form of a new key in a header without any known key."""
    names = []
    for raw in docs.split(","):
        d = raw.strip()
        if not d:
            continue
        name = d if d.lower().endswith(".md") else d + ".md"
        if name not in DOCS:
            print(f"validate_constitution: --stamp: unknown document '{d}' (use {', '.join(DOCS)})", file=sys.stderr)
            return 2
        names.append(name)
    if not names:
        print("validate_constitution: --stamp requires at least one document (e.g. --stamp guidelines.md,business.md)", file=sys.stderr)
        return 2

    for name in names:
        path = os.path.join(paths.constitution, name)
        if not os.path.isfile(path):
            print(f"validate_constitution: --stamp: file missing: {path}", file=sys.stderr)
            return 2
        if (set_frontmatter(path, {"atualizado_em": today}, language=language)
                or set_frontmatter(path, {"fontes_hash": sources.hashes[name]}, insert_after="atualizado_em", language=language)):
            print(f"validate_constitution: --stamp: {name} without front matter ('---' ... '---' at the start) - fix the header first", file=sys.stderr)
            return 2
        print(f"  {name:<16} atualizado_em: {today}  fontes_hash: {sources.hashes[name]} ({len(sources.files[name])} source file(s))")
    write_manifest(paths, sources, names, today)
    return 0


# ---------------------------------------------------------------------------
# Gate
# ---------------------------------------------------------------------------

def check_common(name, text, lines, today, max_age, errors, warnings, idioma=None, retomada=False, sources=None,
                 min_age=MIN_AGE_DAYS):
    """Checks common to the three documents. sources: Sources of the project (None turns the comparison of sources off).

    text: the document as it is on disk (language heuristic); lines: the lines in the canonical structure.
    idioma: language of the artifacts; None = the language in effect."""
    idioma = vj.resolved_language(idioma)
    kind = doc_kind(name)
    meta, body_start = vj.parse_frontmatter(lines)
    updated = vj.check_header(meta, today, errors)
    if meta and meta.get("documento") and meta["documento"].lower() != name[:-3]:
        warnings.append(f"header: '{al.both('documento')}' = '{meta['documento']}' differs from the file ({name[:-3]})")
    frozen = " - feature in progress: go on with the Constitution frozen and update it on the next feature"
    if updated and (today - updated).days > max_age:
        msg = f"outdated: {al.both('atualizado_em')} {updated} is {(today - updated).days} days old (> {max_age})"
        if retomada:
            # Feature in progress: the Constitution is frozen until it closes; the
            # update happens in the Constitution stage of the NEXT feature.
            warnings.append(msg + frozen)
        else:
            errors.append(msg + "; run the Constitution stage to update it")
    if meta and sources is not None:
        stamped = meta.get("fontes_hash", "")
        if not sources.accepts(name, stamped):
            current = sources.hashes[name]
            detail = f"hash {stamped} → {current}" if stamped else f"header without '{al.both('fontes_hash')}'; current {current}"
            if retomada:
                warnings.append(f"sources changed since the last update ({detail}){frozen}")
            elif updated and min_age and (today - updated).days <= min_age:
                warnings.append(f"sources changed since the last update ({detail}) - grace period of {min_age} days: "
                                f"review released from {grace_until(updated, min_age)}")
            else:
                errors.append(f"sources changed since the last update (run --plan and update; {detail})")
    body = [""] * body_start + lines[body_start:]

    if not any(re.match(r"^#\s+\S", ln.strip()) for ln in body):
        errors.append("title '# <Document> - <project>' missing")

    for section in REQUIRED_SECTIONS[name]:
        b = vj.section_bounds(body, section)
        if b is None:
            errors.append(f"required section missing: ## {al.both(section, kind)}")
        elif not content(body[b[0]:b[1]]):
            errors.append(f"empty section: ## {al.both(section, kind)} (use 'N/A - <reason>' when it does not apply)")

    placeholders = []
    in_fence = False
    for i, ln in enumerate(body, start=1):
        s = ln.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned = re.sub(r"\]\(.*?\)", "]", ln)
        if any(m.group(0) not in ("[ ]", "[x]", "[X]") for m in vj.PLACEHOLDER_RE.finditer(cleaned)):
            placeholders.append(i)
    if placeholders:
        warnings.append(f"template placeholders still present on lines {', '.join('L' + str(n) for n in placeholders[:8])}")

    issue = vj.language_issue(text, idioma)
    if issue:
        warnings.append(issue)
    return body


def check_guidelines(lines, errors, warnings):
    kind = "guidelines"
    b = vj.section_bounds(lines, "Regras de segurança")
    if b and not is_na(lines, b):
        low = body_text(lines, b).lower()
        for label, rx in SECURITY_TOPICS:
            if not re.search(rx, low):
                errors.append(f"{al.both('Regras de segurança', kind)} do not cover: {label}")

    b = vj.section_bounds(lines, "Estratégia de testes")
    if b:
        txt = vj.PLACEHOLDER_RE.sub("", body_text(lines, b))
        if not re.search(r"\d+\s*%", txt):
            errors.append(f"{al.both('Estratégia de testes', kind)} does not define the minimum coverage in % "
                          f"(e.g. '{al.both('Cobertura mínima', kind)}: 80%')")

    b = vj.section_bounds(lines, "Definition of Done")
    if b:
        items = [ln for ln in lines[b[0]:b[1]] if re.match(r"^\s*[-*]\s+\[[ xX]\]\s+\S", ln) and vj.meaningful([ln])]
        if not items:
            errors.append("Definition of Done has no checklist items ('- [ ] ...')")

    b = vj.section_bounds(lines, "Regras de operação da IA")
    if b:
        low = body_text(lines, b).lower()
        for label, rx in AI_RULES:
            if not re.search(rx, low):
                errors.append(f"{al.both('Regras de operação da IA', kind)} without the rule: {label}")

    b = vj.section_bounds(lines, "Versionamento")
    if b and not is_na(lines, b):
        low = body_text(lines, b).lower()
        topics = (("branches", r"branch"), ("commits", r"commit"), ("PRs", r"pull request|\bprs?\b|merge request"))
        missing = [t for t, rx in topics if not re.search(rx, low)]
        if missing:
            warnings.append(f"{al.both('Versionamento', kind)} does not cover: " + ", ".join(missing))


def check_business(lines, errors, warnings):
    kind = "business"
    b = vj.section_bounds(lines, "Regras de negócio")
    if b and not is_na(lines, b):
        seen = {}
        found = 0
        for i in range(*b):
            ln = lines[i]
            ids = BR_ANY_RE.findall(vj.PLACEHOLDER_RE.sub("", ln))
            if not ids:
                continue
            first = ids[0].upper()
            if not BR_OK_RE.match(first):
                errors.append(f"L{i + 1}: malformed business rule ID '{ids[0]}' (expected BR-001)")
                continue
            # Only the first occurrence on the line defines the rule; the others are references.
            in_table = ln.strip().startswith("|") and vj.split_row(ln)[0].upper() == first
            in_list = re.match(r"^\s*[-*]?\s*\**" + re.escape(first), ln, re.IGNORECASE)
            is_definition = in_table or in_list
            if not is_definition:
                continue
            found += 1
            rule_text = vj.split_row(ln)[1] if in_table and len(vj.split_row(ln)) > 1 else ln
            if not filled(rule_text) or not vj.PLACEHOLDER_RE.sub("", rule_text).strip(" |-*"):
                errors.append(f"L{i + 1}: {first} without the text of the rule")
                continue
            if first in seen:
                errors.append(f"L{i + 1}: business rule {first} duplicated (already defined on L{seen[first]})")
            else:
                seen[first] = i + 1
            if not NORMATIVE_RE.search(vj.PLACEHOLDER_RE.sub("", ln)) and not REVOKED_RE.search(ln):
                warnings.append(f"L{i + 1}: {first} has no normative verb (must / cannot / only...) - it may not be testable")
        if found == 0:
            errors.append(f"{al.both('Regras de negócio', kind)} without any numbered rule (BR-001, BR-002...)")

    b = vj.section_bounds(lines, "Glossário do domínio")
    if b and not is_na(lines, b):
        terms = [r for kind, r, _ in table_rows(lines, b) if kind == "row" and r and filled(r[0])]
        bullets = [ln for ln in lines[b[0]:b[1]] if re.match(r"^\s*[-*]\s+\**\S.+[:—-]", ln) and vj.meaningful([ln])]
        if not terms and not bullets:
            errors.append(f"{al.both('Glossário do domínio', kind)} has no term")

    b = vj.section_bounds(lines, "Escopo")
    if b:
        for sub in ("Dentro do escopo", "Fora do escopo"):
            sb = vj.section_bounds(lines, sub, level=3, start=b[0], end=b[1])
            if sb is None:
                errors.append(f"{al.both('Escopo', kind)} without the subsection '### {al.both(sub, kind)}'")
            elif not content(lines[sb[0]:sb[1]]):
                errors.append(f"{al.both('Escopo', kind)}: '### {al.both(sub, kind)}' is empty")


def check_architecture(lines, errors, warnings):
    doc = "architecture"  # `kind` names the row type in the loops below
    dependencies = al.both("Dependências permitidas e proibidas", doc)
    b = vj.section_bounds(lines, "Tech stack")
    if b:
        rows = table_rows(lines, b)
        header = next((r for kind, r, _ in rows if kind == "header"), None)
        data = [(r, ln) for kind, r, ln in rows if kind == "row"]
        if not header or not data:
            errors.append(f"Tech stack must be a table with the columns {al.both('Camada', doc)} | {al.both('Tecnologia', doc)} | "
                          f"{al.both('Versão', doc)}")
        else:
            vcol = next((i for i, h in enumerate(header) if h.startswith("vers")), None)
            if vcol is None:
                errors.append(f"Tech stack without the '{al.both('Versão', doc)}' column")
            elif not any(len(r) > 1 and filled(r[1]) and not re.match(r"^N/?A", r[1], re.IGNORECASE) for r, _ in data):
                errors.append("Tech stack lists no filled-in technology")
            else:
                for r, ln in data:
                    tech = r[1] if len(r) > 1 else ""
                    if not filled(tech) or re.match(r"^N/?A\b", tech, re.IGNORECASE):
                        continue
                    ver = r[vcol] if vcol < len(r) else ""
                    if not filled(ver):
                        errors.append(f"L{ln}: Tech stack without a version for '{tech}' (use the real version or 'N/A - reason')")

    b = vj.section_bounds(lines, "Dependências permitidas e proibidas")
    if b:
        for sub in ("Permitidas", "Proibidas"):
            sb = vj.section_bounds(lines, sub, level=3, start=b[0], end=b[1])
            if sb is None:
                errors.append(f"{dependencies} without the subsection '### {al.both(sub, doc)}'")
                continue
            has_rows = any(kind == "row" and r and filled(r[0]) for kind, r, _ in table_rows(lines, sb))
            has_items = any(re.match(r"^\s*[-*]\s+\S", ln) and vj.meaningful([ln]) for ln in lines[sb[0]:sb[1]])
            if not has_rows and not has_items and not is_na(lines, sb):
                errors.append(f"{dependencies}: '### {al.both(sub, doc)}' is empty (list items or 'N/A - reason')")

    b = vj.section_bounds(lines, "Componentes e responsabilidades")
    if b and not is_na(lines, b):
        raw = "\n".join(lines[b[0]:b[1]])  # raw text: body_text discards code blocks
        if not re.search(r"```|!\[[^\]]*\]\(", raw):
            warnings.append(f"{al.both('Componentes e responsabilidades', doc)} without a diagram (mermaid/ASCII block or image)")

    b = vj.section_bounds(lines, "Requisitos não funcionais")
    if b and not is_na(lines, b):
        low = body_text(lines, b).lower()
        missing = [label for label, rx in NFR_TOPICS if not re.search(rx, low)]
        if missing:
            warnings.append(f"{al.both('Requisitos não funcionais', doc)} do not cover: " + ", ".join(missing))


CHECKS = {
    "guidelines.md": check_guidelines,
    "business.md": check_business,
    "architecture.md": check_architecture,
}


def check_fidelity(text, root, graph, errors, warnings, strict=False):
    """architecture.md against the repository, through the code graph: cited paths that do not exist and folders with
    code that the document does not cite. Warning (error with strict); without a graph, nothing to say."""
    if graph is None or not graph.files:
        return
    import code_graph
    out = errors if strict else warnings
    missing = code_graph.cited_paths(text, root, graph)
    for m in missing[:FIDELITY_MAX]:
        out.append(f"fidelity: cited path does not exist in the repository: `{m}` - fix or remove it")
    if len(missing) > FIDELITY_MAX:
        out.append(f"fidelity: +{len(missing) - FIDELITY_MAX} cited path(s) that do not exist (code_graph.py check <architecture.md>)")
    uncovered = code_graph.uncovered_groups(text, graph)
    for name, n in uncovered[:FIDELITY_MAX]:
        out.append(f"fidelity: folder with code outside the document: `{name}` ({n} files) - cite it in "
                   f"{al.both('Componentes e responsabilidades', 'architecture')} or "
                   f"{al.both('Estrutura de pastas e camadas', 'architecture')}, or list it in "
                   f"'{al.both('Fora do mapa', 'architecture')}' with the reason")
    if len(uncovered) > FIDELITY_MAX:
        out.append(f"fidelity: +{len(uncovered) - FIDELITY_MAX} folder(s) with code outside the document (code_graph.py check <architecture.md>)")


def run_gate(paths, jira_key, today, max_age, idioma=None, retomada=False, sources=None, min_age=MIN_AGE_DAYS,
             graph=None, strict_fidelity=False):
    """idioma: language of the artifacts; None = the language in effect."""
    idioma = vj.resolved_language(idioma)
    results = []  # (label, path, errors, warnings)
    base = paths.constitution
    for name in DOCS:
        path = os.path.join(base, name)
        errors, warnings = [], []
        if not os.path.isfile(path):
            errors.append("file missing - generate it through the Constitution stage")
        else:
            text = read_raw(path)[0]
            lines = read_lines(path)[1]
            body = check_common(name, text, lines, today, max_age, errors, warnings, idioma, retomada, sources, min_age)
            CHECKS[name](body, errors, warnings)
            if name == "architecture.md":
                check_fidelity(text, sources.root if sources else ".", graph, errors, warnings, strict_fidelity)
        results.append((name, path, errors, warnings))

    if jira_key:
        path = paths.jira_file(jira_key)
        if not os.path.isfile(path):
            results.append((f"jira/{jp.jira_filename(jira_key)}", path, ["file missing - run the jira-history agent (see references/jira.md)"], []))
        else:
            errors, warnings = vj.check(path, today, idioma)
            results.append((f"jira/{jp.jira_filename(jira_key)}", path, errors, warnings))
    return results


def main(argv=None):
    p = argparse.ArgumentParser(prog="validate_constitution.py", description="Plan and gate of the Constitution stage (<base>/<Project>/Constitution/ + optional Jira card).")
    jp.add_arguments(p)
    p.add_argument("--plan", action="store_true", help="Only reports GENERATE / UPDATE / KEEP per document")
    p.add_argument("--digest", type=digest_phase, choices=sorted(DIGEST_SECTIONS), default=None, help="Prints the cut of the Constitution for the phase (context savings) and exits")
    p.add_argument("--for", dest="for_feature", default=None, metavar="SUMMARY", help="With --digest: summary of the feature; JEV omits irrelevant BR rules and glossary terms")
    p.add_argument("--area", default=None, metavar="PATH[,PATH]", help="With --digest: folders or files the feature touches; the component and folder sections of architecture.md keep only the items of that area")
    p.add_argument("--all", dest="everything", action="store_true", help="With --digest: nothing is omitted (no --area cut, no rule left to the instruction file the session loads)")
    p.add_argument("--config", default=None, help=argparse.SUPPRESS)
    p.add_argument("--stamp", default=None, metavar="DOC[,DOC]", help="Writes atualizado_em (today) and fontes_hash (current) to the header of the given documents (e.g. guidelines.md,business.md) and exits")
    p.add_argument("--card", "--jira", dest="jira", default=None,
                   help="Key of the card: Jira (e.g. NN-1234) or GitHub issue (GH-123); --jira is the former name")
    p.add_argument("--max-age", type=int, default=MAX_AGE_DAYS, help=f"Maximum age in days of atualizado_em (default {MAX_AGE_DAYS})")
    p.add_argument("--min-age", type=int, default=MIN_AGE_DAYS, help=f"Grace period in days: changed sources only call for an update after that (default {MIN_AGE_DAYS}; 0 turns it off)")
    p.add_argument("--today", default=None, help="Reference date YYYY-MM-DD (default: today)")
    p.add_argument("--language", "--idioma", dest="language", default=None, help="Language of the content of the artifacts (default: the `language` of the company of --company, else English)")
    p.add_argument("--resuming", "--retomada", dest="resuming", action="store_true", help="Feature in progress: an outdated document (> max-age) becomes a warning; the Constitution stays frozen until the feature closes")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--no-graph", action="store_true", help="Does not consult the code graph (without the grafo:estrutura source and without the fidelity check)")
    p.add_argument("--strict-fidelity", "--strict-fidelidade", dest="strict_fidelity", action="store_true", help="The fidelity warnings of architecture.md become errors")
    args = p.parse_args(argv)

    today = vj.parse_date(args.today) if args.today else datetime.date.today()
    if not today:
        print(f"validate_constitution: invalid --today: {args.today} (use YYYY-MM-DD)", file=sys.stderr)
        return 2
    if args.jira and not vj.KEY_RE.match(args.jira.upper()):
        print(f"validate_constitution: invalid card key: {args.jira} (a Jira key like NN-1234, or GH-123 for a GitHub issue)", file=sys.stderr)
        return 2
    if not os.path.isdir(args.root):
        print(f"validate_constitution: project repository not found: {args.root}", file=sys.stderr)
        return 2
    paths = jp.from_args(args, "validate_constitution")

    if args.digest:
        return print_digest(paths, args.digest, args.for_feature, getattr(args, "company", None), args.config, args,
                            areas=parse_areas(args.area), root=args.root, everything=args.everything)

    if args.min_age < 0:
        print("validate_constitution: --min-age cannot be negative", file=sys.stderr)
        return 2
    graph = None
    if not args.no_graph:
        try:  # the graph never brings the plan or the gate down: without it, the previous behaviour applies
            import code_graph
            store = os.path.join(paths.constitution, code_graph.INDEX_NAME) if os.path.isdir(paths.constitution) else None
            graph = code_graph.open_graph(args.root, store)
        except Exception as e:
            print(f"validate_constitution: code graph unavailable ({type(e).__name__}: {e}) - going on without it")
            graph = None
    structure = graph.structure_hash() if graph else ""
    if not structure:
        # Graph unavailable now (--no-graph, failure, no code): the structure cannot be checked, so the one of the
        # last --stamp applies. Without this, a document stamped with the graph would look outdated just because it is missing.
        structure = ((read_manifest(paths).get("documentos", {}).get("architecture.md") or {}).get("arquivos") or {}).get(GRAPH_SOURCE, "")
    sources = Sources(args.root, structure)

    if args.stamp:
        print(f"Constitution - stamp (today {today})")
        return stamp_docs(paths, args.stamp, today, sources, jp.resolve_language(getattr(args, "company", None), args.language))

    if args.plan:
        base = paths.constitution
        print(f"Constitution - plan (today {today}, maximum age {args.max_age} days, grace period {args.min_age} days)")
        print(f"  project: {paths.project}  ->  {base}")
        print(f"  current {al.both('fontes_hash')}: " + ", ".join(f"{d[:-3]} {sources.hashes[d]} ({len(sources.files[d])})" for d in DOCS)
              + f" - {sources.count} source file(s) in {sources.root}")
        if sources.structure and graph and graph.files:
            print(f"  code structure (graph): {sources.structure} - {len(graph.files)} files, {len(graph.groups(3))} folders with code; "
                  "source of Components, Folder structure and Integrations of architecture.md")
        elif sources.structure:
            print(f"  code structure (graph): not checked now - the one of the last --stamp applies ({sources.structure})")
        manifest = read_manifest(paths)
        if os.path.isdir(base):
            migrated = restamp_without_graph(paths, sources, manifest, today)
            if migrated:
                print(f"  hash rewritten with the code structure (sources unchanged, date kept): {', '.join(migrated)}")
                manifest = read_manifest(paths)
        for name in DOCS:
            path = os.path.join(base, name)
            action, why = plan_action(path, today, args.max_age, sources, args.min_age)
            print(f"  {action:<10} Constitution/{name:<16} {why}")
            if action == "UPDATE" and "sources" in why:
                meta, _ = vj.parse_frontmatter(read_lines(path)[1])
                meta = meta or {}
                for line in describe_changes(manifest, sources, name, meta.get("fontes_hash", ""),
                                             vj.parse_date(meta.get("atualizado_em")), read_raw(path)[1]):
                    print(f"  {'':<10} {'':<29} {line}")
        if args.jira:
            path = paths.jira_file(args.jira)
            action = "EXISTS" if os.path.isfile(path) else "GENERATE"
            why = "reuse or update at the user's request (references/jira.md)" if action == "EXISTS" else "run the jira-history agent"
            print(f"  {action:<10} Constitution/jira/{jp.jira_filename(args.jira):<11} {why}")
        return 0

    idioma = jp.resolve_language(getattr(args, "company", None), args.language)
    results = run_gate(paths, args.jira, today, args.max_age, idioma, args.resuming, sources, args.min_age,
                       graph, args.strict_fidelity)
    total_e = total_w = 0
    for label, path, errors, warnings in results:
        status = "ERROR" if errors else ("WARN" if warnings else "OK")
        print(f"[{status}] {label}")
        for w in warnings:
            print(f"  WARN  {w}")
        for e in errors:
            print(f"  ERROR {e}")
        total_e += len(errors)
        total_w += len(warnings)
    fail = total_e or (total_w and args.strict)
    print(f"\nvalidate_constitution: {total_e} error(s), {total_w} warning(s) in {paths.constitution}")
    return 1 if fail else 0


if __name__ == "__main__":
    import gate_signal  # tells the statistics this run, when no hook of the tool does
    raise SystemExit(gate_signal.run("validate_constitution", main))
