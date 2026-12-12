#!/usr/bin/env python3
"""
Testes do JEV (TypeSafe "System One") no Jarvis IA: cliente jev.py, catálogo jev_decide.py e as
integrações (--jev nos gates, lessons.py --dedup/--for, validate_constitution.py --digest --for).

Só biblioteca padrão. Um servidor HTTP falso local faz o papel da API da TypeSafe: cada teste
decide o que ele responde (responder(payload) -> answers), para cobrir act/hint/defer/sombra,
cache, retry em 429, 401 e indisponibilidade sem nenhuma chamada de rede real.

Rodar: python3 scripts/tests/test_jev.py -v
"""

import argparse
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)

import jarvis_company  # noqa: E402
import jev  # noqa: E402
import jev_decide  # noqa: E402
import lessons  # noqa: E402
import validate_constitution  # noqa: E402
import validate_spec  # noqa: E402
import validate_tasks  # noqa: E402

JEV_ENV = ("JARVIS_JEV", "JARVIS_JEV_SHADOW", "JARVIS_JEV_CACHE", "TYPESAFE_API_KEY", "TYPESAFE_API_KEY_ACME",
           "TYPESAFE_BASE_URL", "CLAUDE_CODE_SESSION_ID", "JARVIS_COMPANY", "JARVIS_GROUP", "JARVIS_PROJECTS_ROOT")


def default_responder(payload):
    """Noul = 0,8; Choice = primeira opção com 0,9; Score = nível 1 com confiança 0,7."""
    answers = {}
    for qid, q in payload["questions"].items():
        if q["type"] == "noul":
            answers[qid] = {"type": "noul", "noul": 0.8}
        elif q["type"] == "choice":
            opts = list(q["criteria"].keys())
            first = opts[0]
            rest = round(0.1 / (len(opts) - 1), 6) if len(opts) > 1 else 0.0
            answers[qid] = {"type": "choice", "choice": first, "confidence": 0.9,
                            "probabilities": {o: (0.9 if o == first else rest) for o in opts}}
        else:
            n = len(q["criteria"])
            answers[qid] = {"type": "score", "score": 1.0, "confidence": 0.7,
                            "probabilities": {str(i): (1.0 if i == 1 else 0.0) for i in range(n)},
                            "legend": {str(i): c for i, c in enumerate(q["criteria"])}}
    return answers


class FakeJev:
    """API falsa: POST /v1/systemone com Bearer; `statuses` enfileira códigos HTTP a devolver antes do 200."""

    def __init__(self, responder=None):
        self.responder = responder or default_responder
        self.requests = []
        self.statuses = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_a):  # silencioso
                pass

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                auth = self.headers.get("Authorization", "")
                if self.path != "/v1/systemone":
                    return self._send(404, {"error": "not found"})
                if not auth.startswith("Bearer ") or auth == "Bearer bad":
                    return self._send(401, {"error": "invalid api key"})
                outer.requests.append(body)
                if outer.statuses:
                    return self._send(outer.statuses.pop(0), {"error": "try again"})
                return self._send(200, {"model": "jev-1.13.0", "answers": outer.responder(body),
                                        "usage": {"input_tokens": 300, "output_tokens": 12}})

            def _send(self, code, obj):
                data = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def run_main(fn, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            rc = fn(argv)
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue(), err.getvalue()


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


class JevCase(unittest.TestCase):
    """Base: servidor falso + arquivo de configuração com a empresa `acme` (JEV ligado), `off` (desligado) e o bloco da raiz."""

    def setUp(self):
        self.server = FakeJev()
        self.tmp = tempfile.mkdtemp(prefix="jarvis-jev-")
        self.base = os.path.join(self.tmp, "artefatos")
        os.makedirs(self.base)
        self.cfg_path = os.path.join(self.tmp, "cfg.json")
        self.write_cfg()
        self._env = mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": self.base, "JARVIS_CONFIG": self.cfg_path,
                                                 "JARVIS_STATS": "0", "JARVIS_PROJECT": "svc"})
        self._env.start()
        for k in JEV_ENV:
            os.environ.pop(k, None)
        jev.take_calls()

    def tearDown(self):
        self._env.stop()
        self.server.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_cfg(self, acme=None, root=None):
        acme = acme if acme is not None else {"enabled": True, "api_key": "k-acme", "store_key": True, "model": "jev-latest",
                                           "base_url": self.server.url}
        root = root if root is not None else {"enabled": True, "api_key": "k-root", "base_url": self.server.url}
        cfg = {"artifacts": {"dir": self.base}, "jev": root,
               "companies": [{"id": "acme", "name": "Acme", "jira": {}, "jev": acme},
                             {"id": "off", "name": "Off", "jira": {}, "jev": {"enabled": False}}]}
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def agents_index(self):
        path = os.path.join(self.tmp, "agents-index.md")
        write(path, "\n".join([
            "| Agente | Categoria | Modelo | Tools | Em uma frase | Fase no jarvis-dev |",
            "| ------ | --------- | ------ | ----- | ------------ | ------------------- |",
            "| [python-engineer](agents.md#python-engineer) | development | sonnet | Bash, Read | Escreve Python tipado… | Execute |",
            "| [postgres-dba](agents.md#postgres-dba) | database | opus | Bash, Read | Administra PostgreSQL… | Plan, Execute |",
            "| [security-specialist](agents.md#security-specialist) | infrastructure | opus | Bash | AppSec e release gate… | Specify, Plan |",
            "| [verifier](agents.md#verifier) | tools | opus | Bash | Verifier independente | *Interno* - Validate |",
        ]) + "\n")
        return path


# --------------------------------------------------------------------------- cliente

