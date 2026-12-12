#!/usr/bin/env python3
"""
Tests of the language of statistics.md (scripts/stats.py).

statistics.md / statistics_vN.md follow the language of the artifacts: Portuguese when it starts with `pt`
(byte-identical to what the script always wrote), English otherwise - the default. statistics.json does not
change with the language (its values are English; the dashboard translates them); it only gains the `language`
field. The cases below carry the Portuguese values of statistics.json written before the English values: the
documents are still the same in both languages. tasks.md is read the same way in the English and in the
Portuguese structure.

Run: python3 scripts/tests/test_lang_stats.py -v   (standard library only)
"""

import copy
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(TESTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, TESTS_DIR)
import jarvis_paths  # noqa: E402
import lang_util  # noqa: E402
import stats  # noqa: E402
import test_stats  # noqa: E402  (Env, FlowTest: the simulated run of the skill)

FIXTURE = os.path.join(TESTS_DIR, "fixtures", "single_flow_before_multi_system.json")
ACCENTED_RE = re.compile(r"[À-ÖØ-öø-ÿ]")
# Portuguese headings, labels, columns and fixed words of statistics.md: none may appear in the English document.
PORTUGUESE_NAMES = [
    "projeto:", "atualizado_em:", "sessoes:", "# Estat", "Gerado por", "Etapa", "Escopo", "Progresso", "Tempo ativo",
    "Aguardando", "aguardando", "entrada", "cache lido", "cache gravado", "respostas", "Fim:", "Modelo", "Agente",
    "Execuç", "execuç", "Previs", "Acima do previsto", "Tarefas", "Commits de tarefa", "Retrabalho", "reprovado",
    "evitado", "arquivo", "Arquivo", "por etapa", "ativo", "Ativo", "Subagentes", "Nenhum", "Falhas", "Prompt inicial",
    "Prompt Final", "registrado", "Registrado", "Artefato", "Grupo", "Atualizado", "Eventos", "Seguidas", "Dicas",
    "Adiadas", "Sombra", "sombra", "Leitura", "Navega", "chamada", "Por tipo", "grafo", "economizados", "comandos",
    "desabilitado", "habilitado", "Estado", "atividade", "conclu", "andamento", "pulada", "pendente",
    "trabalhando", "pausada", "ociosa", "n/d", "nenhum", "informado", "inferido", "estimativa", "sem etapa", "Pequeno",
    "Grande", "Complexo", "Testes", "dos 2 sistemas",
]


def fixture():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def case_aggregate():
    """The finished feature of the fixture, aggregate view (statistics.md)."""
    return fixture()["statistics.json"]


def case_execution():
    """The same feature, one execution (statistics_v1.md)."""
    return fixture()["statistics_v1.json"]


