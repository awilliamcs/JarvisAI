#!/usr/bin/env python3
"""
jev_decide.py - catalog of the decisions assisted by the JEV (TypeSafe "System One") in Jarvis IA.

Each decision has a name, questions versioned here (in English, the model's primary language),
confidence thresholds and an interpretation. The LLM calls the decision, reads the JSON and follows the rule:

  action = act    -> follow the answer without deliberating (confidence >= `act` threshold)
           hint   -> use it as a hint; the decision is still yours (>= `hint` threshold)
           defer  -> decide as you do today, without the JEV (below `hint`)
           shadow -> shadow mode: decide as you do today; the answer is only recorded for calibration
           unavailable -> JEV turned off/no key/no network: decide as you do today (exit 3)

CLI decisions (jarvis-dev, `jev` block of the COMPANY of --company):
  scope        Constitution: scope Pequeno/Médio/Grande/Complexo (Score)
  spec         Closing of the Specify, ONE call over spec.md: the 9 implicit dimensions, "is the discuss needed?",
               the sensitive surface and "can the Plan be skipped?" (17 Nouls, evaluated in parallel)
  agent        Tasks: specialist agent per task, or NONE (Choice over documents/agents-index.md); with
               --tasks-file, ALL the tasks of a tasks.md in one call (+ atomic? + code layer + gate hint)
  dimensions   Specify: 9 dimensions of implicit requirements + "is the discuss needed?" (10 Nouls) - part of `spec`
  sensitive    Specify/Plan/Tasks: sensitive surface (auth, secrets, PII, upload, payment) (Nouls) - part of `spec`
  skip-plan    Closing of the Specify: can the Plan be skipped? (Nouls) - part of `spec`
  uat          Execute (after PASS): interactive UAT? (Nouls)
Router decision (`jarvis` skill, ROOT `jev` block, implicit --global):
  route        request -> agent, jarvis-quick, jarvis-dev or jarvis-docs (Choice) + sensitive surface (Nouls); with
               --root <repo>, the script itself collects the repository signals (manifests, infra)
Functions used by the scripts (no CLI): lesson_dedup, lesson_relevance, filter_items (digest),
  spec_criteria (validate_spec --jev), task_check (validate_tasks --jev).

Usage:
  python3 <jarvis-root>/scripts/jev_decide.py catalog
  python3 <jarvis-root>/scripts/jev_decide.py scope --company acme --request "..." [--card-file F] [--files-touched N]
  python3 <jarvis-root>/scripts/jev_decide.py spec --company acme --spec-file <spec.md> [--request "..."]
  python3 <jarvis-root>/scripts/jev_decide.py agent --company acme --tasks-file <tasks.md>
  python3 <jarvis-root>/scripts/jev_decide.py agent --company acme --title "T3: ..." --where "src/x.py" --text "..."
  python3 <jarvis-root>/scripts/jev_decide.py dimensions --company acme --spec-file <spec.md>
  python3 <jarvis-root>/scripts/jev_decide.py sensitive --company acme (--text "..." | --file F)
  python3 <jarvis-root>/scripts/jev_decide.py skip-plan --company acme --spec-file <spec.md>
  python3 <jarvis-root>/scripts/jev_decide.py uat --company acme --spec-file <spec.md>
  python3 <jarvis-root>/scripts/jev_decide.py route --request "..." [--root <repo> | --signals "go.mod, package.json"]
  All of them accept --llm-answer "<your answer>" [--why "<one line>"] (records the final answer and whether it
  agreed with the JEV - in shadow mode, or when you overrode an act/hint), --task <ID> (statistics), --no-cache,
  --config and --json (the full record: thresholds, usage, latency, cache, probabilities).

Output: one compact JSON per decision on stdout (answer, confidence, action, detail, summary); --json = full record.
Per-item decisions (dimensions, sensitive, spec, agent --tasks-file) carry an `action` per item: `act` when the item
is clearly in or clearly out, `hint` only for the items in the doubt band - the global action is `act` when no item
is in doubt, so that the LLM only rereads what the JEV could not settle.
Exit codes: 0 ok (including defer/shadow); 2 usage error; 3 JEV unavailable.
"""

import argparse
import json
import os
import re
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import artifact_labels as al  # noqa: E402
import jarvis_paths as jp  # noqa: E402
import jev  # noqa: E402

JARVIS_ROOT = os.path.dirname(SCRIPT_DIR)  # <jarvis-root>/scripts -> <jarvis-root>
AGENTS_INDEX = os.path.join(JARVIS_ROOT, "documents", "agents-index.md")
SCOPES = ["Pequeno", "Médio", "Grande", "Complexo"]
TEXT_MAX = 20_000  # per free-text field (jev.py still limits the whole state)

# Default thresholds per decision (confidence 0..1). Override them in the `jev.thresholds.<decision>` block.
THRESHOLDS = {
    "scope": {"act": 0.60, "hint": 0.35},
    "agent": {"act": 0.70, "hint": 0.40},
    "dimensions": {"act": 0.60, "hint": 0.35},   # per dimension: p>=act presente, hint<=p<act revisar (doubt band), p<hint n/a
    "sensitive": {"act": 0.60, "hint": 0.35},    # per surface: p>=act sensitive, hint<=p<act doubt, p<hint not sensitive
    "spec": {"act": 0.60, "hint": 0.35},         # the combined Specify decision uses the same band for every item
    "skip-plan": {"act": 0.60, "hint": 0.30},
    "uat": {"act": 0.60, "hint": 0.30},
    "route": {"act": 0.70, "hint": 0.45},
    "lesson-dedup": {"act": 0.80, "hint": 0.50},
    "lesson-relevance": {"act": 0.35, "hint": 0.00},  # minimum p to keep a lesson
    "filter-items": {"act": 0.20, "hint": 0.00},      # minimum p to keep a digest item
    "spec-criteria": {"act": 0.50, "hint": 0.00},     # p below this becomes a warning
    "task-check": {"act": 0.40, "hint": 0.00},        # p of "atomic" below this becomes a warning
}
CATALOG = {
    "scope": "Constitution: scope Pequeno/Médio/Grande/Complexo from the request and the card (Score)",
    "spec": "Closing of the Specify, one call: dimensions + discuss + sensitive surface + skip the Plan? (17 Nouls)",
    "agent": "Tasks: specialist agent per task, or NONE (Choice over documents/agents-index.md); --tasks-file = all the tasks in one call",
    "dimensions": "Specify: 9 dimensions of implicit requirements + is the discuss needed? (Nouls; part of `spec`)",
    "sensitive": "Specify/Plan/Tasks: sensitive surface - auth, secrets, PII, upload, payment (Nouls; part of `spec`)",
    "skip-plan": "Closing of the Specify: can the Plan be skipped? (Nouls; part of `spec`)",
    "uat": "Execute after PASS: is an interactive UAT needed? (Nouls)",
    "route": "/jarvis router: request -> agent, jarvis-quick (compact flow), jarvis-dev or jarvis-docs (Choice) + sensitive surface; root jev block",
    "lesson-dedup": "lessons.py add --dedup: does an existing lesson say the same? (Choice; function)",
    "lesson-relevance": "lessons.py list --for: which lessons apply to the feature? (Nouls; function)",
    "filter-items": "validate_constitution.py --digest --for: relevant BR rules/glossary terms (Nouls; function)",
    "spec-criteria": "validate_spec.py --jev: is the criterion observable, single and unambiguous? (Nouls; function)",
    "task-check": "validate_tasks.py --jev: atomic task? code layer? (Noul + Choice; function)",
}
GLOBAL_DECISIONS = {"route"}