class ClientTest(JevCase):
    def test_resolve_por_empresa_raiz_e_variavel(self):
        c = jev.resolve("acme")
        self.assertEqual((c["scope"], c["company"], c["_key"], c["base_url"]), ("company", "acme", "k-acme", self.server.url))
        g = jev.resolve(None, True)
        self.assertEqual((g["scope"], g["company"], g["_key"]), ("global", None, "k-root"))
        self.assertEqual(jev.resolve(None)["scope"], "global")  # sem empresa: bloco da raiz
        with self.assertRaises(jev.JevUnavailable):
            jev.resolve("off")
        with self.assertRaises(jev.JevUnavailable):
            jev.resolve("inexistente")
        self.write_cfg(acme={"enabled": True, "store_key": False, "base_url": self.server.url})
        with self.assertRaises(jev.JevUnavailable):  # habilitada, sem chave
            jev.resolve("acme")
        os.environ["TYPESAFE_API_KEY_ACME"] = "k-env"
        c = jev.resolve("acme")
        self.assertEqual((c["_key"], c["key_source"]), ("k-env", "variable TYPESAFE_API_KEY_ACME"))
        os.environ["JARVIS_JEV"] = "0"
        with self.assertRaises(jev.JevUnavailable):
            jev.resolve("acme")

    def test_sombra_por_variavel_e_por_arquivo(self):
        self.assertFalse(jev.resolve("acme")["shadow"])
        os.environ["JARVIS_JEV_SHADOW"] = "1"
        self.assertTrue(jev.resolve("acme")["shadow"])
        os.environ.pop("JARVIS_JEV_SHADOW")
        self.write_cfg(acme={"enabled": True, "api_key": "k", "shadow": True, "base_url": self.server.url})
        self.assertTrue(jev.resolve("acme")["shadow"])

    def test_system_one_cache_e_contagem(self):
        cfg = jev.resolve("acme")
        q = {"x": {"type": "noul", "instructions": "Is it?"}}
        d1 = jev.system_one(cfg, {"a": "b"}, q)
        self.assertEqual(d1["answers"]["x"]["noul"], 0.8)
        self.assertFalse(d1["cached"])
        self.assertEqual(self.server.requests[0]["model"], "jev-latest")
        self.assertEqual(self.server.requests[0]["state"], {"a": "b"})
        d2 = jev.system_one(cfg, {"a": "b"}, q)
        self.assertTrue(d2["cached"])
        self.assertEqual(len(self.server.requests), 1)
        calls = jev.take_calls()
        self.assertEqual([c["cached"] for c in calls], [False, True])
        self.assertEqual(calls[0]["input_tokens"], 300)
        jev.system_one(cfg, {"a": "b"}, q, cache=False)
        self.assertEqual(len(self.server.requests), 2)

    def test_retry_em_429_e_falha_em_401(self):
        cfg = jev.resolve("acme")
        self.server.statuses = [429]
        with mock.patch.object(jev.time, "sleep", lambda s: None):
            d = jev.system_one(cfg, "s", {"x": {"type": "noul", "instructions": "?"}}, cache=False)
        self.assertEqual(d["answers"]["x"]["noul"], 0.8)
        self.assertEqual(len(self.server.requests), 2)
        cfg["_key"] = "bad"
        with self.assertRaises(jev.JevUnavailable) as ctx:
            jev.system_one(cfg, "s", {"x": {"type": "noul", "instructions": "?"}}, cache=False)
        self.assertIn("401", str(ctx.exception))
        cfg["_key"] = "k-acme"
        cfg["base_url"] = "http://127.0.0.1:9"  # porta fechada
        with self.assertRaises(jev.JevUnavailable):
            jev.system_one(cfg, "s", {"x": {"type": "noul", "instructions": "?"}}, cache=False)

    def test_confianca_e_acao(self):
        self.assertAlmostEqual(jev.confidence_of({"type": "noul", "noul": 0.9}), 0.8)
        self.assertAlmostEqual(jev.confidence_of({"type": "noul", "noul": 0.5}), 0.0)
        self.assertEqual(jev.confidence_of({"type": "choice", "confidence": 0.75}), 0.75)
        t = {"act": 0.7, "hint": 0.4}
        self.assertEqual([jev.action_for(c, t) for c in (0.9, 0.5, 0.1)], ["act", "hint", "defer"])
        self.assertEqual(jev.action_for(0.99, t, shadow=True), "shadow")

    def test_cli_status_e_test(self):
        rc, out, _ = run_main(jev.main, ["status", "--company", "acme"])
        self.assertEqual(rc, 0)
        self.assertIn("JEV available", out)
        self.assertNotIn("k-acme", out)
        rc, out, _ = run_main(jev.main, ["status", "--company", "off", "--json"])
        self.assertEqual(rc, 3)
        self.assertFalse(json.loads(out)["available"])
        rc, out, _ = run_main(jev.main, ["status", "--global"])
        self.assertEqual(rc, 0)
        rc, out, _ = run_main(jev.main, ["test", "--company", "acme"])
        self.assertEqual(rc, 0)
        self.assertIn("jev-1.13.0", out)
        qf = os.path.join(self.tmp, "q.json")
        write(qf, json.dumps({"k": {"type": "noul", "instructions": "?"}}))
        rc, out, _ = run_main(jev.main, ["ask", "--company", "acme", "--state", "texto", "--questions-file", qf])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["answers"]["k"]["noul"], 0.8)


# --------------------------------------------------------------------------- catálogo