def case_running():
    """A run in progress with every optional block filled in: forecast, gate log, JEV, code reading, RTK, prompts."""
    s = copy.deepcopy(fixture()["statistics_v1.json"])
    s.update(status="em andamento", current_stage="execute", current_step="verifier", scope="Grande",
             scope_source="inferido pelo tasks.md", execucao=2, jarvis_version="9.9.9")
    s["live"] = dict(s["live"], state="waiting", stage="execute")
    s["progress"] = {"pct": 62, "basis": "histórico (3 feature(s))", "stages": {}}
    s["forecast"] = {"remaining_s": 900, "eta": "2026-09-21T12:30:00", "basis": "histórico (1 execução anteriores)",
                     "overrun": ["specify", "execute"], "per_stage": {"execute": 600, "resume": 300}, "per_step": {}, "samples": 1}
    s["totals"].update(ended=None, ended_ts=None, ended_reason=None)
    by_key = {r["key"]: r for r in s["stages"]}
    by_key["specify"]["segments"] = 2
    by_key["execute"]["status"] = "running"
    by_key["execute"]["end"] = None
    by_key["execute"]["verifier"].update(status="running", end=None, segments=2)
    by_key["validation"].update(status="inline")
    by_key["resume"].update(status="pending", start=None, end=None)
    s["execute"].update(done=2, gate_log={
        "runs": 7, "time_s": 185.0, "failed": 2, "cached": 3, "cache_saved_s": 64.0, "timeouts": 1, "sensor_runs": 2,
        "sensor_time_s": 41.0, "eol_fixed": 4,
        "by_stage": [{"stage": "execute", "name": "Execute", "runs": 5, "time_s": 120.0, "failed": 1},
                     {"stage": "verifier", "name": "Verifier", "runs": 1, "time_s": 45.0, "failed": 0},
                     {"stage": None, "name": "sem etapa", "runs": 1, "time_s": 20.0, "failed": 1}]})
    s["subagents"][0]["status"] = "em andamento"
    s["prompt"] = {"initial": {"text": "/jarvis-dev NN-1234 export orders as CSV", "recorded": "2026-09-21T11:13:20"},
                   "summary": "Export the orders of the month as CSV, asynchronous job.",
                   "files": ["src/orders/export.py", "docs/export spec.md"], "recorded": "2026-09-21T11:14:00"}
    names = [("Constitution/guidelines.md", "Guidelines", "Constitution"), ("Constitution/jira/nn-1234.md", "Card NN-1234", "Constitution"),
             ("Plan/NN-1234/spec.md", "Spec", "Plan"), ("Plan/NN-1234/plan.md", "Plan (blueprint)", "Plan"),
             ("Plan/NN-1234/validation.md", "Verifier (validation)", "Plan"),
             ("Plan/NN-1234/validacao-final_v2.md", "Validação final v2", "Plan"),
             ("Resume/NN-1234/pull-request.md", "Pull request", "Resume"), ("Resume/NN-1234/testes-qa.md", "Testes QA", "Resume"),
             ("Resume/NN-1234/decisoes.md", "Decisões", "Resume"), ("Resume/NN-1234/testes-manuais.md", "Testes manuais", "Resume"),
             ("Resume/NN-1234/statistics.md", "Estatísticas", "Resume"), ("Resume/NN-1234/statistics_v2.md", "Estatísticas v2", "Resume"),
             ("state.md", "State (decisões e handoff)", "Memória"), ("lessons.md", "Lições", "Memória"),
             ("Plan/NN-1234/my notes.md", "Tasks", "Plan")]
    s["artifacts"] = [{"name": n, "group": g, "file": f, "path": f, "version": None, "updated": "2026-09-21T11:50:00", "size": 10}
                      for f, n, g in names]
    s["jev"] = {"events": 5, "api_calls": 4, "cached": 1, "input_tokens": 12400, "output_tokens": 30, "cost_usd": 0.0005,
                "latency_ms_avg": 210, "actions": {"act": 2, "hint": 1, "defer": 1, "shadow": 1}, "compared": 3, "agreed": 2,
                "models": ["jev-1", "jev-2"],
                "by_decision": [{"decision": "scope", "events": 3, "input_tokens": 8000, "act": 2, "hint": 0, "defer": 0, "shadow": 1,
                                 "compared": 2, "agree": 1, "last_answer": "Medium", "last": "2026-09-21T11:20:00"},
                                {"decision": "skip_plan", "events": 2, "input_tokens": 4400, "act": 0, "hint": 1, "defer": 1,
                                 "shadow": 0, "compared": 0, "agree": 0, "last_answer": None, "last": None}]}
    s["leitura"] = {"available": True, "navigation": {"calls": 40, "tokens": 52000}, "rereads": {"calls": 6, "tokens": 9000},
                    "diff": {"calls": 3, "tokens": 2500}, "code_read": {"calls": 20, "tokens": 30000},
                    "shell": {"calls": 8, "tokens": 7000}, "search": {"calls": 9, "tokens": 5000},
                    "graph": {"calls": 3, "tokens": 10000}, "files": 14,
                    "top_files": [{"file": "src/orders/export.py", "reads": 5, "agents": 2, "tokens": 8200},
                                  {"file": "src/orders/model.py", "reads": 2, "agents": 1, "tokens": 900}]}
    s["rtk"] = {"state": "ativo", "saved_tokens": 18300, "savings_pct": 61.5, "commands": 22, "input_tokens": 29800,
                "output_tokens": 11500, "final": False, "cost_avoided_usd": 0.0}
    s["sessions"] = [
        {"sid": "11111111-2222-3333-4444-555555555555", "execucao": 1, "start": "2026-09-21T11:13:20", "last": "2026-09-21T11:40:00",
         "live": "offline", "active_s": 900.0, "tokens": 12000, "stages_done": ["constitution", "specify", "tasks"]},
        {"sid": "99999999-2222-3333-4444-555555555555", "execucao": 2, "start": "2026-09-21T11:41:00", "last": "2026-09-21T12:11:40",
         "live": "between", "active_s": 1930.0, "tokens": None, "stages_done": []},
        {"sid": None, "start": None, "last": None},
    ]
    return s


def case_no_hooks():
    """A harness without hooks: no tokens, no tasks.md, nothing seen yet, scope unknown, RTK not installed."""
    s = copy.deepcopy(fixture()["statistics_v1.json"])
    s.update(status="em andamento", current_stage="constitution", scope=None, scope_source=None, hooks_seen=False,
             tokens_available=False, model=None, models=[], agents_used=[], subagents=[], gates=[], artifacts=[], prompt=None,
             execucao=None, jarvis_version=None)
    s["live"] = dict(s["live"], state="active")
    s["progress"] = {"pct": 4, "basis": "estimativa inicial", "stages": {}}
    s["forecast"] = {"remaining_s": 3000, "eta": None, "basis": "estimativa inicial (sem histórico)", "overrun": [],
                     "per_stage": {"constitution": 180}, "per_step": {}, "samples": 0}
    s["totals"].update(ended="2026-09-21T11:20:00", ended_reason="ociosa")
    s["execute"] = {"commits": 1, "done": 0, "gate_log": {"runs": 1, "time_s": 3.0, "by_stage": []}, "rework_commits": 0,
                    "tasks_total": None}
    for r in s["stages"]:
        r.pop("verifier", None)
    s["rtk"] = {"state": "ausente"}
    return s


def case_no_transcript():
    """Hooks arrived but the transcript is not readable: tokens unavailable; orchestration progress; RTK without reading."""
    s = copy.deepcopy(fixture()["statistics.json"])
    s.update(status="em andamento", current_stage="tasks", scope="Complexo", scope_source="informado", tokens_available=False,
             execucoes_count=3)
    s["live"] = dict(s["live"], state="paused")
    s["progress"] = {"pct": 50, "basis": "média dos 2 sistemas", "stages": {}, "systems_done": 1, "systems": 2}
    s["forecast"] = {"remaining_s": 60, "eta": "2026-09-21T12:20:00", "basis": "histórico (4 execuções anteriores)", "overrun": [],
                     "per_stage": {}, "per_step": {}, "samples": 4}
    s["rtk"] = {"state": "sem_leitura"}
    s["sessions"][0]["live"] = "idle"
    return s


CASES = {"aggregate": case_aggregate, "execution": case_execution, "running": case_running, "no_hooks": case_no_hooks,
         "no_transcript": case_no_transcript}