SENSITIVE_QUESTIONS = {
    "auth": "Does the text involve authentication, authorization, sessions, roles or permissions?",
    "secrets": "Does the text involve secrets, credentials, API keys, tokens or certificates?",
    "pii": "Does the text involve personal data (names, documents, e-mails, phones, addresses, health or financial data of people)?",
    "upload": "Does the text involve accepting files or uploads from users or external systems?",
    "payments": "Does the text involve payments, billing, refunds, invoices or money movement?",
}
DIMENSION_QUESTIONS = [
    ("Validação de entrada e limites", "input_validation",
     "Does the feature accept user or external input whose limits, formats or sanitization must be specified?"),
    ("Estados de falha / falha parcial", "failure_states",
     "Can the feature fail partially (timeouts, partial saves, rollbacks) in a way the specification must define?"),
    ("Idempotência / retry / tratamento de duplicatas", "idempotency",
     "Can the feature's operations be retried or arrive twice, so that idempotency or deduplication must be specified?"),
    ("Fronteiras de autenticação e rate limits", "auth_boundaries",
     "Does the feature expose an operation whose callers, permissions or rate limits must be specified?"),
    ("Concorrência / ordenação", "concurrency",
     "Can two actors or processes act on the same data at the same time, so that ordering or race conditions must be specified?"),
    ("Ciclo de vida / expiração de dados", "data_lifecycle",
     "Does the feature create or keep data whose retention, expiration, archival or deletion must be specified?"),
    ("Observabilidade", "observability",
     "Does operating this feature in production require logs, metrics or tracing to be specified?"),
    ("Falha de dependência externa", "external_dependency",
     "Does the feature call an external service, queue, API or system that may be unavailable?"),
    ("Integridade de transições de estado", "state_transitions",
     "Does the feature move an entity through states whose valid transitions and guards must be specified?"),
]
LAYER_CRITERIA = {
    "domain": "Business logic: service, use case, domain model, calculation or validation rule",
    "route": "HTTP route, controller, resolver, handler, consumer or any externally reachable surface",
    "repository": "Data access: repository, query, migration, schema change",
    "entity_config": "Entity, DTO, type, schema or configuration/wiring only, with no behavior",
    "frontend": "UI component, screen, form or client-side state",
    "infra": "Infrastructure, CI/CD, deployment, container or environment configuration",
    "tests_only": "Only test code or test fixtures",
    "other": "None of the above",
}
# Gate level the Tasks phase normally gives a task of each layer (a hint for the `Gate` field; the LLM confirms).
GATE_BY_LAYER = {"route": "full", "domain": "quick", "repository": "quick", "frontend": "quick", "tests_only": "quick",
                 "entity_config": "check", "infra": "check", "other": "quick"}
# Repository signals the router collects by itself (`route --root`): file at the root (or 2 levels down) -> signal.
REPO_SIGNALS = [
    ("go.mod", "Go (go.mod)"), ("package.json", "Node/TypeScript (package.json)"), ("pyproject.toml", "Python (pyproject.toml)"),
    ("requirements.txt", "Python (requirements.txt)"), ("pom.xml", "Java (pom.xml)"), ("build.gradle", "Java/Kotlin (gradle)"),
    ("build.gradle.kts", "Kotlin (gradle)"), ("Gemfile", "Ruby (Gemfile)"), ("composer.json", "PHP (composer.json)"),
    ("Cargo.toml", "Rust (Cargo.toml)"), ("Dockerfile", "Dockerfile"), ("docker-compose.yml", "docker-compose"),
    ("docker-compose.yaml", "docker-compose"), ("azure-pipelines.yml", "Azure Pipelines"), ("serverless.yml", "Serverless"),
    ("prisma", "Prisma"), ("migrations", "database migrations"), ("k8s", "Kubernetes manifests"), ("helm", "Helm charts"),
    ("terraform", "Terraform"), (".github/workflows", "GitHub Actions"),
]
NODE_FRAMEWORKS = ("react", "next", "vue", "nuxt", "angular", "svelte", "express", "fastify", "@nestjs/core", "hono",
                   "cypress", "playwright", "prisma", "typeorm", "sequelize", "mongoose")


# --------------------------------------------------------------------------- #
# Utilities
# --------------------------------------------------------------------------- #

def _text(value, limit=TEXT_MAX):
    value = (value or "").strip()
    return value if len(value) <= limit else value[:limit] + "\n[... truncated ...]"


def read_text(path, label):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except OSError as e:
        print(f"jev_decide: could not read {label} ({path}): {e}", file=sys.stderr)
        raise SystemExit(2)


def thresholds_for(name, cfg=None):
    t = dict(THRESHOLDS.get(name, {"act": 1.01, "hint": 1.01}))
    override = (cfg or {}).get("thresholds", {}).get(name) if cfg else None
    if isinstance(override, dict):
        for k in ("act", "hint"):
            try:
                if k in override:
                    t[k] = float(override[k])
            except (TypeError, ValueError):
                pass
    return t


def noul(instructions, criteria=None):
    q = {"type": "noul", "instructions": instructions}
    if criteria:
        q["criteria"] = criteria
    return q


def choice(instructions, criteria):
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


def score(instructions, criteria):
    return {"type": "score", "instructions": instructions, "criteria": criteria}


def p_of(answers, key, default=0.5):
    a = answers.get(key) if isinstance(answers, dict) else None
    try:
        return float(a.get("noul", default)) if isinstance(a, dict) else default
    except (TypeError, ValueError):
        return default


def top_choices(answer, n=3):
    probs = answer.get("probabilities") if isinstance(answer, dict) else None
    if not isinstance(probs, dict):
        return []
    rows = sorted(((k, float(v)) for k, v in probs.items()), key=lambda kv: -kv[1])
    return [{"option": k, "p": round(v, 3)} for k, v in rows[:n]]