class DecideTest(JevCase):
    def test_agent_act_hint_shadow_e_concordancia(self):
        idx = self.agents_index()
        rc, out, _ = run_main(jev_decide.main, ["agent", "--company", "acme", "--title", "T3: criar endpoint", "--where", "src/api.py",
                                                "--text", "FastAPI", "--agents-index", idx, "--llm-answer", "python-engineer"])
        self.assertEqual(rc, 0)
        r = json.loads(out)
        self.assertEqual((r["answer"], r["action"], r["agree"]), ("python-engineer", "act", True))
        self.assertEqual(r["detail"]["top"][0]["option"], "python-engineer")
        self.assertNotIn("verifier", self.server.requests[0]["questions"]["agent"]["criteria"])  # interno fora das opções
        self.assertIn("NONE", self.server.requests[0]["questions"]["agent"]["criteria"])

        self.server.responder = lambda p: {"agent": {"type": "choice", "choice": "postgres-dba", "confidence": 0.5,
                                                     "probabilities": {"postgres-dba": 0.5, "python-engineer": 0.4, "NONE": 0.1}}}
        rc, out, _ = run_main(jev_decide.main, ["agent", "--company", "acme", "--title", "T4", "--agents-index", idx, "--no-cache"])
        self.assertEqual(json.loads(out)["action"], "hint")

        os.environ["JARVIS_JEV_SHADOW"] = "1"
        rc, out, _ = run_main(jev_decide.main, ["agent", "--company", "acme", "--title", "T4", "--agents-index", idx, "--no-cache"])
        r = json.loads(out)
        self.assertEqual((r["action"], r["shadow"]), ("shadow", True))
        self.assertIn("shadow mode", r["summary"])

    def test_indisponivel_sai_com_3_e_json(self):
        idx = self.agents_index()
        rc, out, _ = run_main(jev_decide.main, ["agent", "--company", "off", "--title", "T1", "--agents-index", idx])
        self.assertEqual(rc, 3)
        r = json.loads(out)
        self.assertEqual(r["action"], "unavailable")
        self.assertIn("JEV disabled", r["reason"])

    def test_scope_dimensions_sensitive_skip_plan_uat(self):
        self.server.responder = lambda p: {"scope": {"type": "score", "score": 2.3, "confidence": 0.66,
                                                     "probabilities": {"0": 0, "1": 0.1, "2": 0.5, "3": 0.4}}}
        rc, out, _ = run_main(jev_decide.main, ["scope", "--company", "acme", "--request", "exportar pedidos", "--files-touched", "7"])
        r = json.loads(out)
        self.assertEqual((r["answer"], r["action"]), ("Grande", "act"))
        self.assertEqual(self.server.requests[0]["state"]["files_already_identified"], "4 to 10")

        spec = os.path.join(self.tmp, "spec.md")
        write(spec, "# S\n\n## Problem Statement\n\nExportar pedidos em CSV.\n\n## Out of Scope\n\nNada.\n")

        def dims(p):
            a = {}
            for qid, q in p["questions"].items():
                a[qid] = {"type": "noul", "noul": {"external_dependency": 0.9, "discuss": 0.2, "auth_boundaries": 0.5}.get(qid, 0.1)}
            return a
        self.server.responder = dims
        rc, out, _ = run_main(jev_decide.main, ["dimensions", "--company", "acme", "--spec-file", spec])
        r = json.loads(out)
        by = {d["key"]: d["status"] for d in r["detail"]["dimensions"]}
        self.assertEqual((by["external_dependency"], by["auth_boundaries"], by["input_validation"]), ("presente", "revisar", "n/a"))
        self.assertFalse(r["detail"]["discuss"]["recommended"])
        self.assertIn("problem_statement", self.server.requests[-1]["state"]["feature"])

        self.server.responder = lambda p: {k: {"type": "noul", "noul": 0.95 if k == "payments" else 0.05} for k in p["questions"]}
        rc, out, _ = run_main(jev_decide.main, ["sensitive", "--company", "acme", "--text", "cobrar cartão"])
        r = json.loads(out)
        self.assertTrue(r["detail"]["security_specialist"])
        self.assertIn("payments", r["answer"])

        self.server.responder = lambda p: {k: {"type": "noul", "noul": 0.1} for k in p["questions"]}
        rc, out, _ = run_main(jev_decide.main, ["skip-plan", "--company", "acme", "--spec-file", spec])
        r = json.loads(out)
        self.assertEqual((r["answer"], r["action"]), ("skip", "act"))
        rc, out, _ = run_main(jev_decide.main, ["uat", "--company", "acme", "--spec-file", spec, "--no-cache"])
        self.assertEqual(json.loads(out)["answer"], "skip")

    def test_route_usa_bloco_da_raiz_e_sugere_seguranca(self):
        idx = self.agents_index()

        def resp(p):
            a = {k: {"type": "noul", "noul": 0.9 if k == "auth" else 0.1} for k in p["questions"] if k != "route"}
            a["route"] = {"type": "choice", "choice": "python-engineer", "confidence": 0.85,
                          "probabilities": {"python-engineer": 0.85, "jarvis-dev": 0.1, "none": 0.05}}
            return a
        self.server.responder = resp
        rc, out, _ = run_main(jev_decide.main, ["route", "--request", "endpoint de login em FastAPI", "--signals", "pyproject.toml"])
        self.assertEqual(rc, 0)
        r = json.loads(out)
        self.assertEqual((r["scope"], r["answer"], r["action"]), ("global", "python-engineer", "act"))
        self.assertTrue(r["detail"]["add_security_specialist"])
        self.assertIsNone(r["detail"]["second_agent_hint"])
        self.assertIn("jarvis-dev", self.server.requests[0]["questions"]["route"]["criteria"])
        self.assertIn("jarvis-quick", self.server.requests[0]["questions"]["route"]["criteria"])
        # o roteador registra a decisão no próprio registro (painel "Roteador LLM / JEV"), nunca num fluxo de feature
        os.environ["JARVIS_STATS"] = "1"
        os.environ["JARVIS_STATS_DASHBOARD"] = "0"
        import stats
        rc, out, _ = run_main(jev_decide.main, ["route", "--request", "outro pedido", "--no-cache"])
        snap = stats.router_snapshot(stats.Store.from_env())
        self.assertEqual((snap["jev"]["events"], snap["recent"][0]["answer"]), (1, "python-engineer"))
        self.assertEqual(snap["jarvis_version"], stats.jarvis_version())  # versão instalada no topo da página do roteador
        self.assertFalse(os.path.isdir(os.path.join(self.base, ".stats", "sessions")))
        # categoria ("time de banco"): só os agentes dela, sem jarvis-dev; segundo agente provável vira dica
        def resp2(p):
            a = {k: {"type": "noul", "noul": 0.1} for k in p["questions"] if k != "route"}
            a["route"] = {"type": "choice", "choice": "postgres-dba", "confidence": 0.55,
                          "probabilities": {"postgres-dba": 0.55, "cache-search-engineer": 0.35, "none": 0.1}}
            return a
        self.server.responder = resp2
        rc, out, _ = run_main(jev_decide.main, ["route", "--request", "query lenta", "--category", "banco", "--no-cache"])
        r = json.loads(out)
        crit = self.server.requests[-1]["questions"]["route"]["criteria"]
        self.assertNotIn("jarvis-dev", crit)
        self.assertNotIn("python-engineer", crit)
        self.assertEqual(r["detail"]["second_agent_hint"], "cache-search-engineer")
        self.assertEqual(run_main(jev_decide.main, ["route", "--request", "x", "--category", "marketing"])[0], 2)
        # raiz desabilitada: indisponível, mesmo com a empresa ligada
        self.write_cfg(root={"enabled": False})
        rc, out, _ = run_main(jev_decide.main, ["route", "--request", "x", "--no-cache"])
        self.assertEqual(rc, 3)

    def test_catalogo_e_limiares_por_configuracao(self):
        rc, out, _ = run_main(jev_decide.main, ["catalog"])
        self.assertEqual(rc, 0)
        self.assertIn("route", out)
        self.assertEqual(jev_decide.thresholds_for("agent", {"thresholds": {"agent": {"act": 0.95}}})["act"], 0.95)
        self.assertEqual(jev_decide.thresholds_for("agent", {"thresholds": {}})["hint"], 0.40)