# Output of render_md BEFORE the language support, for the cases below (captured with the untouched function), plus the
# profile of the run (" · **Perfil:** Completo", next to the scope) that statistics written since the run profile carry.
EXPECTED_PT_SHA256 = {
    "aggregate": "dca46c50a27617b9df5b374db636a04716872a4e21b5999e632496074f572ef0",
    "execution": "c09f2bf2268a37df931c824a7c4697b030c5f4a1c6926654910b074f355af4cb",
    "running": "394a77445c9d59269c646bbe742e038fb839e4fd854d7bb62198e219531f6264",
    "no_hooks": "48c2a04858e006e35229139b1af16346604d229e59bec1e679ee6ca96634c5b7",
    "no_transcript": "3335d7233a48a4e72d0294f305357a0b0aba7ff52eb6a367b82f614545f2ee9a",
}
EXPECTED_PT_RUNNING = "\n".join([
    "---",
    "task: NN-1234",
    "projeto: meu-servico",
    "atualizado_em: 2026-09-21T12:11:40",
    "status: em andamento",
    "sessoes: 3",
    "jarvis: 9.9.9",
    "---",
    "",
    "# Estatísticas - NN-1234 · execução v2",
    "",
    "> Gerado por `scripts/stats.py` a partir dos hooks e do transcript da sessão. Não edite à mão: o estado canônico fica em `statistics.json`, ao lado deste arquivo.",
    "",
    "**Status:** em andamento (aguardando o usuário) · **Etapa atual:** Execute › Verifier · **Escopo:** Grande (inferido pelo tasks.md) · **Perfil:** Completo · **Progresso:** 62% do processo (histórico (3 feature(s)))",
    "",
    "**Tempo ativo:** 47m10s · **Aguardando o usuário:** 11m10s (entre etapas: 10m40s) · **Início:** 2026-09-21T11:13:20",
    "",
    "**Tokens:** 41.6k - entrada 110 · saída 4.1k · cache lido 33k · cache gravado 4.4k (22 respostas)",
    "**Fim:** - · **Modelo:** claude-teste-principal (+ claude-teste-haiku) · **Agentes:** verifier ×2, business-validator ×1, feature-code-reviewer ×1, phase-batch-worker ×1, pull-request-writer ×1",
    "",
    "**Execução:** v2 - uma invocação da skill; o agregado de todas as execuções está em `statistics.md`.",
    "",
    "**Previsão restante:** ~15m00s de trabalho ativo (termina por volta de 12:30, sem contar a espera pelo usuário) - base: histórico (1 execução anteriores)",
    "Acima do previsto: Specify, Execute.",
    "",
    "## Etapas",
    "",
    "| Etapa | Status | Início | Fim | Ativo | Aguardando | Tokens (entrada / saída / cache) | Previsão restante |",
    "| ----- | ------ | ------ | --- | ----- | ---------- | -------------------------------- | ----------------- |",
    "| Constitution | ✅ concluída | 11:13 | 11:15 | 1m40s | 0s | 20 / 550 / 4.8k | - |",
    "| Specify (×2) | ✅ concluída | 11:20 | 11:30 | 9m30s | 30s | 20 / 1.2k / 4.8k | - |",
    "| Plan | ⏭ pulada | - | - | - | - | - | - |",
    "| Tasks | ✅ concluída | 11:35 | 11:40 | 5m00s | 0s | 10 / 200 / 2.4k | - |",
    "| Execute | ▶ em andamento | 11:40 | - | 22m30s | 0s | 35 / 1.6k / 19.4k | ~10m00s |",
    "| Validation | ✅ dentro do Execute | 12:03 | 12:04 | 1m00s | 0s | 20 / 400 / 4.8k | - |",
    "| Resume | · pendente | - | - | - | - | - | ~5m00s |",
    "",
    "## Execute",
    "",
    "- Tarefas: 2/3 concluídas (commits)",
    "- Retrabalho: 1 commit(s) depois do Verifier (correções do Verifier e da Validation)",
    "- Gates: 7 execução(ões), 3m05s · 2 reprovado(s) · 3 evitado(s) pelo cache (~1m04s) · 1 timeout(s) · sensor: 2 execução(ões), 41s · 4 arquivo(s) com fim de linha normalizado - por etapa: Execute 2m00s (5) · Verifier 45s (1) · sem etapa 20s (1)",
    "- Verifier (passo de encerramento do Execute): ▶ em andamento - 11:56 → - · 6m40s ativo · 11.6k tokens (×2)",
    "",
    "## Subagentes",
    "",
    "| Agente | Etapa | Status | Início | Duração | Tokens |",
    "| ------ | ----- | ------ | ------ | ------- | ------ |",
    "| phase-batch-worker | Execute | em andamento | 11:46 | 3m20s | 6.8k |",
    "| verifier | Execute | concluído | 11:56 | 5m00s | 10.3k |",
    "| business-validator | Validation | concluído | 12:03 | 0s | 0 |",
    "| feature-code-reviewer | Validation | concluído | 12:03 | 0s | 0 |",
    "| verifier | Validation | concluído | 12:04 | 0s | 0 |",
    "| pull-request-writer | Resume | concluído | 12:05 | 0s | 0 |",
    "",
    "## Gates",
    "",
    "| Script | Execuções | Falhas |",
    "| ------ | --------- | ------ |",
    "| `validate_constitution.py` | 2 | 1 |",
    "| `validate_spec.py` | 2 | 0 |",
    "| `validate_tasks.py` | 2 | 0 |",
    "| `validate_state.py` | 2 | 0 |",
    "| `validate_validation.py` | 2 | 0 |",
    "| `validate_resume.py` | 1 | 0 |",
    "",
    "## Prompt inicial",
    "",
    "~~~~text",
    "/jarvis-dev NN-1234 export orders as CSV",
    "~~~~",
    "",
    "_O que o usuário digitou ao chamar a skill (segredos mascarados), registrado em 2026-09-21T11:13:20._",
    "",
    "## Prompt Final (resumo da skill)",
    "",
    "Export the orders of the month as CSV, asynchronous job.",
    "",
    "Arquivos e contexto: `src/orders/export.py`, `docs/export spec.md`",
    "",
    "_Registrado em 2026-09-21T11:14:00 por `stats.py prompt`._",
    "",
    "## Artefatos",
    "",
    "| Artefato | Grupo | Arquivo | Atualizado |",
    "| -------- | ----- | ------- | ---------- |",
    "| Guidelines | Constitution | [Constitution/guidelines.md](Constitution/guidelines.md) | 2026-09-21 11:50 |",
    "| Card NN-1234 | Constitution | [Constitution/jira/nn-1234.md](Constitution/jira/nn-1234.md) | 2026-09-21 11:50 |",
    "| Spec | Plan | [Plan/NN-1234/spec.md](Plan/NN-1234/spec.md) | 2026-09-21 11:50 |",
    "| Plan (blueprint) | Plan | [Plan/NN-1234/plan.md](Plan/NN-1234/plan.md) | 2026-09-21 11:50 |",
    "| Verifier (validation) | Plan | [Plan/NN-1234/validation.md](Plan/NN-1234/validation.md) | 2026-09-21 11:50 |",
    "| Validação final v2 | Plan | [Plan/NN-1234/validacao-final_v2.md](Plan/NN-1234/validacao-final_v2.md) | 2026-09-21 11:50 |",
    "| Pull request | Resume | [Resume/NN-1234/pull-request.md](Resume/NN-1234/pull-request.md) | 2026-09-21 11:50 |",
    "| Testes QA | Resume | [Resume/NN-1234/testes-qa.md](Resume/NN-1234/testes-qa.md) | 2026-09-21 11:50 |",
    "| Decisões | Resume | [Resume/NN-1234/decisoes.md](Resume/NN-1234/decisoes.md) | 2026-09-21 11:50 |",
    "| Testes manuais | Resume | [Resume/NN-1234/testes-manuais.md](Resume/NN-1234/testes-manuais.md) | 2026-09-21 11:50 |",
    "| Estatísticas | Resume | [Resume/NN-1234/statistics.md](Resume/NN-1234/statistics.md) | 2026-09-21 11:50 |",
    "| Estatísticas v2 | Resume | [Resume/NN-1234/statistics_v2.md](Resume/NN-1234/statistics_v2.md) | 2026-09-21 11:50 |",
    "| State (decisões e handoff) | Memória | [state.md](state.md) | 2026-09-21 11:50 |",
    "| Lições | Memória | [lessons.md](lessons.md) | 2026-09-21 11:50 |",
    "| Tasks | Plan | [Plan/NN-1234/my notes.md](Plan/NN-1234/my%20notes.md) | 2026-09-21 11:50 |",
    "",
    "## JEV (TypeSafe)",
    "",
    "- Decisões assistidas: 5 (4 chamada(s) à API, 1 do cache) · tokens de entrada 12.4k · latência média 210 ms · modelo(s): jev-1, jev-2",
    "- Ações: seguidas 2 · dicas 1 · adiadas 1 · sombra 1 · concordância LLM×JEV (sombra ou desfecho): 2/3",
    "",
    "| Decisão | Eventos | Tokens | Seguidas | Dicas | Adiadas | Sombra | Concordância | Última resposta |",
    "| ------- | ------- | ------ | -------- | ----- | ------- | ------ | ------------ | --------------- |",
    "| scope | 3 | 8k | 2 | 0 | 0 | 1 | 1/2 | Medium |",
    "| skip_plan | 2 | 4.4k | 0 | 1 | 1 | 0 | - | - |",
    "",
    "## Leitura de código",
    "",
    "- Navegação (Read de código, shell de leitura/busca, Grep/Glob e consultas ao grafo): 40 chamadas, ~52k tokens · releituras de arquivo: 6 (~9k) · diffs do git: 3 (~2.5k)",
    "- Por tipo: Read 20 (~30k) · shell 8 (~7k) · Grep/Glob 9 (~5k) · grafo de código 3 (~10k) · 14 arquivo(s) de código lidos",
    "",
    "| Arquivo mais lido | Leituras | Agentes | Tokens (est.) |",
    "| ----------------- | -------- | ------- | ------------- |",
    "| `src/orders/export.py` | 5 | 2 | 8.2k |",
    "| `src/orders/model.py` | 2 | 1 | 900 |",
    "",
    "## RTK",
    "",
    "- Tokens economizados: 18.3k (61.5%) · comandos via RTK: 22 · saída dos comandos 29.8k → 11.5k · execução em andamento (leitura ao vivo)",
    "",
    "## Execuções",
    "",
    "| Execução | Sessão | Início | Última atividade | Estado | Ativo | Tokens | Etapas concluídas nela |",
    "| -------- | ------ | ------ | ---------------- | ------ | ----- | ------ | ---------------------- |",
    "| - | `-` | - | - | - | - | n/d | - |",
    "| v1 | `11111111` | 2026-09-21T11:13:20 | 2026-09-21T11:40:00 | sessão parada | 15m00s | 12k | Constitution, Specify, Tasks |",
    "| v2 | `99999999` | 2026-09-21T11:41:00 | 2026-09-21T12:11:40 | aguardando confirmação para avançar | 32m10s | n/d | - |",
    "",
])
EXPECTED_PT_NO_HOOKS = "\n".join([
    "---",
    "task: NN-1234",
    "projeto: meu-servico",
    "atualizado_em: 2026-09-21T12:11:40",
    "status: em andamento",
    "sessoes: 1",
    "jarvis: -",
    "---",
    "",
    "# Estatísticas - NN-1234",
    "",
    "> Gerado por `scripts/stats.py` a partir dos hooks e do transcript da sessão. Não edite à mão: o estado canônico fica em `statistics.json`, ao lado deste arquivo.",
    "",
    "**Status:** em andamento (trabalhando) · **Etapa atual:** Constitution · **Escopo:** não informado · **Perfil:** Completo · **Progresso:** 4% do processo (estimativa inicial)",
    "",
    "**Tempo ativo:** 47m10s · **Aguardando o usuário:** 11m10s (entre etapas: 10m40s) · **Início:** 2026-09-21T11:13:20",
    "",
    "**Tokens:** n/d - nenhum hook desta skill chegou nesta sessão (harness sem hooks, ou o comando do hook do SKILL.md falhando - veja references/statistics.md › Problemas comuns); etapas, gates, commits e subagentes também não foram vistos",
    "**Fim:** 2026-09-21T11:20:00 (ociosa) · **Modelo:** n/d · **Agentes:** nenhum",
    "",
    "**Previsão restante:** ~50m00s de trabalho ativo (termina por volta de , sem contar a espera pelo usuário) - base: estimativa inicial (sem histórico)",
    "",
    "## Etapas",
    "",
    "| Etapa | Status | Início | Fim | Ativo | Aguardando | Tokens (entrada / saída / cache) | Previsão restante |",
    "| ----- | ------ | ------ | --- | ----- | ---------- | -------------------------------- | ----------------- |",
    "| Constitution | ✅ concluída | 11:13 | 11:15 | 1m40s | 0s | n/d | ~3m00s |",
    "| Specify | ✅ concluída | 11:20 | 11:30 | 9m30s | 30s | n/d | - |",
    "| Plan | ⏭ pulada | - | - | - | - | - | - |",
    "| Tasks | ✅ concluída | 11:35 | 11:40 | 5m00s | 0s | n/d | - |",
    "| Execute | ✅ concluída | 11:40 | 12:03 | 22m30s | 0s | n/d | - |",
    "| Validation | ✅ concluída | 12:03 | 12:04 | 1m00s | 0s | n/d | - |",
    "| Resume | ✅ concluída | 12:05 | 12:11 | 6m40s | 0s | n/d | - |",
    "",
    "## Execute",
    "",
    "- Commits de tarefa: 1 (total de tarefas ainda desconhecido - `tasks.md` não encontrado)",
    "- Gates: 1 execução(ões), 3s",
    "",
    "## Subagentes",
    "",
    "Nenhum subagente até agora.",
    "",
    "## Gates",
    "",
    "Nenhum gate executado até agora.",
    "",
    "## Prompt inicial",
    "",
    "Não registrado (gravado automaticamente quando a execução da skill abre).",
    "",
    "## Prompt Final (resumo da skill)",
    "",
    "Não registrado (a skill grava o resumo com `stats.py prompt` no início do fluxo).",
    "",
    "## Artefatos",
    "",
    "Nenhum artefato gravado ainda.",
    "",
    "## JEV (TypeSafe)",
    "",
    "Nenhuma decisão assistida pelo JEV nesta feature (JEV desabilitado para a empresa, ou não acionado).",
    "",
    "## Leitura de código",
    "",
    "Sem leitura de código registrada (transcript indisponível).",
    "",
    "## RTK",
    "",
    "RTK habilitado, mas não instalado (`rtk` fora do PATH): os comandos rodaram sem ele.",
    "",
    "## Execuções",
    "",
    "| Execução | Sessão | Início | Última atividade | Estado | Ativo | Tokens | Etapas concluídas nela |",
    "| -------- | ------ | ------ | ---------------- | ------ | ----- | ------ | ---------------------- |",
    "| - | `11111111` | 2026-09-21T11:13:20 | 2026-09-21T12:11:40 | - | - | n/d | - |",
    "",
])


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class PortugueseUnchangedTest(unittest.TestCase):
    """Portuguese is the source: for a `pt*` language the document is byte-identical to the one written before."""

    def test_pt_br_identico_ao_comportamento_anterior(self):
        self.maxDiff = None
        self.assertEqual(stats.render_md(case_running(), "pt-BR"), EXPECTED_PT_RUNNING)
        self.assertEqual(stats.render_md(case_no_hooks(), "pt-BR"), EXPECTED_PT_NO_HOOKS)
        for name, build in CASES.items():
            for language in ("pt-BR", "pt", "PT-pt"):
                self.assertEqual(sha(stats.render_md(build(), language)), EXPECTED_PT_SHA256[name], f"{name} ({language})")

    def test_pt_br_igual_ao_documento_da_fixture(self):
        """The documents recorded in the fixture of the complete flow (written by a previous version of the script)."""
        fx = fixture()
        for name in ("statistics", "statistics_v1"):
            s = fx[name + ".json"]
            self.assertEqual(test_stats._normalized(stats.render_md(s, "pt-BR")), test_stats._normalized(fx[name + ".md"]), name)

    def test_idioma_gravado_nas_estatisticas_decide(self):
        s = dict(case_running(), language="pt-BR")
        self.assertEqual(stats.render_md(s), EXPECTED_PT_RUNNING)
        self.assertEqual(stats.gate_log_line({"runs": 1, "time_s": 3.0, "by_stage": []}), "- Gates: 1 execução(ões), 3s")