def _norm_answer(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def band_status(p, t, high="presente", mid="revisar", low="n/a"):
    """Status of a per-item Noul against the decision's band: p>=act high, hint<=p<act mid (doubt), p<hint low."""
    return high if p >= float(t["act"]) else (mid if p >= float(t["hint"]) else low)


def item_action(p, t):
    """act when the item is clearly in or clearly out of the band; hint only inside the doubt band."""
    return "hint" if float(t["hint"]) <= p < float(t["act"]) else "act"


def global_action(item_actions):
    """act when no item is in doubt; hint otherwise (the LLM rereads only the items in doubt)."""
    return "hint" if any(a == "hint" for a in item_actions) else "act"


def repo_signals(root):
    """Repository signals for the router (`route --root`): manifests and infra at the root and two levels down, plus
    the frameworks named in package.json. Never reads source code; a few file names, one JSON. '' when nothing is found."""
    root = os.path.abspath(root or ".")
    if not os.path.isdir(root):
        return ""
    found = []
    skip = {"node_modules", ".git", "vendor", "dist", "build", "bin", "obj", ".venv", "venv", "__pycache__"}
    try:
        for base, dirs, files in os.walk(root):
            depth = os.path.relpath(base, root).count(os.sep) if base != root else 0
            dirs[:] = [d for d in dirs if d not in skip and not d.startswith(".") or d == ".github"]
            if depth >= 2:
                dirs[:] = []
            names = set(files) | set(dirs)
            for name, label in REPO_SIGNALS:
                if os.path.exists(os.path.join(base, name)) and label not in found:
                    found.append(label)
            for f in files:
                if f.endswith(".csproj") and "C# (.csproj)" not in found:
                    found.append("C# (.csproj)")
                elif f.endswith(".sln") and ".NET (.sln)" not in found:
                    found.append(".NET (.sln)")
                elif f.endswith(".tf") and "Terraform" not in found:
                    found.append("Terraform")
                elif f.endswith(".bicep") and "Azure Bicep" not in found:
                    found.append("Azure Bicep")
            if "package.json" in names and depth == 0:
                try:
                    with open(os.path.join(base, "package.json"), encoding="utf-8-sig") as f:
                        pkg = json.load(f)
                    deps = set(pkg.get("dependencies") or {}) | set(pkg.get("devDependencies") or {})
                    for fw in NODE_FRAMEWORKS:
                        if fw in deps:
                            found.append(f"npm: {fw}")
                except (OSError, ValueError):
                    pass
            if "Terraform" in found or any(f.endswith(".tf") for f in files):
                for f in files:
                    if f.endswith(".tf"):
                        try:
                            with open(os.path.join(base, f), encoding="utf-8", errors="ignore") as fh:
                                head = fh.read(20_000)
                            for prov in ("aws", "azurerm", "google"):
                                if re.search(rf'provider\s+"{prov}"', head) and f"terraform provider {prov}" not in found:
                                    found.append(f"terraform provider {prov}")
                        except OSError:
                            pass
                        break
    except OSError:
        pass
    return ", ".join(found[:24])


def md_section(text, title, kind=None):
    """Body of a `## title` (or ###) section of a markdown, without HTML comments; '' if missing.

    With `kind` (kind of the artifact in artifact_labels), `title` is the Portuguese name and the section is also
    found when the artifact uses the English structure; the body comes back as it is written in the file."""
    lines = text.splitlines()
    heads = lines
    if kind:
        canonical = al.canon(text, kind, values=False).splitlines()
        if len(canonical) == len(lines):
            heads = canonical
    start = None
    for i, ln in enumerate(heads):
        m = re.match(r"^#{1,3}\s+(.+?)\s*$", ln.strip())
        if m and m.group(1).strip().lower() == title.lower():
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for j in range(start, len(lines)):
        if re.match(r"^#{1,3}\s+\S", lines[j]):
            end = j
            break
    return re.sub(r"<!--.*?-->", "", "\n".join(lines[start:end]), flags=re.DOTALL).strip()


def artifact_language(args):
    """Language of the artifacts of the company of --company (English when it cannot be resolved)."""
    try:
        return jp.resolve_language(getattr(args, "company", None))
    except Exception:
        return al.DEFAULT_LANGUAGE


def spec_essentials(spec_text):
    """Slice of the spec that is enough to decide: problem, stories, criteria, edge cases, out of scope."""
    parts = {}
    for title in ("Problem Statement", "User Stories", "Out of Scope", "Edge Cases", "Casos de Borda"):
        body = md_section(spec_text, title)
        if body:
            parts[title.lower().replace(" ", "_")] = _text(body, 8000)
    if not parts:
        parts["spec"] = _text(spec_text, 24000)
    return parts


# --------------------------------------------------------------------------- #
# Agents index (documents/agents-index.md)
# --------------------------------------------------------------------------- #

AGENT_ROW_RE = re.compile(
    r"^\|\s*\[([a-z0-9-]+)\]\([^)]*\)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*$"
)


def load_agents(index_path=None):
    """List [{name, category, sentence, phase, internal}] from the index generated by setups/gen_agents_doc.py."""
    path = index_path or AGENTS_INDEX
    agents = []
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return agents
    for ln in lines:
        m = AGENT_ROW_RE.match(ln.strip())
        if not m:
            continue
        name, category, _model, _tools, sentence, phase = m.groups()
        agents.append({"name": name, "category": category, "sentence": sentence.rstrip("… ").strip(),
                       "phase": phase, "internal": any(k in phase.lower() for k in ("internal", "interno"))})
    return agents


def agent_criteria(agents):
    return {a["name"]: {"what": a["sentence"], "category": a["category"], "jarvis_dev_phase": a["phase"]}
            for a in agents if not a["internal"]}


# --------------------------------------------------------------------------- #
# CLI decisions
# --------------------------------------------------------------------------- #

def build_scope(args):
    state = {"request": _text(args.request)}
    if args.card_file:
        card = read_text(args.card_file, "--card-file")
        state["card_summary"] = _text(md_section(card, "Resumo", "jira") or md_section(card, "Descrição do card", "jira"), 6000)
        state["card_acceptance_criteria"] = _text(md_section(card, "Critérios de aceite", "jira"), 4000)
        state["card_code_enrichment"] = _text(md_section(card, "Enriquecimento pelo código", "jira"), 4000)
    n = args.files_touched
    if n is not None:
        state["files_already_identified"] = "none" if n <= 0 else ("1 to 3" if n <= 3 else ("4 to 10" if n <= 10 else "more than 10"))
    questions = {"scope": score(
        "How large is the software change described by `request` (and the card, if present)? Judge by the number of files, "
        "components and integrations involved, and by how ambiguous the request still is.",
        [
            "Small: at most three files, describable in one sentence, no new component, no new integration",
            "Medium: a clear feature with fewer than ten tasks, one or two components, patterns already known in the codebase",
            "Large: several components or layers, needs a technical blueprint and an ordered breakdown",
            "Complex: ambiguity or a new domain, several integrations, needs discussion before specification",
        ])}
    return state, questions


def interpret_scope(answers, args, t=None):
    a = answers.get("scope", {})
    try:
        s = float(a.get("score", 1.0))
    except (TypeError, ValueError):
        s = 1.0
    idx = max(0, min(3, int(round(s))))
    # `answer` stays in the canonical name (what `stats.py scope` and the thresholds know); `label` is the same
    # level in the artifacts' language, to write in the document.
    return SCOPES[idx], jev.confidence_of(a), {"score": round(s, 2), "probabilities": a.get("probabilities"), "levels": SCOPES,
                                               "label": al.name(SCOPES[idx], None, artifact_language(args))}


AGENT_BATCH_CHUNK = 12  # tasks per API call in `agent --tasks-file` (each task adds 3 questions to the state)


def read_tasks_file(path):
    """Tasks of a tasks.md (English or Portuguese structure): [{id, title, where, text, tests, gate, agent}]."""
    import validate_tasks  # late import: only the batch mode needs the parser of the gate
    try:
        lines = al.read(path, "tasks").splitlines()
    except OSError as e:
        print(f"jev_decide: could not read --tasks-file ({path}): {e}", file=sys.stderr)
        raise SystemExit(2)
    tasks = validate_tasks.parse_tasks(lines)
    bodies = validate_tasks.parse_task_bodies(lines)
    out = []
    for tid, t in tasks.items():
        body = bodies.get(tid, {})
        text = body.get("text", "")
        m = re.search(r"^\s*-?\s*\*{0,2}Agent\*{0,2}\s*:\s*(.+?)\s*$", text, re.IGNORECASE | re.MULTILINE)
        out.append({"id": tid, "title": body.get("title", ""), "where": t.get("where") or "", "text": text,
                    "tests": t.get("tests"), "gate": t.get("gate"), "agent": (agent_name(m.group(1)) if m else None)})
    return out


def agent_name(value):
    """`NONE (or the specialist...)`, `\\`postgres-dba\\` (JEV)` -> the bare name (NONE/none/nenhum -> NONE)."""
    v = re.split(r"[\s(,;]", str(value or "").strip().strip("`*").strip("`"), 1)[0].strip("`*").strip()
    return "NONE" if v.lower() in ("none", "nenhum", "nenhuma", "-", "") else v


def _agent_criteria_or_exit(args):
    agents = load_agents(args.agents_index)
    criteria = agent_criteria(agents)
    if not criteria:
        print(f"jev_decide: agents index not found or empty ({args.agents_index or AGENTS_INDEX})", file=sys.stderr)
        raise SystemExit(2)
    criteria["NONE"] = {"what": "Mechanical or trivial task: configuration, wiring, DTOs, entities or simple CRUD on an "
                                "established pattern; needs no specialist"}
    return criteria


def build_agent_batch(args):
    """One call (per chunk of tasks) for every task of a tasks.md: agent + atomic? + code layer."""
    criteria = _agent_criteria_or_exit(args)
    tasks = read_tasks_file(args.tasks_file)
    if not tasks:
        print(f"jev_decide agent: no task (### T[N]:) found in {args.tasks_file}", file=sys.stderr)
        raise SystemExit(2)
    batches = []
    for _off, chunk in _chunks(tasks, AGENT_BATCH_CHUNK):
        state = {"tasks": {t["id"]: {"title": _text(t["title"], 300), "where": _text(t["where"], 500),
                                     "description": _text(t["text"], 2500)} for t in chunk}}
        if args.context:
            state["project_context"] = _text(args.context, 4000)
        questions = {}
        for t in chunk:
            ref = f"tasks.{t['id']}"
            questions[f"{t['id']}__agent"] = choice(
                f"Which specialist agent should execute the implementation task `{ref}`? Choose by the stack and the kind "
                f"of artifact the task produces. Pick NONE when the task is mechanical or trivial and needs no specialist.",
                criteria)
            questions[f"{t['id']}__atomic"] = noul(
                f"Is task `{ref}` a single deliverable - one component, one function, one endpoint or one file change - "
                f"rather than several deliverables bundled together?")
            questions[f"{t['id']}__layer"] = choice(f"Which kind of code does task `{ref}` mainly create or modify?", LAYER_CRITERIA)
        batches.append((state, questions))
    return batches, tasks


def interpret_agent_batch(answers, tasks, t, atomic_t):
    rows, items, actions, confs = [], {}, [], []
    for task in tasks:
        tid = task["id"]
        a = answers.get(f"{tid}__agent", {})
        conf = jev.confidence_of(a)
        action = jev.action_for(conf, t)
        la = answers.get(f"{tid}__layer", {})
        layer, lconf = la.get("choice"), round(jev.confidence_of(la), 3)
        atomic_p = round(p_of(answers, f"{tid}__atomic"), 3)
        row = {"task": tid, "agent": a.get("choice"), "confidence": round(conf, 3), "action": action, "top": top_choices(a),
               "atomic_p": atomic_p, "atomic_warning": atomic_p < float(atomic_t["act"]),
               "layer": layer, "layer_confidence": lconf,
               "gate_hint": GATE_BY_LAYER.get(layer) if layer and lconf >= 0.5 else None}
        if task.get("agent"):
            row["current_agent"] = task["agent"]
        rows.append(row)
        items[tid] = a.get("choice")
        actions.append(action)
        confs.append(conf)
    counts = {}
    for v in items.values():
        counts[v] = counts.get(v, 0) + 1
    picked = ", ".join(f"{k}×{n}" if n > 1 else str(k) for k, n in sorted(counts.items(), key=lambda kv: (-kv[1], str(kv[0]))))
    doubt = [r["task"] for r in rows if r["action"] != "act"]
    answer = (f"{len(rows)} task(s): {picked}" + (f" · in doubt: {', '.join(doubt)}" if doubt else " · all settled"))
    conf = min(confs) if confs else 0.0
    return answer, round(conf, 3), {"tasks": rows, "items": items, "review": doubt,
                                     "action": "defer" if all(x == "defer" for x in actions) else global_action(actions)}


def build_agent(args):
    if getattr(args, "tasks_file", None):
        return build_agent_batch(args)
    criteria = _agent_criteria_or_exit(args)
    task = {}
    if args.task_file:
        task["markdown"] = _text(read_text(args.task_file, "--task-file"), 6000)
    if args.title:
        task["title"] = _text(args.title, 500)
    if args.where:
        task["where"] = _text(args.where, 1000)
    if args.text:
        task["description"] = _text(args.text, 6000)
    if not task:
        print("jev_decide agent: pass --task-file, or --title/--where/--text", file=sys.stderr)
        raise SystemExit(2)
    state = {"task": task}
    if args.context:
        state["project_context"] = _text(args.context, 4000)
    questions = {"agent": choice(
        "Which specialist agent should execute the implementation task in `task`? Choose by the stack and the kind of "
        "artifact the task produces. Pick NONE when the task is mechanical or trivial and needs no specialist.",
        criteria)}
    return state, questions


def interpret_agent(answers, _args, t=None):
    a = answers.get("agent", {})
    return a.get("choice"), jev.confidence_of(a), {"top": top_choices(a)}


DISCUSS_QUESTION = ("Does the user-visible behavior of this feature admit several valid product approaches (layout, "
                    "interaction, error style, response format) that the text does not decide?")
SKIP_PLAN_QUESTIONS = {
    "architectural": "Does implementing this feature require an architectural decision, a new pattern, a new dependency "
                     "or a new integration with another system?",
    "multi_component": "Does the implementation touch more than one component or layer whose interactions need to be "
                       "planned before breaking it into tasks?",
}


def build_dimensions(args):
    spec = read_text(args.spec_file, "--spec-file")
    state = {"feature": spec_essentials(spec)}
    if args.request:
        state["request"] = _text(args.request, 4000)
    questions = {slug: noul(q) for _name, slug, q in DIMENSION_QUESTIONS}
    questions["discuss"] = noul(DISCUSS_QUESTION)
    return state, questions


def _dimensions_detail(answers, args, t):
    """Rows of the 9 dimensions + discuss, with the status and the action per item against the band `t`."""
    rows = []
    language = artifact_language(args)
    for name, slug, _q in DIMENSION_QUESTIONS:
        p = p_of(answers, slug)
        rows.append({"dimension": name, "label": al.name(name, "clarify", language), "key": slug, "p": round(p, 3),
                     "status": band_status(p, t), "action": item_action(p, t)})
    discuss_p = p_of(answers, "discuss")
    discuss = {"p": round(discuss_p, 3), "recommended": discuss_p >= float(t["act"]),
               "status": band_status(discuss_p, t, "recommended", "to be confirmed", "not needed"),
               "action": item_action(discuss_p, t)}
    present = sum(1 for r in rows if r["status"] == "presente")
    review = [r["key"] for r in rows if r["action"] == "hint"]
    return rows, discuss, present, review


def interpret_dimensions(answers, args, t=None):
    t = t or THRESHOLDS["dimensions"]
    rows, discuss, present, review = _dimensions_detail(answers, args, t)
    answer = f"{present} dimension(s) present; discuss {discuss['status']}"
    conf = min([abs(r["p"] - 0.5) * 2 for r in rows] + [abs(discuss["p"] - 0.5) * 2]) if rows else 0.0
    return answer, round(conf, 3), {"dimensions": rows, "discuss": discuss, "review": review,
                                     "action": global_action([r["action"] for r in rows] + [discuss["action"]])}


def build_sensitive(args):
    text = args.text or (read_text(args.file, "--file") if args.file else "")
    if not text.strip():
        print("jev_decide sensitive: pass --text or --file", file=sys.stderr)
        raise SystemExit(2)
    return {"text": _text(text, 24000)}, {k: noul(q) for k, q in SENSITIVE_QUESTIONS.items()}


def _sensitive_detail(answers, t):
    flags = {k: round(p_of(answers, k), 3) for k in SENSITIVE_QUESTIONS}
    actions = {k: item_action(p, t) for k, p in flags.items()}
    hits = [k for k, p in flags.items() if p >= float(t["act"])]
    doubt = [k for k, a in actions.items() if a == "hint"]
    answer = ("sensitive: " + ", ".join(hits)) if hits else "no sensitive surface"
    if doubt:
        answer += f" · in doubt: {', '.join(doubt)}"
    return answer, {"flags": flags, "actions": actions, "security_specialist": bool(hits), "review": doubt,
                    "action": global_action(actions.values())}


def interpret_sensitive(answers, _args, t=None):
    t = t or THRESHOLDS["sensitive"]
    answer, detail = _sensitive_detail(answers, t)
    conf = min(abs(p - 0.5) * 2 for p in detail["flags"].values()) if detail["flags"] else 0.0
    return answer, round(conf, 3), detail


def build_skip_plan(args):
    spec = read_text(args.spec_file, "--spec-file")
    return {"feature": spec_essentials(spec)}, {k: noul(q) for k, q in SKIP_PLAN_QUESTIONS.items()}


def _skip_plan_detail(answers):
    risk = max(p_of(answers, "architectural"), p_of(answers, "multi_component"))
    answer = "plan" if risk >= 0.50 else "skip"
    return answer, round(abs(risk - 0.5) * 2, 3), {"architectural": round(p_of(answers, "architectural"), 3),
                                                   "multi_component": round(p_of(answers, "multi_component"), 3)}


def interpret_skip_plan(answers, _args, t=None):
    return _skip_plan_detail(answers)


def build_spec(args):
    """Closing of the Specify in ONE call: dimensions + discuss + sensitive surface + skip the Plan?, over spec.md."""
    spec = read_text(args.spec_file, "--spec-file")
    state = {"feature": spec_essentials(spec)}
    if args.request:
        state["request"] = _text(args.request, 4000)
    questions = {slug: noul(q) for _name, slug, q in DIMENSION_QUESTIONS}
    questions["discuss"] = noul(DISCUSS_QUESTION)
    questions.update({f"sensitive__{k}": noul(q.replace("the text", "the feature")) for k, q in SENSITIVE_QUESTIONS.items()})
    questions.update({f"plan__{k}": noul(q) for k, q in SKIP_PLAN_QUESTIONS.items()})
    return state, questions


def interpret_spec(answers, args, t=None):
    t = t or THRESHOLDS["spec"]
    rows, discuss, present, review = _dimensions_detail(answers, args, t)
    sens_answers = {k: answers.get(f"sensitive__{k}", {}) for k in SENSITIVE_QUESTIONS}
    sens_answer, sens = _sensitive_detail(sens_answers, t)
    plan_answers = {k: answers.get(f"plan__{k}", {}) for k in SKIP_PLAN_QUESTIONS}
    plan_answer, plan_conf, plan_detail = _skip_plan_detail(plan_answers)
    plan_t = thresholds_for("skip-plan", getattr(args, "_cfg", None))
    plan_action = jev.action_for(plan_conf, plan_t)
    plan = dict(plan_detail, answer=plan_answer, confidence=plan_conf, action=plan_action)
    actions = [r["action"] for r in rows] + [discuss["action"]] + list(sens["actions"].values()) + [plan_action]
    review_all = [f"dimension:{k}" for k in review] + (["discuss"] if discuss["action"] == "hint" else []) \
        + [f"sensitive:{k}" for k in sens["review"]] + (["skip-plan"] if plan_action != "act" else [])
    answer = (f"{present} dimension(s) present · discuss {discuss['status']} · {sens_answer} · "
              f"plan: {plan_answer}" + (f" · in doubt: {', '.join(review_all)}" if review_all else " · all settled"))
    conf = min([abs(r["p"] - 0.5) * 2 for r in rows] + [abs(discuss["p"] - 0.5) * 2]
               + [abs(p - 0.5) * 2 for p in sens["flags"].values()] + [plan_conf])
    return answer, round(conf, 3), {"dimensions": rows, "discuss": discuss,
                                     "sensitive": {k: v for k, v in sens.items() if k != "action"},
                                     "skip_plan": plan, "review": review_all, "action": global_action(actions)}


def build_uat(args):
    spec = read_text(args.spec_file, "--spec-file")
    return {"feature": spec_essentials(spec)}, {
        "user_facing": noul("Is this feature used directly by end users through a screen, form, app or interactive flow?"),
        "complex_interaction": noul("Does the feature have multi-step or stateful interactive behavior that is hard to "
                                    "verify with automated tests alone?"),
    }


def interpret_uat(answers, _args, t=None):
    s = min(p_of(answers, "user_facing"), p_of(answers, "complex_interaction"))
    return ("uat" if s >= 0.50 else "skip"), round(abs(s - 0.5) * 2, 3), {
        "user_facing": round(p_of(answers, "user_facing"), 3),
        "complex_interaction": round(p_of(answers, "complex_interaction"), 3)}


ROUTE_CATEGORIES = {  # category of the index <- how the user says it ("time de design", "alguém de infra")
    "development": "development", "desenvolvimento": "development", "dev": "development",
    "infrastructure": "infrastructure", "infraestrutura": "infrastructure", "infra": "infrastructure",
    "database": "database", "banco": "database", "banco-de-dados": "database", "dados": "database",
    "business": "business", "negocio": "business", "negócio": "business", "produto": "business",
    "design": "design", "ux": "design",
    "tools": "tools", "ferramentas": "tools",
}
SECOND_AGENT_MIN_P = 0.30  # a second agent with probability >= this becomes a combination hint (never added on its own)


def build_route(args):
    agents = load_agents(args.agents_index)
    criteria = agent_criteria(agents)
    if not criteria:
        print(f"jev_decide: agents index not found or empty ({args.agents_index or AGENTS_INDEX})", file=sys.stderr)
        raise SystemExit(2)
    category = getattr(args, "category", None)
    if category:
        cat = ROUTE_CATEGORIES.get(category.strip().lower())
        criteria = {k: v for k, v in criteria.items() if v.get("category") == cat}
        if not criteria:
            print(f"jev_decide: unknown category or category without routable agents: {category} "
                  f"(use {', '.join(sorted(set(ROUTE_CATEGORIES.values())))})", file=sys.stderr)
            raise SystemExit(2)
    else:
        criteria["jarvis-quick"] = {"what": "A small code change to implement now through the compact flow: at most three "
                                            "files, one logical change describable in one sentence, no new component, "
                                            "integration or migration, no sensitive surface (auth, secrets, PII, payments); "
                                            "it still gets tests, a gate, a commit and a code review"}
        criteria["jarvis-dev"] = {"what": "A feature to plan and implement end to end with spec, tasks, verification and "
                                           "delivery (spec-driven development flow): several files or components, a new "
                                           "integration or migration, an ambiguous request or a Jira epic; also PR text "
                                           "or manual tests of such a feature"}
        criteria["jarvis-docs"] = {"what": "Documentation of a system as a whole, without changing code: document a legacy "
                                           "or monolith (as-is: architecture, domain, business rules, data, APIs), design "
                                           "the target architecture of a migration to microservices (to-be: services, "
                                           "contracts, migration plan) or update that documentation after development, "
                                           "optionally published to Confluence"}
    criteria["none"] = {"what": "No listed specialist fits: a plain question, a greeting or something outside software work"}
    state = {"request": _text(args.request, 8000)}
    signals = args.signals
    if not signals and getattr(args, "root", ".") not in (None, "", "."):
        signals = repo_signals(args.root)  # the router runs before any file is read: the script looks for the manifests
    if signals:
        state["repository_signals"] = _text(signals, 2000)
    questions = {"route": choice(
        "Which agent, the jarvis-quick compact flow, the jarvis-dev or the jarvis-docs should handle the user's `request`? An "
        "agent when no code of the repository changes (question, review, analysis, diagram, one document, estimate); "
        "jarvis-docs for the documentation of a whole system (as-is, to-be, migration, update after development); "
        "jarvis-quick or jarvis-dev when code is to be implemented, by the size of the change. Choose by the stack named or visible in "
        "`repository_signals`, the artifact asked for and the verb (design, implement, review, debug, estimate, document).",
        criteria)}
    questions.update({k: noul(q) for k, q in SENSITIVE_QUESTIONS.items()})
    return state, questions


def interpret_route(answers, _args, t=None):
    a = answers.get("route", {})
    flags = {k: round(p_of(answers, k), 3) for k in SENSITIVE_QUESTIONS}
    hits = [k for k, p in flags.items() if p >= 0.60]
    top = top_choices(a)
    second = next((c["option"] for c in top[1:2] if c["p"] >= SECOND_AGENT_MIN_P
                   and c["option"] not in ("none", "jarvis-dev", "jarvis-quick", "jarvis-docs", a.get("choice"))), None)
    return a.get("choice"), jev.confidence_of(a), {"top": top, "sensitive": flags,
                                                   "add_security_specialist": bool(hits) and a.get("choice") not in ("security-specialist", "none"),
                                                   "second_agent_hint": second}


DECISIONS = {
    "scope": (build_scope, interpret_scope),
    "spec": (build_spec, interpret_spec),
    "agent": (build_agent, interpret_agent),
    "dimensions": (build_dimensions, interpret_dimensions),
    "sensitive": (build_sensitive, interpret_sensitive),
    "skip-plan": (build_skip_plan, interpret_skip_plan),
    "uat": (build_uat, interpret_uat),
    "route": (build_route, interpret_route),
}
ACTION_TEXT = {
    "act": "follow the answer",
    "hint": "use it as a hint; the decision is yours",
    "defer": "low confidence: decide as you do today",
    "shadow": "shadow mode: decide as you do today (answer only recorded for calibration)",
}


COMPACT_DROP = ("thresholds", "usage", "latency_ms", "cached", "model", "company")
COMPACT_DETAIL_DROP = ("levels", "probabilities", "items")


def compact_result(result):
    """The compact record the LLM reads by default (--json prints everything): no thresholds, usage, latency, cache,
    model, company, nor the probability tables of the scope. `scope` (company/global) and `shadow` stay."""
    out = {k: v for k, v in result.items() if k not in COMPACT_DROP}
    if not out.get("shadow"):
        out.pop("shadow", None)
    detail = out.get("detail")
    if isinstance(detail, dict):
        out["detail"] = {k: v for k, v in detail.items() if k not in COMPACT_DETAIL_DROP}
    return out


def run_decision(name, args):
    build, interpret = DECISIONS[name]
    global_scope = name in GLOBAL_DECISIONS and not getattr(args, "company", None)
    try:
        cfg = jev.resolve(getattr(args, "company", None), global_scope or getattr(args, "global_scope", False), args.config)
    except jev.JevUnavailable as e:
        print(json.dumps({"decision": name, "action": "unavailable", "reason": str(e),
                          "summary": f"JEV ({name}): unavailable - {e}. Decide as you do today."}, ensure_ascii=False))
        return jev.EXIT_UNAVAILABLE
    args._cfg = cfg
    built = build(args)
    t = thresholds_for(name, cfg)
    batch_tasks = None
    if name == "agent" and isinstance(built[0], list):  # --tasks-file: one call per chunk, one record
        batches, batch_tasks = built
    else:
        batches = [built]
    answers, data = {}, {}
    try:
        for state, questions in batches:
            data = jev.system_one(cfg, state, questions, cache=not args.no_cache)
            answers.update(data.get("answers", {}))
    except jev.JevUnavailable as e:
        print(json.dumps({"decision": name, "action": "unavailable", "reason": str(e),
                          "summary": f"JEV ({name}): unavailable - {e}. Decide as you do today."}, ensure_ascii=False))
        return jev.EXIT_UNAVAILABLE
    if batch_tasks is not None:
        answer, confidence, detail = interpret_agent_batch(answers, batch_tasks, t, thresholds_for("task-check", cfg))
    else:
        answer, confidence, detail = interpret(answers, args, t)
    # Per-item decisions settle their own global action (act = no item in doubt); the others use the confidence band.
    action = detail.pop("action", None) if isinstance(detail, dict) else None
    if cfg["shadow"]:
        action = "shadow"
    elif not action:
        action = jev.action_for(confidence, t)
    inp = sum(c["input_tokens"] for c in jev._CALLS)
    out = sum(c["output_tokens"] for c in jev._CALLS)
    agree = None
    if args.llm_answer is not None:
        agree = _norm_answer(args.llm_answer) == _norm_answer(answer)
    result = {
        "decision": name, "scope": cfg["scope"], "company": cfg["company"], "model": data.get("model") or cfg["model"],
        "shadow": cfg["shadow"], "answer": answer, "confidence": round(float(confidence), 3), "action": action,
        "thresholds": t, "detail": detail, "usage": {"input_tokens": inp, "output_tokens": out, "cost_usd": jev.cost_usd(inp)},
        "latency_ms": sum(c["latency_ms"] for c in jev._CALLS), "cached": bool(jev._CALLS) and all(c["cached"] for c in jev._CALLS),
    }
    if agree is not None:
        result["llm_answer"], result["agree"] = args.llm_answer, agree
        if getattr(args, "why", None):
            result["why"] = args.why
    result["summary"] = (f"JEV ({name}): {answer} · confidence {result['confidence']:.2f} → {ACTION_TEXT[action]}"
                         + (f" · LLM {'agreed' if agree else 'disagreed'}" if agree is not None else ""))
    extra = {}
    if batch_tasks is not None:  # per-task answers, so that the statistics can reconcile them with the approved tasks.md
        extra["items"] = detail.get("items")
    if agree is not None and getattr(args, "why", None):
        extra["note"] = args.why[:200]
    jev.record_calls(args, cfg, name, action, confidence=result["confidence"], answer=answer, agree=agree, extra=extra)
    print(json.dumps(result if getattr(args, "json_full", False) else compact_result(result), ensure_ascii=False, indent=2))
    return 0


# --------------------------------------------------------------------------- #
# Functions used by the scripts (gates, lessons, digest) - no CLI of their own
# --------------------------------------------------------------------------- #

def _chunks(items, size):
    for i in range(0, len(items), size):
        yield i, items[i:i + size]


def lesson_dedup(cfg, text, candidates):
    """Which existing lesson says the same as `text`? candidates = [{id, text}]. Returns (id|None, confidence, top)."""
    if not candidates:
        return None, 0.0, []
    criteria = {c["id"]: c["text"] for c in candidates[:200]}
    criteria["none"] = "No existing lesson states the same rule"
    data = jev.system_one(cfg, {"new_lesson": _text(text, 1000), "existing_lessons": criteria},
                          {"same_as": choice("Which existing lesson states the same general rule as `new_lesson`? Two lessons "
                                             "are the same when a team would apply them identically, even if worded differently. "
                                             "Choose none when no existing lesson matches.", criteria)})
    a = data.get("answers", {}).get("same_as", {})
    picked = a.get("choice")
    return (None if picked == "none" else picked), jev.confidence_of(a), top_choices(a)


def lesson_relevance(cfg, feature_text, lessons):
    """p of each lesson applying to the feature: {id: p}. lessons = [{id, text}]."""
    out = {}
    for _off, chunk in _chunks(lessons, 40):
        state = {"feature": _text(feature_text, 6000), "lessons": {l["id"]: l["text"] for l in chunk}}
        questions = {l["id"]: noul(f"Would applying lesson `lessons.{l['id']}` change how a team specifies, plans or tests "
                                   f"the feature described in `feature`?") for l in chunk}
        answers = jev.system_one(cfg, state, questions).get("answers", {})
        for l in chunk:
            out[l["id"]] = round(p_of(answers, l["id"]), 3)
    return out


def filter_items(cfg, feature_text, items, kind="business rule"):
    """p of each item (BR rule, glossary term) being relevant to the feature: {id: p}. items = [{id, text}]."""
    out = {}
    for _off, chunk in _chunks(items, 40):
        state = {"feature": _text(feature_text, 6000), "items": {it["id"]: _text(it["text"], 800) for it in chunk}}
        questions = {it["id"]: noul(f"Is the {kind} `items.{it['id']}` relevant to specifying, implementing or testing the "
                                    f"feature described in `feature`?") for it in chunk}
        answers = jev.system_one(cfg, state, questions).get("answers", {})
        for it in chunk:
            out[it["id"]] = round(p_of(answers, it["id"]), 3)
    return out


def spec_criteria(cfg, criteria):
    """Semantic lint of the acceptance criteria. criteria = [{id, text}] -> {id: {observable, single, unambiguous}}."""
    out = {}
    for _off, chunk in _chunks(criteria, 25):
        state = {"criteria": {c["id"]: _text(c["text"], 1000) for c in chunk}}
        questions = {}
        for c in chunk:
            ref = f"criteria.{c['id']}"
            questions[f"{c['id']}__observable"] = noul(
                f"Does acceptance criterion `{ref}` define an observable, testable outcome (a specific status, value, "
                f"message, limit or state) rather than a vague quality such as 'fast', 'properly' or 'as expected'?")
            questions[f"{c['id']}__single"] = noul(
                f"Does `{ref}` state exactly one requirement, rather than two or more behaviors joined together?")
            questions[f"{c['id']}__unambiguous"] = noul(
                f"Does `{ref}` have a single reasonable interpretation for a developer writing the test?")
        answers = jev.system_one(cfg, state, questions).get("answers", {})
        for c in chunk:
            out[c["id"]] = {k: round(p_of(answers, f"{c['id']}__{k}"), 3) for k in ("observable", "single", "unambiguous")}
    return out


def task_check(cfg, tasks):
    """Granularity and layer per task. tasks = [{id, title, where, text}] -> {id: {atomic_p, layer, layer_confidence}}."""
    out = {}
    for _off, chunk in _chunks(tasks, 20):
        state = {"tasks": {t["id"]: {"title": _text(t.get("title"), 300), "where": _text(t.get("where"), 500),
                                     "description": _text(t.get("text"), 2500)} for t in chunk}}
        questions = {}
        for t in chunk:
            ref = f"tasks.{t['id']}"
            questions[f"{t['id']}__atomic"] = noul(
                f"Is task `{ref}` a single deliverable - one component, one function, one endpoint or one file change - "
                f"rather than several deliverables bundled together?")
            questions[f"{t['id']}__layer"] = choice(
                f"Which kind of code does task `{ref}` mainly create or modify?", LAYER_CRITERIA)
        answers = jev.system_one(cfg, state, questions).get("answers", {})
        for t in chunk:
            la = answers.get(f"{t['id']}__layer", {})
            out[t["id"]] = {"atomic_p": round(p_of(answers, f"{t['id']}__atomic"), 3), "layer": la.get("choice"),
                            "layer_confidence": round(jev.confidence_of(la), 3)}
    return out


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _common(sp):
    jp.add_arguments(sp)
    sp.add_argument("--global", dest="global_scope", action="store_true", help="uses the root `jev` block (router) instead of the company's")
    sp.add_argument("--config", default=None, help="configuration file (default: the one of jarvis_company.py)")
    sp.add_argument("--task", default=None, help="ID_Task for the statistics")
    sp.add_argument("--llm-answer", default=None, help="your final answer (in shadow mode, or when you overrode an act/hint); records the agreement")
    sp.add_argument("--why", default=None, help="with --llm-answer: one line on why you decided differently (recorded with the decision)")
    sp.add_argument("--json", dest="json_full", action="store_true", help="prints the full record (thresholds, usage, latency, cache, probabilities) instead of the compact one")
    sp.add_argument("--no-cache", action="store_true")
    sp.add_argument("--agents-index", default=None, help=argparse.SUPPRESS)


def main(argv=None):
    p = argparse.ArgumentParser(prog="jev_decide.py", description="Decisions assisted by the JEV (TypeSafe) in Jarvis IA.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("catalog", help="Lists the decisions and the thresholds")

    sp = sub.add_parser("scope", help=CATALOG["scope"])
    sp.add_argument("--request", required=True, help="the user's request (your summary, never secrets)")
    sp.add_argument("--card-file", default=None, help="Constitution/jira/<key>.md, when there is a card")
    sp.add_argument("--files-touched", type=int, default=None, help="files already identified by the enrichment (count)")
    _common(sp)

    sp = sub.add_parser("spec", help=CATALOG["spec"])
    sp.add_argument("--spec-file", required=True)
    sp.add_argument("--request", default=None)
    _common(sp)

    sp = sub.add_parser("agent", help=CATALOG["agent"])
    sp.add_argument("--tasks-file", default=None, help="tasks.md: every task (### T[N]:) in one call - agent, atomic?, layer and gate hint per task")
    sp.add_argument("--task-file", default=None, help="file with the markdown of the task (### T[N] ... up to the next one)")
    sp.add_argument("--title", default=None)
    sp.add_argument("--where", default=None)
    sp.add_argument("--text", default=None, help="description / Done when of the task")
    sp.add_argument("--context", default=None, help="short context of the project (stack), optional")
    _common(sp)

    sp = sub.add_parser("dimensions", help=CATALOG["dimensions"])
    sp.add_argument("--spec-file", required=True)
    sp.add_argument("--request", default=None)
    _common(sp)

    sp = sub.add_parser("sensitive", help=CATALOG["sensitive"])
    sp.add_argument("--text", default=None)
    sp.add_argument("--file", default=None)
    _common(sp)

    sp = sub.add_parser("skip-plan", help=CATALOG["skip-plan"])
    sp.add_argument("--spec-file", required=True)
    _common(sp)

    sp = sub.add_parser("uat", help=CATALOG["uat"])
    sp.add_argument("--spec-file", required=True)
    _common(sp)

    sp = sub.add_parser("route", help=CATALOG["route"])
    sp.add_argument("--request", required=True, help="the user's request")
    sp.add_argument("--signals", default=None, help="repository signals (manifests, infra), separated by commas")
    sp.add_argument("--category", default=None, help="restricts to the options of one category (\"time de design\" -> design; "
                                                     "development, infrastructure, database, business, design, tools or the Portuguese name)")
    _common(sp)

    args = p.parse_args(argv)
    if args.cmd == "catalog":
        for name, desc in CATALOG.items():
            t = THRESHOLDS[name]
            print(f"{name:<18} act>={t['act']:.2f} hint>={t['hint']:.2f}  {desc}")
        return 0
    return run_decision(args.cmd, args)


if __name__ == "__main__":
    raise SystemExit(main())