# --------------------------------------------------------------------------- gates, lições e digest

SPEC = """# Spec

## Problem Statement

Exportar pedidos em CSV.

## Out of Scope

Nada.

## Assumptions & Open Questions

| Assumption | Chosen default | Rationale |
| ---------- | -------------- | --------- |

Open questions: none

## User Stories

### US-1

**Acceptance Criteria**

1. WHEN the user requests the export THEN the system SHALL return HTTP 200 with a CSV file
2. The system SHALL export quickly and properly

## Requirement Traceability

| ID | Story |
| -- | ----- |
| EXP-01 | US-1 |
"""

TASKS = """# Tasks

**Spec**: inline - exportar pedidos
**Status**: Draft

## Test Coverage Matrix

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Service | unit | all | tests/ | pytest |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | unit | pytest -q |
| Full | e2e | pytest |
| Build | phase | make build |

## Execution Plan

### Phase 1

```
T1 -> T2
```

## Task Breakdown

### T1: Criar o serviço de exportação

**Where**: src/export.py
**Depends on**: none
**Tests**: unit
**Gate**: quick
**Requirement**: inline

### T2: Criar a rota e o repositório e a tela

**Where**: src/routes.py
**Depends on**: T1
**Tests**: none
**Gate**: build
**Requirement**: inline
"""

BUSINESS = """---
documento: business
criado_em: 2026-09-01
atualizado_em: 2026-09-01
fontes_hash: abc
---

# Business

## Visão do produto

Vender.

## Escopo

### Dentro do escopo

- pedidos

### Fora do escopo

- RH

## Regras de negócio

- **BR-001**: Todo pedido deve ter um cliente.
- **BR-002**: Férias só podem ser aprovadas pelo gestor.
- **BR-003**: A exportação deve respeitar o fuso do cliente.

## Glossário do domínio

| Termo | Definição |
| ----- | --------- |
| Pedido | Compra confirmada |
| Férias | Afastamento remunerado |

## Restrições regulatórias e de compliance

LGPD.
"""