class EnglishDocumentTest(unittest.TestCase):
    """Any other language, and no language at all: English structure and text, nothing left in Portuguese."""

    def documents(self):
        for name, build in CASES.items():
            yield name + " (en)", stats.render_md(build(), "en")
            yield name + " (es)", stats.render_md(build(), "es")
            yield name + " (language field)", stats.render_md(dict(build(), language="en-US"))
            with mock.patch.object(jarvis_paths, "resolve_language", side_effect=RuntimeError("no configuration")):
                yield name + " (no language)", stats.render_md(build())

    def test_sem_residuo_de_portugues(self):
        for label, md in self.documents():
            for n, line in enumerate(md.split("\n"), 1):
                self.assertIsNone(ACCENTED_RE.search(line), f"{label}, line {n}: {line}")
                hit = [w for w in PORTUGUESE_NAMES if w in line]
                self.assertEqual(hit, [], f"{label}, line {n}: {line}")

    def test_mesmo_documento_para_qualquer_idioma_que_nao_e_portugues(self):
        for name, build in CASES.items():
            en = stats.render_md(build(), "en")
            self.assertEqual(stats.render_md(build(), "es"), en, name)
            with mock.patch.object(jarvis_paths, "resolve_language", side_effect=RuntimeError("no configuration")):
                self.assertEqual(stats.render_md(build()), en, name)

    def test_estrutura_em_ingles(self):
        md = stats.render_md(case_running(), "en")
        for line in ("project: meu-servico", "updated_at: 2026-09-21T12:11:40", "status: in progress", "sessions: 3",
                     "# Statistics - NN-1234 · run v2", "## Stages", "## Execute", "## Subagents", "## Gates",
                     "## Initial prompt", "## Final prompt (summary by the skill)", "## Artifacts", "## JEV (TypeSafe)",
                     "## Code reading", "## RTK", "## Runs",
                     "| Stage | Status | Start | End | Active | Waiting | Tokens (input / output / cache) | Remaining forecast |",
                     "| Execute | ▶ in progress | 11:40 | - | 22m30s | 0s | 35 / 1.6k / 19.4k | ~10m00s |",
                     "| Resume | · pending | - | - | - | - | - | ~5m00s |",
                     "- Tasks: 2/3 completed (commits)",
                     "| Final validation v2 | Plan | [Plan/NN-1234/validacao-final_v2.md](Plan/NN-1234/validacao-final_v2.md) | 2026-09-21 11:50 |",
                     "| State (decisions and handoff) | Memory | [state.md](state.md) | 2026-09-21 11:50 |",
                     "Over the forecast: Specify, Execute."):
            self.assertIn(line, md.split("\n"))
        self.assertIn("**Scope:** Large (inferred from tasks.md) · **Profile:** Full · **Progress:** 62% of the process (history (3 feature(s)))", md)
        self.assertIn("- basis: history (1 previous run(s))", md)
        self.assertIn("- per stage: Execute 2m00s (5) · Verifier 45s (1) · no stage 20s (1)", md)
        agg = stats.render_md(case_no_transcript(), "en")
        self.assertIn("**Scope:** Complex (declared) · **Profile:** Full · **Progress:** 50% of the process (average of the 2 systems)", agg)
        self.assertIn("**Runs:** 3 - aggregate view of the feature", agg)

    def test_mesmas_linhas_e_mesmos_numeros_nos_dois_idiomas(self):
        """One code path: the two documents have the same lines, and what is not text (numbers, times, paths) is equal."""
        for name, build in CASES.items():
            pt, en = stats.render_md(build(), "pt-BR").split("\n"), stats.render_md(build(), "en").split("\n")
            self.assertEqual(len(pt), len(en), name)
            for a, b in zip(pt, en):
                self.assertEqual(re.findall(r"\d+(?:[.:]\d+)*", a), re.findall(r"\d+(?:[.:]\d+)*", b), f"{name}: {a}")
                self.assertEqual(a.count("|"), b.count("|"), f"{name}: {a}")

    def test_todo_texto_em_ingles_tem_os_mesmos_campos(self):
        for en, pt in stats.MD_PT.items():
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", pt)), sorted(re.findall(r"\{(\w+)\}", en)), pt)
            self.assertTrue(en.strip(), pt)
            self.assertIsNone(ACCENTED_RE.search(en), en)
            self.assertEqual(pt.count("|"), en.count("|"), pt)
            self.assertEqual(pt.count("`"), en.count("`"), pt)
        for label in list(stats.STATUS_LABEL.values()) + list(stats.LIVE_LABEL.values()) + list(stats.RTK_MD_STATE.values()) \
                + stats.SCOPES + ["no stage"] + [n for _, n, _ in stats.ARTIFACTS] + [g for _, _, g in stats.ARTIFACTS]:
            self.assertIsNone(ACCENTED_RE.search(stats._artifact_label(label, "en")), label)


class LanguageResolutionTest(unittest.TestCase):
    def test_ordem_pedido_gravado_empresa_padrao(self):
        with mock.patch.object(jarvis_paths, "resolve_language", return_value="pt-BR") as rl:
            self.assertEqual(stats.resolve_md_language("acme", stored="en", explicit="es"), "es")
            self.assertEqual(stats.resolve_md_language("acme", stored="en"), "en")
            rl.assert_not_called()  # with a stored language the configuration is not even consulted
            self.assertEqual(stats.resolve_md_language("acme"), "pt-BR")
            rl.assert_called_once_with("acme", None)
            self.assertEqual(stats.md_language({"company": "acme"}), "pt-BR")  # old data, without the field
            self.assertEqual(stats.md_language({"company": "acme", "language": "en"}), "en")
        with mock.patch.object(jarvis_paths, "resolve_language", side_effect=RuntimeError("broken")):
            self.assertEqual(stats.resolve_md_language("acme"), "en")
        with mock.patch.object(jarvis_paths, "resolve_language", return_value=""):
            self.assertEqual(stats.resolve_md_language(None), "en")

    def test_escopo_aceita_os_dois_idiomas_e_guarda_o_ingles(self):
        for given, kept in (("Small", "Small"), ("medium", "Medium"), ("LARGE", "Large"), ("Complex", "Complex"),
                            ("Pequeno", "Small"), ("médio", "Medium"), ("medio", "Medium"), ("Grande", "Large"),
                            ("complexo", "Complex")):
            self.assertEqual(stats.normalize_scope(given), kept)
        self.assertIsNone(stats.normalize_scope("huge"))