class IntegrationTest(JevCase):
    def test_validate_spec_jev_warn_strict_sombra_e_indisponivel(self):
        spec = os.path.join(self.tmp, "Plan", "EXP", "spec.md")
        write(spec, SPEC)

        def resp(p):
            a = {}
            for qid in p["questions"]:
                cid, aspect = qid.split("__")
                low = aspect == "observable" and "quickly" in p["state"]["criteria"][cid]  # 2º critério: "quickly and properly"
                a[qid] = {"type": "noul", "noul": 0.15 if low else 0.9}
            return a
        self.server.responder = resp
        rc, out, _ = run_main(validate_spec.main, [spec, "--company", "acme", "--jev"])
        ids = sorted(self.server.requests[0]["state"]["criteria"])
        self.assertEqual(len(ids), 2)
        vague = ids[1]  # o segundo critério (linha maior) é o vago
        self.assertIn(f"WARN  {vague}: jev - outcome possibly not observable", out)
        self.assertNotIn(f"{ids[0]}: jev", out)
        self.assertIn("INFO  jev: 2 criterion(s) evaluated", out)
        self.assertIn("1 finding(s)", out)
        rc, out, _ = run_main(validate_spec.main, [spec, "--company", "acme", "--jev", "--strict-jev"])
        self.assertIn(f"ERROR {vague}: jev", out)
        os.environ["JARVIS_JEV_SHADOW"] = "1"
        rc, out, _ = run_main(validate_spec.main, [spec, "--company", "acme", "--jev", "--strict-jev"])
        self.assertIn(f"INFO  jev (shadow) {vague}", out)
        self.assertNotIn(f"ERROR {vague}", out)
        os.environ.pop("JARVIS_JEV_SHADOW")
        rc, out, _ = run_main(validate_spec.main, [spec, "--company", "off", "--jev"])
        self.assertIn("INFO  jev unavailable", out)
        rc_plain, out_plain, _ = run_main(validate_spec.main, [spec, "--company", "off"])
        self.assertEqual(rc, rc_plain)  # indisponível não muda o veredito
        self.assertNotIn("INFO  jev", out_plain)  # sem --jev, nenhuma linha do JEV (o caminho temporário contém "jev")

    def test_validate_tasks_jev_granularidade_e_camada(self):
        tasks = os.path.join(self.tmp, "Plan", "EXP", "tasks.md")
        write(tasks, TASKS)

        def resp(p):
            a = {}
            for qid, q in p["questions"].items():
                if qid.endswith("__atomic"):
                    a[qid] = {"type": "noul", "noul": 0.2 if qid.startswith("T2") else 0.9}
                else:
                    layer = "route" if qid.startswith("T2") else "domain"
                    a[qid] = {"type": "choice", "choice": layer, "confidence": 0.8, "probabilities": {layer: 0.8, "other": 0.2}}
            return a
        self.server.responder = resp
        rc, out, _ = run_main(validate_tasks.main, [tasks, "--company", "acme", "--jev"])
        self.assertIn("WARN  T2: jev - possibly more than one delivery", out)
        self.assertIn("WARN  T2: jev - layer 'route'", out)
        self.assertNotIn("T1: jev", out)
        self.assertIn("INFO  jev: 2 task(s) evaluated", out)
        self.assertEqual(self.server.requests[0]["state"]["tasks"]["T2"]["where"], "src/routes.py")
        rc, out, _ = run_main(validate_tasks.main, [tasks, "--company", "acme", "--jev", "--strict-jev"])
        self.assertEqual(rc, 1)
        self.assertIn("ERROR T2: jev", out)

    def test_lessons_dedup_funde_e_promove(self):
        root = os.path.join(self.base, "svc")
        os.makedirs(root, exist_ok=True)
        common = ["--root", self.tmp, "--company", "acme"]
        rc, out, _ = run_main(lessons.main, ["add", "--feature", "F1", "--signal", "ac_gap", "--source", "a.py:1",
                                             "--text", "Verifique o valor exato do status persistido"] + common)
        self.assertIn("ADDED L-001", out)
        rc, out, _ = run_main(lessons.main, ["add", "--feature", "F2", "--signal", "ac_gap", "--source", "b.py:2", "--dedup",
                                             "--text", "Confira o status gravado no banco pelo valor, não só pela presença"] + common)
        self.assertEqual(rc, 0)
        self.assertIn("MERGED L-001 by the JEV", out)
        self.assertIn("PROMOTED to confirmed", out)
        data = json.load(open(os.path.join(root, "lessons.json"), encoding="utf-8"))
        self.assertEqual(len(data["lessons"]), 1)
        self.assertEqual(data["lessons"][0]["recurrence"], 2)
        self.assertIn("Confira o status gravado", data["lessons"][0]["aliases"][0])
        # confiança média: registra nova e sugere
        self.server.responder = lambda p: {"same_as": {"type": "choice", "choice": "L-001", "confidence": 0.6,
                                                       "probabilities": {"L-001": 0.6, "none": 0.4}}}
        rc, out, _ = run_main(lessons.main, ["add", "--feature", "F3", "--signal", "ac_gap", "--source", "c.py:3", "--dedup",
                                             "--text", "Teste o campo de status pelo valor final"] + common)
        self.assertIn("ADDED L-002", out)
        self.assertIn("may be the same lesson as L-001", out)
        # indisponível: segue sem dedup
        rc, out, _ = run_main(lessons.main, ["add", "--feature", "F4", "--signal", "gate_fail", "--source", "d", "--dedup",
                                             "--text", "Rode o build antes de marcar a tarefa", "--root", self.tmp, "--company", "off"])
        self.assertIn("jev unavailable", out)
        self.assertIn("ADDED L-003", out)

    def test_lessons_list_for_filtra_por_relevancia(self):
        common = ["--root", self.tmp, "--company", "acme"]
        for i, text in enumerate(["Não use datas locais em testes", "Verifique o valor exato do status persistido"], 1):
            for feat in ("F1", "F2"):
                run_main(lessons.main, ["add", "--feature", feat, "--signal", "ac_gap", "--source", f"s{i}", "--text", text] + common)
        self.server.responder = lambda p: {qid: {"type": "noul", "noul": 0.05 if "datas" in p["state"]["lessons"][qid] else 0.9}
                                           for qid in p["questions"]}
        rc, out, _ = run_main(lessons.main, ["list", "--for", "exportar pedidos em CSV com status"] + common)
        self.assertNotIn("datas locais", out)
        self.assertIn("status persistido", out)
        self.assertIn("relevance 0.90", out)
        self.assertIn("1 of 2 lesson(s) omitted", out)
        os.environ["JARVIS_JEV_SHADOW"] = "1"
        rc, out, _ = run_main(lessons.main, ["list", "--for", "exportar pedidos"] + common)
        self.assertIn("datas locais", out)
        self.assertIn("jev (shadow)", out)

    def test_digest_for_omite_regras_e_termos_irrelevantes(self):
        write(os.path.join(self.base, "svc", "Constitution", "business.md"), BUSINESS)
        write(os.path.join(self.base, "svc", "Constitution", "architecture.md"),  # o digest specify traz o mapa do código
              "# Architecture\n\n## Componentes e responsabilidades\n\n- API\n\n## Estrutura de pastas e camadas\n\n- src/\n")
        self.server.responder = lambda p: {qid: {"type": "noul", "noul": 0.05 if "Férias" in p["state"]["items"][qid] else 0.9}
                                           for qid in p["questions"]}
        argv = ["--digest", "specify", "--root", self.tmp, "--company", "acme"]
        rc, out, _ = run_main(validate_constitution.main, argv + ["--for", "exportar pedidos em CSV"])
        self.assertEqual(rc, 0)
        self.assertIn("BR-001", out)
        self.assertIn("BR-003", out)
        self.assertNotIn("BR-002", out.split("(JEV:")[0])
        self.assertIn("omitted for low relevance", out)
        self.assertIn("BR-002", out.split("(JEV:")[1])
        self.assertNotIn("| Férias |", out)
        self.assertIn("| Pedido |", out)
        self.assertIn("LGPD", out)  # seção não filtrável sai inteira
        rc, out_full, _ = run_main(validate_constitution.main, argv)
        self.assertIn("BR-002", out_full)
        self.assertNotIn("JEV", out_full)
        os.environ["JARVIS_JEV_SHADOW"] = "1"
        rc, out_sh, _ = run_main(validate_constitution.main, argv + ["--for", "exportar pedidos", ])
        self.assertIn("BR-002", out_sh.split("(JEV in shadow mode")[0])
        self.assertIn("would omit", out_sh)
        os.environ.pop("JARVIS_JEV_SHADOW")
        rc, out_off, _ = run_main(validate_constitution.main, ["--digest", "specify", "--root", self.tmp, "--company", "off", "--for", "x"])
        self.assertIn("JEV unavailable", out_off)
        self.assertIn("BR-002", out_off)

    def test_registro_nas_estatisticas(self):
        os.environ["JARVIS_STATS"] = "1"
        os.environ["JARVIS_STATS_DASHBOARD"] = "0"
        import stats
        idx = self.agents_index()
        rc, out, _ = run_main(jev_decide.main, ["agent", "--company", "acme", "--title", "T1", "--agents-index", idx,
                                                "--root", self.tmp, "--task", "EXP"])
        self.assertEqual(rc, 0)
        st = stats.read_json(os.path.join(self.base, "svc", "Resume", "EXP", "statistics.json"))
        self.assertEqual(st["jev"]["events"], 1)
        self.assertEqual(st["jev"]["by_decision"][0]["decision"], "agent")
        self.assertEqual(st["jev"]["input_tokens"], 300)
        self.assertEqual(st["jev"]["actions"], {"act": 1})
        sdir = os.path.join(self.base, ".stats", "sessions")  # diretório único: um arquivo de eventos por sessão
        ev = [e for n in sorted(os.listdir(sdir)) if n.endswith(".events.jsonl") for e in stats.read_jsonl(os.path.join(sdir, n))]
        rec = [e for e in ev if e.get("t") == "jev"][0]
        self.assertEqual((rec["company"], rec["model"], rec["answer"]), ("acme", "jev-1.13.0", "python-engineer"))
        self.assertNotIn("k-acme", json.dumps(ev))