class FlowLanguageTest(unittest.TestCase):
    """The complete simulated run of the skill, once per language: only the .md changes; the JSON gains `language`."""

    @staticmethod
    def run_flow(language, scope="Medium"):
        case = test_stats.FlowTest("test_full_flow")
        case.setUp()
        try:
            with mock.patch.dict(os.environ, {"JARVIS_LANGUAGE": language}):
                os.environ.pop("JARVIS_COMPANY", None)
                real_main = stats.main

                def main(argv):  # the scope announced in the artifact's language (Portuguese: the alias)
                    return real_main([scope if a == "Medium" else a for a in argv])
                with mock.patch.object(stats, "main", main):
                    case.run_flow()
            e, got = case.e, {}
            for name in sorted(os.listdir(e.task_dir)):
                if name.startswith("statistics"):
                    with open(os.path.join(e.task_dir, name), encoding="utf-8") as f:
                        txt = f.read().replace(e.tmp.replace("\\", "\\\\"), "<tmp>").replace(e.tmp, "<tmp>")
                    got[name] = json.loads(txt) if name.endswith(".json") else txt
            languages = {name: doc.pop("language", None) for name, doc in got.items() if name.endswith(".json")}
            return test_stats._normalized(got), languages
        finally:
            case.tearDown()

    def test_json_igual_e_md_no_idioma(self):
        self.maxDiff = None
        clock = test_stats.fixture_clock()  # the snapshot was recorded at UTC-3; stats.py writes local times
        clock.start()
        self.addCleanup(clock.stop)
        with open(FIXTURE, encoding="utf-8") as f:
            expected = test_stats._normalized(json.load(f))
        for name in ("statistics.json", "statistics_v1.json"):  # the fixture was written with the Portuguese values
            expected[name] = stats.english_values(expected[name])
        (pt, pt_languages), (en, en_languages) = self.run_flow("pt-BR", scope="Médio"), self.run_flow("en", scope="Medium")
        self.assertEqual(sorted(pt), sorted(expected))
        self.assertEqual(sorted(en), sorted(expected))
        for name in ("statistics.json", "statistics_v1.json"):
            self.assertEqual((pt_languages[name], en_languages[name]), ("pt-BR", "en"), name)
            expected[name].pop("language", None)
            self.assertEqual(pt[name], expected[name], name)  # the JSON of before, apart from the new field
            self.assertEqual(en[name], expected[name], name)  # and the same one whatever the language
            self.assertEqual(en[name]["scope"], "Medium")     # announced as Medium (pt run: Médio), kept in English
        for name in ("statistics.md", "statistics_v1.md"):
            self.assertEqual(pt[name], expected[name], name)
            self.assertIn("# Statistics - NN-1234", en[name])
            self.assertIn("| Plan | ⏭ skipped |", en[name])
            self.assertIn("**Scope:** Medium (declared)", en[name])
            for n, line in enumerate(en[name].split("\n"), 1):
                line = line.replace("<versão>", "").replace("<hora do arquivo>", "")  # placeholders of _normalized
                self.assertIsNone(ACCENTED_RE.search(line), f"{name}, line {n}: {line}")
                self.assertEqual([w for w in PORTUGUESE_NAMES if w in line], [], f"{name}, line {n}: {line}")

    def test_idioma_gravado_vale_nas_proximas_consolidacoes(self):
        """The language stored in the statistics is kept when the default of the configuration changes afterwards,
        and `--idioma` in a command of the skill (the user asked for another language) replaces it."""
        e = test_stats.Env()
        try:
            def language(name="statistics_v1.json"):
                return stats.read_json(os.path.join(e.task_dir, name))["language"]

            def title(name="statistics.md"):
                with open(os.path.join(e.task_dir, name), encoding="utf-8") as f:
                    return next(ln for ln in f.read().split("\n") if ln.startswith("# "))
            with mock.patch.dict(os.environ, {"JARVIS_LANGUAGE": "en"}):
                os.environ.pop("JARVIS_COMPANY", None)
                e.hook(0, "PostToolUse", tool_name="Skill", tool_input={"skill": "jarvis:jarvis-dev", "args": "NN-1234"})
                e.bash(10, test_stats.S + "validate_constitution.py")
                e.bash(20, test_stats.S + "jarvis_paths.py --task NN-1234 --mkdir")
                e.bash(30, test_stats.S + "validate_spec.py NN-1234")
                self.assertEqual((language(), language("statistics.json")), ("en", "en"))
                self.assertEqual(title(), "# Statistics - NN-1234")
                self.assertEqual(title("statistics_v1.md"), "# Statistics - NN-1234 · run v1")
            with mock.patch.dict(os.environ, {"JARVIS_LANGUAGE": "pt-BR"}):
                e.bash(40, test_stats.S + "validate_spec.py NN-1234 --checkpoint")
                self.assertEqual((language(), language("statistics.json")), ("en", "en"))
                self.assertEqual(title(), "# Statistics - NN-1234")
                e.bash(50, test_stats.S + "validate_tasks.py NN-1234 --idioma pt-BR")
                self.assertEqual((language(), language("statistics.json")), ("pt-BR", "pt-BR"))
                self.assertEqual(title(), "# Estatísticas - NN-1234")
                self.assertEqual(title("statistics_v1.md"), "# Estatísticas - NN-1234 · execução v1")
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(stats.main(["render", "--task", "NN-1234", "--root", e.repo]), 0)
                self.assertIn("# Estatísticas - NN-1234", out.getvalue())
        finally:
            e.close()


TASKS_PT = """# Exportar pedidos Tasks

**Spec**: `Plan/NN-1/spec.md`
**Status**: Aprovado
**Aprovado por**: Ana
**Data**: 2026-01-10
**Idioma**: pt-BR
**Empresa**: acme

## Execution Plan

### Phase 1: Base

T1 -> T2

### Phase 2: API

T3

## Task Breakdown

### T1: Criar o modelo

**What**: o modelo
**Requisito**: EXP-01
**Done when**:
- [x] modelo criado
- [x] teste passa
**Hash**: abc1234

---

### T2: Criar o servico

**What**: o servico
**Requisito**: EXP-02
**Done when**:
- [x] servico criado
- [ ] teste passa

---

### T3: Expor o endpoint

**What**: o endpoint
**Requisito**: EXP-03
**Done when**:
- [ ] endpoint responde

## Resumo

Nada mais.
"""
TASKS_EN = (TASKS_PT.replace("**Status**: Aprovado", "**Status**: Approved").replace("**Aprovado por**", "**Approved by**")
            .replace("**Data**", "**Date**").replace("**Idioma**: pt-BR", "**Language**: en").replace("**Empresa**", "**Company**")
            .replace("**Requisito**", "**Requirement**").replace("## Resumo", "## Summary"))