class CompanyConfigTest(JevCase):
    def test_list_resolve_e_env_mostram_o_jev_sem_a_chave(self):
        rc, out, _ = run_main(jarvis_company.main, ["--config", self.cfg_path, "list", "--root", self.tmp])
        self.assertEqual(rc, 0)
        self.assertIn("jev", out)
        self.assertIn("enabled (jev-latest, key: file)", out)
        self.assertNotIn("k-acme", out)
        rc, out, _ = run_main(jarvis_company.main, ["--config", self.cfg_path, "resolve", "off"])
        self.assertIn("disabled", out)
        rc, out, _ = run_main(jarvis_company.main, ["--config", self.cfg_path, "resolve", "acme", "--json"])
        j = json.loads(out)["jev"]
        self.assertNotIn("_key", j)
        self.assertNotIn("k-acme", out)
        self.assertEqual(j["key_source"], "file")


# --------------------------------------------------------------------------- 1.16: spec, agent --tasks-file, outcomes

TASKS_AGENTS = TASKS.replace("**Status**: Draft", "**Status**: Approved\n**Approved by**: dev\n**Date**: 2026-12-03").replace(
    "**Requirement**: inline\n\n### T2", "**Requirement**: inline\n**Tools**:\n- Agent: `python-engineer` (JEV)\n\n### T2").replace(
    "**Gate**: build\n**Requirement**: inline\n", "**Gate**: build\n**Requirement**: inline\n**Tools**:\n- Agent: NONE\n")


class V117Test(JevCase):
    def test_spec_uma_chamada_com_acao_por_item(self):
        spec = os.path.join(self.tmp, "spec.md")
        write(spec, SPEC)

        def resp(p):
            vals = {"external_dependency": 0.9, "auth_boundaries": 0.5, "discuss": 0.2, "sensitive__payments": 0.95,
                    "sensitive__pii": 0.4, "plan__architectural": 0.1, "plan__multi_component": 0.1}
            return {qid: {"type": "noul", "noul": vals.get(qid, 0.05)} for qid in p["questions"]}
        self.server.responder = resp
        rc, out, _ = run_main(jev_decide.main, ["spec", "--company", "acme", "--spec-file", spec])
        self.assertEqual(rc, 0)
        r = json.loads(out)
        self.assertEqual(len(self.server.requests), 1)  # dimensions + discuss + sensitive + skip-plan in ONE call
        self.assertEqual(len(self.server.requests[0]["questions"]), 17)
        d = r["detail"]
        by = {x["key"]: x for x in d["dimensions"]}
        self.assertEqual((by["external_dependency"]["status"], by["external_dependency"]["action"]), ("presente", "act"))
        self.assertEqual((by["auth_boundaries"]["status"], by["auth_boundaries"]["action"]), ("revisar", "hint"))
        self.assertEqual((by["input_validation"]["status"], by["input_validation"]["action"]), ("n/a", "act"))
        self.assertEqual((d["discuss"]["recommended"], d["discuss"]["action"]), (False, "act"))
        self.assertEqual((d["sensitive"]["security_specialist"], d["sensitive"]["actions"]["payments"], d["sensitive"]["actions"]["pii"]),
                         (True, "act", "hint"))
        self.assertEqual((d["skip_plan"]["answer"], d["skip_plan"]["action"]), ("skip", "act"))
        self.assertEqual(sorted(d["review"]), ["dimension:auth_boundaries", "sensitive:pii"])
        self.assertEqual(r["action"], "hint")  # an item in doubt = hint; the LLM rereads only `review`
        self.assertIn("in doubt: dimension:auth_boundaries, sensitive:pii", r["answer"])
        for k in ("thresholds", "usage", "latency_ms", "cached", "model", "company", "shadow"):
            self.assertNotIn(k, r)  # compact record
        # no item in doubt -> act, even though the smallest confidence is low
        self.server.responder = lambda p: {qid: {"type": "noul", "noul": 0.9 if qid == "external_dependency" else 0.05} for qid in p["questions"]}
        rc, out, _ = run_main(jev_decide.main, ["spec", "--company", "acme", "--spec-file", spec, "--no-cache", "--json"])
        r = json.loads(out)
        self.assertEqual((r["action"], r["detail"]["review"]), ("act", []))
        self.assertIn("thresholds", r)  # --json = the full record
        self.assertEqual(r["usage"]["input_tokens"], 300)
        # dimensions alone keeps the same per-item semantics and the thresholds now come from the catalog
        rc, out, _ = run_main(jev_decide.main, ["dimensions", "--company", "acme", "--spec-file", spec, "--no-cache"])
        r = json.loads(out)
        self.assertEqual((r["action"], r["detail"]["dimensions"][0]["action"]), ("act", "act"))
        self.assertEqual(jev_decide.thresholds_for("dimensions", {})["act"], 0.60)

    def test_agent_em_lote_e_conciliacao_com_o_tasks_md(self):
        os.environ["JARVIS_STATS"] = "1"
        os.environ["JARVIS_STATS_DASHBOARD"] = "0"
        import stats
        idx = self.agents_index()
        tasks = os.path.join(self.base, "svc", "Plan", "EXP", "tasks.md")
        write(tasks, TASKS_AGENTS)

        def resp(p):
            a = {}
            for qid, q in p["questions"].items():
                tid, kind = qid.split("__")
                if kind == "agent":
                    pick = "python-engineer" if tid == "T1" else "postgres-dba"
                    conf = 0.9 if tid == "T1" else 0.5
                    a[qid] = {"type": "choice", "choice": pick, "confidence": conf,
                              "probabilities": {pick: conf, "NONE": round(1 - conf, 2)}}
                elif kind == "atomic":
                    a[qid] = {"type": "noul", "noul": 0.2 if tid == "T2" else 0.9}
                else:
                    layer = "route" if tid == "T2" else "domain"
                    a[qid] = {"type": "choice", "choice": layer, "confidence": 0.8, "probabilities": {layer: 0.8, "other": 0.2}}
            return a
        self.server.responder = resp
        rc, out, _ = run_main(jev_decide.main, ["agent", "--company", "acme", "--tasks-file", tasks, "--agents-index", idx,
                                                "--root", self.tmp, "--task", "EXP"])
        self.assertEqual(rc, 0)
        r = json.loads(out)
        self.assertEqual(len(self.server.requests), 1)  # both tasks in one call
        self.assertEqual(self.server.requests[0]["state"]["tasks"]["T2"]["where"], "src/routes.py")
        rows = {x["task"]: x for x in r["detail"]["tasks"]}
        self.assertEqual((rows["T1"]["agent"], rows["T1"]["action"], rows["T1"]["gate_hint"]), ("python-engineer", "act", "quick"))
        self.assertEqual((rows["T2"]["agent"], rows["T2"]["action"], rows["T2"]["gate_hint"], rows["T2"]["atomic_warning"]),
                         ("postgres-dba", "hint", "full", True))
        self.assertEqual((rows["T1"]["current_agent"], rows["T2"]["current_agent"]), ("python-engineer", "NONE"))
        self.assertEqual((r["action"], r["detail"]["review"]), ("hint", ["T2"]))
        self.assertIn("python-engineer", r["answer"])
        self.assertNotIn("items", r["detail"])  # compact: the per-task map only goes to the statistics
        # the statistics reconcile the per-task answers with the Agent of the approved tasks.md: T1 agrees, T2 does not
        st = stats.read_json(os.path.join(self.base, "svc", "Resume", "EXP", "statistics.json"))
        d = st["jev"]["by_decision"][0]
        self.assertEqual((d["decision"], d["compared"], d["agree"]), ("agent", 2, 1))
        self.assertEqual((st["jev"]["compared"], st["jev"]["agreed"]), (2, 1))
        # scope: the JEV answer against the scope declared (and confirmed) with stats.py scope
        self.server.responder = lambda p: {"scope": {"type": "score", "score": 1.0, "confidence": 0.8,
                                                     "probabilities": {"0": 0, "1": 0.8, "2": 0.2, "3": 0}}}
        run_main(jev_decide.main, ["scope", "--company", "acme", "--request", "exportar", "--root", self.tmp, "--task", "EXP", "--no-cache"])
        run_main(stats.main, ["scope", "Large", "--root", self.tmp, "--task", "EXP", "--company", "acme"])
        st = stats.read_json(os.path.join(self.base, "svc", "Resume", "EXP", "statistics.json"))
        by = {d["decision"]: d for d in st["jev"]["by_decision"]}
        self.assertEqual((by["scope"]["compared"], by["scope"]["agree"]), (1, 0))  # JEV said Médio, the user confirmed Large
        # --llm-answer --why records the override as the agreement (never reconciled twice)
        rc, out, _ = run_main(jev_decide.main, ["scope", "--company", "acme", "--request", "exportar", "--root", self.tmp, "--task", "EXP",
                                                "--llm-answer", "Grande", "--why", "card com 12 arquivos"])
        r = json.loads(out)
        self.assertEqual((r["agree"], r["why"]), (False, "card com 12 arquivos"))
        st = stats.read_json(os.path.join(self.base, "svc", "Resume", "EXP", "statistics.json"))
        by = {d["decision"]: d for d in st["jev"]["by_decision"]}
        self.assertEqual((by["scope"]["compared"], by["scope"]["agree"]), (2, 0))

    def test_route_com_root_coleta_os_sinais_do_repositorio(self):
        idx = self.agents_index()
        repo = os.path.join(self.tmp, "repo")
        write(os.path.join(repo, "go.mod"), "module x\n")
        write(os.path.join(repo, "package.json"), json.dumps({"dependencies": {"react": "18"}, "devDependencies": {"cypress": "13"}}))
        write(os.path.join(repo, "infra", "main.tf"), 'provider "aws" {}\n')
        write(os.path.join(repo, "api", "Svc.csproj"), "<Project/>")
        write(os.path.join(repo, "node_modules", "x", "go.mod"), "ignored")
        self.server.responder = lambda p: {**{k: {"type": "noul", "noul": 0.1} for k in p["questions"] if k != "route"},
                                           "route": {"type": "choice", "choice": "python-engineer", "confidence": 0.8,
                                                     "probabilities": {"python-engineer": 0.8, "none": 0.2}}}
        rc, out, _ = run_main(jev_decide.main, ["route", "--request", "ajusta o endpoint", "--root", repo, "--agents-index", idx])
        self.assertEqual(rc, 0)
        sig = self.server.requests[0]["state"]["repository_signals"]
        for s in ("Go (go.mod)", "Node/TypeScript (package.json)", "npm: react", "npm: cypress", "Terraform", "terraform provider aws", "C# (.csproj)"):
            self.assertIn(s, sig)
        self.assertNotIn("ignored", sig)
        # --signals wins over the collection; --root . collects nothing
        rc, out, _ = run_main(jev_decide.main, ["route", "--request", "x", "--root", repo, "--signals", "pyproject.toml", "--agents-index", idx, "--no-cache"])
        self.assertEqual(self.server.requests[-1]["state"]["repository_signals"], "pyproject.toml")
        rc, out, _ = run_main(jev_decide.main, ["route", "--request", "y", "--agents-index", idx, "--no-cache"])
        self.assertNotIn("repository_signals", self.server.requests[-1]["state"])
        self.assertEqual(jev_decide.repo_signals(os.path.join(self.tmp, "nope")), "")

    def test_gates_consultam_o_jev_por_padrao_e_no_jev_desliga(self):
        spec = os.path.join(self.tmp, "Plan", "EXP", "spec.md")
        write(spec, SPEC)
        tasks = os.path.join(self.tmp, "Plan", "EXP", "tasks.md")
        write(tasks, TASKS)
        self.server.responder = lambda p: {qid: ({"type": "noul", "noul": 0.9} if q["type"] == "noul" else
                                                 {"type": "choice", "choice": "domain", "confidence": 0.8, "probabilities": {"domain": 0.8}})
                                           for qid, q in p["questions"].items()}
        rc, out, _ = run_main(validate_spec.main, [spec, "--company", "acme"])  # no --jev: runs, the company's JEV is on
        self.assertIn("INFO  jev: 2 criterion(s) evaluated", out)
        rc, out, _ = run_main(validate_spec.main, [spec, "--company", "acme", "--no-jev"])
        self.assertNotIn("criterion(s) evaluated", out)
        rc, out, _ = run_main(validate_spec.main, [spec, "--company", "off"])  # disabled and implicit: silence
        self.assertNotIn("INFO  jev", out)
        rc, out, _ = run_main(validate_spec.main, [spec, "--company", "off", "--jev"])  # disabled and explicit: one INFO line
        self.assertIn("INFO  jev unavailable", out)
        n = len(self.server.requests)
        rc, out, _ = run_main(validate_tasks.main, [tasks, "--company", "acme"])
        self.assertIn("INFO  jev: 2 task(s) evaluated", out)
        self.assertEqual(len(self.server.requests), n + 1)
        rc, out, _ = run_main(validate_tasks.main, [tasks, "--company", "acme", "--no-jev"])
        self.assertNotIn("task(s) evaluated", out)
        self.assertEqual(len(self.server.requests), n + 1)
        self.assertEqual(validate_tasks.chain_passthrough(argparse.Namespace(company="acme", jev=False, config=None)),
                         ["--company", "acme", "--no-jev"])
        self.assertEqual(validate_tasks.chain_passthrough(argparse.Namespace(company="acme", jev=False, config=None), jev=False),
                         ["--company", "acme"])

    def test_roteador_concilia_com_o_agente_despachado(self):
        os.environ["JARVIS_STATS"] = "1"
        os.environ["JARVIS_STATS_DASHBOARD"] = "0"
        os.environ["CLAUDE_CODE_SESSION_ID"] = "sess-route-1"
        import stats
        idx = self.agents_index()
        self.server.responder = lambda p: {**{k: {"type": "noul", "noul": 0.1} for k in p["questions"] if k != "route"},
                                           "route": {"type": "choice", "choice": "python-engineer", "confidence": 0.8,
                                                     "probabilities": {"python-engineer": 0.8, "none": 0.2}}}
        rc, out, _ = run_main(jev_decide.main, ["route", "--request", "endpoint", "--agents-index", idx])
        self.assertEqual(rc, 0)
        run_main(jev_decide.main, ["route", "--request", "outro", "--agents-index", idx, "--no-cache"])
        run_main(jev_decide.main, ["route", "--request", "terceiro", "--agents-index", idx, "--no-cache"])
        store = stats.Store.from_env()
        ev = stats.read_jsonl(stats.router_path(store))
        self.assertEqual(len(ev), 3)
        base = ev[0]["ts"] - 10_000
        for i, e in enumerate(ev):  # the three decisions were recorded in the same second: space them out
            e["ts"] = base + i * 1000
        with open(stats.router_path(store), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(e) + "\n" for e in ev))
        os.makedirs(store.sessions, exist_ok=True)
        # 1st: the same agent dispatched = agreement; 2nd: another agent = disagreement; 3rd: nothing in the window = not compared
        stats.append_jsonl(store.session_events("sess-route-1"), [
            {"t": "sub_start", "ts": base + 5, "sid": "sess-route-1", "aid": "a1", "atype": "jarvis:development:python-engineer"},
            {"t": "sub_start", "ts": base + 1005, "sid": "sess-route-1", "aid": "a2", "atype": "go-senior-engineer"},
            {"t": "sub_start", "ts": base + 2000 + stats.ROUTE_OUTCOME_WINDOW + 1, "sid": "sess-route-1", "aid": "a3", "atype": "python-engineer"},
        ])
        snap = stats.router_snapshot(store)
        self.assertEqual((snap["jev"]["events"], snap["jev"]["compared"], snap["jev"]["agreed"]), (3, 2, 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