class TasksBothStructuresTest(unittest.TestCase):
    """stats.py reads tasks.md for the task list, the count and the Done-when boxes: same result in both structures."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-lang-stats-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def project(self, name, text):
        plan = os.path.join(self.tmp, name, "Plan", "NN-1")
        os.makedirs(plan)
        with open(os.path.join(plan, "tasks.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return os.path.join(self.tmp, name)

    def test_mesmo_resultado_para_as_duas_estruturas(self):
        self.assertNotEqual(TASKS_PT, TASKS_EN)
        pt, en = self.project("pt", TASKS_PT), self.project("en", TASKS_EN)
        tasks_pt, tasks_en = stats.parse_tasks(pt, "NN-1"), stats.parse_tasks(en, "NN-1")
        brief = [{k: t[k] for k in ("id", "title", "phase", "checked", "boxes")} for t in tasks_en]
        self.assertEqual(brief, [{k: t[k] for k in ("id", "title", "phase", "checked", "boxes")} for t in tasks_pt])
        self.assertEqual(brief, [
            {"id": "T1", "title": "Criar o modelo", "phase": "Phase 1 - Base", "checked": 2, "boxes": 2},
            {"id": "T2", "title": "Criar o servico", "phase": "Phase 1 - Base", "checked": 1, "boxes": 2},
            {"id": "T3", "title": "Expor o endpoint", "phase": "Phase 2 - API", "checked": 0, "boxes": 1}])
        self.assertIn("**Requirement**: EXP-01", tasks_en[0]["spec"])  # the text shown in the dashboard is the file's own
        self.assertIn("**Hash**: abc1234", tasks_en[0]["spec"])
        self.assertNotIn("Summary", tasks_en[2]["spec"])
        self.assertEqual((stats.count_tasks(pt, "NN-1"), stats.count_tasks(en, "NN-1")), (3, 3))
        for root in (pt, en):
            listed = stats.task_list(root, "NN-1", ["T2"], {"T1"}, "running")
            self.assertEqual([t["status_label"] for t in listed], ["Completed", "Running", "Queued"])
        self.assertEqual(stats.infer_scope(3), "Small")

    def test_templates_nos_dois_idiomas_dao_as_mesmas_tarefas(self):
        blocks = {}
        for name in ("tasks-template.md", "tasks-template.pt-BR.md"):
            path = lang_util.reference(name)
            if not os.path.exists(path):
                self.skipTest(name + " not found")
            blocks[name] = lang_util.template_blocks(path)[0]
        en = stats.parse_tasks(self.project("en", blocks["tasks-template.md"]), "NN-1")
        pt = stats.parse_tasks(self.project("pt", blocks["tasks-template.pt-BR.md"]), "NN-1")
        self.assertGreaterEqual(len(en), 4)
        self.assertEqual([(t["id"], (t["phase"] or "")[:6], t["checked"], t["boxes"]) for t in en],
                         [(t["id"], (t["phase"] or "")[:6], t["checked"], t["boxes"]) for t in pt])
        self.assertTrue(all(t["boxes"] and (t["phase"] or "").startswith("Phase ") for t in en))


if __name__ == "__main__":
    unittest.main()
