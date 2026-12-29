#!/usr/bin/env python3
"""Testes dos validadores do jarvis-dev (gates determinísticos).

Cobrem os furos encontrados na análise de 2026-09: veredito inconsistente aprovado,
evidência trivial (127.0.0.1:8765), parser de fases atribuindo tudo à última fase,
gate vazio saindo com 0, crash com diretório, checkpoint sem encadeamento.

Rode: python3 scripts/tests/test_validators.py
"""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

# Este arquivo mora em scripts/tests/; os módulos testados, um nível acima.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import check_commit  # noqa: E402
import jarvis_company  # noqa: E402
import jarvis_paths  # noqa: E402
import validate_state  # noqa: E402
import validate_tasks  # noqa: E402
import validate_validation  # noqa: E402
from validate_resume import check_pr  # noqa: E402


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def run_capture(fn, argv):
    """(código de saída, stdout) de um main() de validador."""
    out = io.StringIO()
    with redirect_stdout(out):
        rc = fn(argv)
    return rc, out.getvalue()


def git(repo, *argv):
    """Roda git no repositório temporário (identidade fixa, sem autocrlf). Falha -> RuntimeError."""
    out = subprocess.run(
        ["git", "-C", repo, "-c", "user.email=t@t", "-c", "user.name=t", "-c", "core.autocrlf=false"] + list(argv),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(argv)}: {out.stderr.strip()}")
    return out.stdout.strip()


def git_repo(tmp, name="repo"):
    """Repositório git temporário com um commit inicial vazio; retorna o caminho."""
    repo = os.path.join(tmp, name)
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "commit", "-q", "--allow-empty", "-m", "chore: init")
    return repo


def commit_all(repo, message):
    """Adiciona tudo e commita (vazio permitido); retorna o SHA completo."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def gate_rec(level="build", exit=0, tests_total=10, allow_decrease=None, task=None, **extra):
    """Uma linha do gate-log.jsonl no schema do run_gate.py."""
    rec = {
        "ts": "2026-09-30T12:00:00Z", "feature": "NN-1", "level": level, "command": "yarn test", "exit": exit,
        "tests_total": tests_total, "tests_passed": tests_total, "tests_failed": 0, "tests_skipped": 0,
        "runner": "jest", "duration_s": 1.5, "task": task, "allow_decrease": allow_decrease,
    }
    rec.update(extra)
    return json.dumps(rec) + "\n"


class GitEnv(unittest.TestCase):
    """Base dos testes que criam repositórios: git hermético (sem config global/sistema, sem datas herdadas)."""

    GIT_ENV = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_COMMITTER_DATE", "GIT_AUTHOR_DATE")

    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in self.GIT_ENV}
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["GIT_CONFIG_GLOBAL"] = os.path.join(self.tmp.name, "gitconfig-inexistente")
        os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
        os.environ.pop("GIT_COMMITTER_DATE", None)
        os.environ.pop("GIT_AUTHOR_DATE", None)

    def tearDown(self):
        self.tmp.cleanup()
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


TASKS_OK = """# Feature Tasks

## Protocolo de Execução (OBRIGATÓRIO -- não pule)

Use a skill jarvis-dev.

---

**Spec**: inline - exportar pedidos em CSV
**Plan**: N/A - Plan pulado com confirmação do usuário: escopo pequeno
**Status**: Approved
**Aprovado por**: usuario
**Data**: 2026-09-27
**Modo de avanço**: confirmado
**Idioma**: pt-BR

## Test Coverage Matrix

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Service | unit | todos os branches | src/**/*.spec.ts | yarn test |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | unit | yarn test |
| Full | e2e | yarn test:all |
| Build | fase | yarn build && yarn test:all |

## Execution Plan

### Phase 1: Fundação

```
T1 → T2
```

### Phase 2: Integração

```
T3
```

## Task Breakdown

### T1: Criar a interface

**What**: interface
**Where**: `src/a.ts`
**Depends on**: None
**Requirement**: inline

**Done when**:

- [x] feito

**Tests**: unit
**Gate**: quick

### T2: Criar o serviço

**What**: serviço
**Where**: `src/b.ts`
**Depends on**: T1
**Requirement**: inline

**Done when**:

- [x] feito

**Tests**: unit
**Gate**: quick

### T3: Integrar

**What**: integra
**Where**: `src/c.ts`
**Depends on**: T2
**Requirement**: inline

**Done when**:

- [x] feito

**Tests**: unit
**Gate**: full
"""

VALIDATION_OK = """# Feature Validation

**Data**: 2026-09-27
**Spec**: spec.md
**Intervalo do diff**: abc123..def456
**Verifier**: sub-agente independente
**Veredito**: PASS

## Critérios de aceite ancorados na spec

| Critério | Resultado | Evidência | Result |
| -------- | --------- | --------- | ------ |
| WHEN X THEN Y | 201 | tests/test_a.py:12 - assert r.status == 201 | PASS |

## Discrimination Sensor

| Mutação | File:line | Descrição | Morto? |
| ------- | --------- | --------- | ------ |
| 1 | src/a.py:42 | condição invertida | Morto |

**Result**: 1/1 mortos

## Gate Check

- **Result**: 10 passaram, 0 falharam

## Resumo

Tudo verificado.
"""


class TestValidateState(unittest.TestCase):
    def feature(self, tmp, tasks=None, validation=None):
        fdir = os.path.join(tmp, "NN-1")
        write(os.path.join(fdir, "tasks.md"), tasks if tasks is not None else "### T1: x\n\n- [x] ok\n")
        if validation is not None:
            write(os.path.join(fdir, "validation.md"), validation)
        return fdir

    def run_main(self, fdir, root="."):
        return validate_state.main([fdir, "--root", root])

    def test_pass_consistente_aprova(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK)
            self.assertEqual(self.run_main(fdir, root=tmp), 0)

    def test_relatorio_com_gap_reprova_mesmo_com_pass(self):
        # Furo B1: PASS na linha do sensor + ❌/GAP nos ACs passava no gate antigo.
        bad = VALIDATION_OK.replace(
            "| WHEN X THEN Y | 201 | tests/test_a.py:12 - assert r.status == 201 | PASS |",
            "| WHEN X THEN Y | 201 | - | ❌ GAP |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=bad)
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_veredito_fail_reprova(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK.replace("**Veredito**: PASS", "**Veredito**: FAIL"))
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_sem_linha_canonica_reprova(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK.replace("**Veredito**: PASS\n", ""))
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_veredito_placeholder_reprova(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK.replace("**Veredito**: PASS", "**Veredito**: [PASS | FAIL]"))
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_endereco_ip_nao_e_evidencia(self):
        # Furo B2: 127.0.0.1:8765 passava como evidência arquivo:linha.
        self.assertEqual(validate_state._evidence_paths("veja 127.0.0.1:8765"), [])
        self.assertEqual(validate_state._evidence_paths("path/to/test.ts:42"), [])  # exemplo do template
        self.assertEqual(validate_state._evidence_paths("src/app/main.py:42"), ["src/app/main.py"])

    def test_sem_evidencia_reprova(self):
        no_ev = VALIDATION_OK.replace("tests/test_a.py:12 - assert r.status == 201", "127.0.0.1:8765")
        no_ev = no_ev.replace("| 1 | src/a.py:42 | condição invertida | Morto |", "| 1 | (rascunho) | condição invertida | Morto |")
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=no_ev)
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_mutante_sobrevivente_reprova(self):
        bad = VALIDATION_OK.replace("| 1 | src/a.py:42 | condição invertida | Morto |",
                                    "| 1 | src/a.py:42 | condição invertida | Sobreviveu |")
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=bad)
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_gate_com_falhas_reprova(self):
        bad = VALIDATION_OK.replace("10 passaram, 0 falharam", "8 passaram, 2 falharam")
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=bad)
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_tasks_com_caixa_desmarcada_reprova(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, tasks="### T1: x\n\n- [ ] pendente\n", validation=VALIDATION_OK)
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_diretorio_como_argumento_nao_quebra(self):
        # Furo: os.path.isdir(None) lançava TypeError.
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK)
            rc = validate_state.main([fdir, "--root", tmp])
            self.assertIn(rc, (0, 1))

    def test_nada_verificado_sai_com_1(self):
        # Furo B14: gate vazio saía com 0.
        with tempfile.TemporaryDirectory() as tmp:
            rc = validate_state.main(["--base", tmp, "--project", "proj", "--root", tmp])
            self.assertEqual(rc, 1)

    def test_intervalo_ausente_reprova(self):
        bad = VALIDATION_OK.replace("**Intervalo do diff**: abc123..def456", "**Intervalo do diff**: [intervalo]")
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=bad)
            self.assertEqual(self.run_main(fdir, root=tmp), 1)

    def test_fora_do_git_pula_cruzamento_e_avisa_gate_log(self):
        # A7/A4: sem git o cruzamento tarefa <-> commit é pulado com WARN; gate-log ausente é só WARN.
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK)
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
        self.assertEqual(rc, 0, out)
        self.assertIn("task <-> commit cross-check", out)
        self.assertIn("WARN  NN-1: gate-log.jsonl missing - gates not recorded by run_gate.py", out)
        self.assertNotIn("ERROR", out)

    def test_sinal_sem_licao_avisa(self):
        # A1: ⚠️ no relatório exige lição para a feature em <artefatos>/lessons.json (pai de Plan/) - só WARN.
        sig = VALIDATION_OK.replace(
            "| WHEN X THEN Y | 201 | tests/test_a.py:12 - assert r.status == 201 | PASS |",
            "| WHEN X THEN Y | 201 | tests/test_a.py:12 - assert r.status == 201 | PASS |\n"
            "| WHEN C THEN D | não definido | - | ⚠️ Lacuna de precisão da spec |",
        )
        hint = "validation.md has a signal but no lesson recorded for NN-1 (run lessons.py add)"
        with tempfile.TemporaryDirectory() as tmp:
            fdir = os.path.join(tmp, "art", "Plan", "NN-1")
            write(os.path.join(fdir, "tasks.md"), "### T1: x\n\n- [x] ok\n")
            write(os.path.join(fdir, "validation.md"), sig)
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertEqual(rc, 0, out)
            self.assertIn(hint, out)
            self.assertIn("lessons.json missing", out)
            store = os.path.join(tmp, "art", "lessons.json")
            write(store, json.dumps({"lessons": [{"id": "L-001", "features": ["NN-2", "NN-10"]}]}))
            _, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertIn(hint, out)  # NN-10 não é NN-1
            write(store, json.dumps({"lessons": [{"id": "L-001", "features": ["NN-2", "nn-1"]}]}))
            _, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertNotIn("no lesson recorded", out)
            # Sem sinal, nada é exigido (nem com lessons.json ausente).
            os.remove(store)
            write(os.path.join(fdir, "validation.md"), VALIDATION_OK)
            _, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertNotIn("lesson", out)

    def test_gate_log_ultimo_falhou_reprova(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK)
            write(os.path.join(fdir, "gate-log.jsonl"), gate_rec(exit=0) + gate_rec(exit=1))
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
        self.assertEqual(rc, 1)
        self.assertIn("last recorded gate failed", out)

    def test_gate_log_nivel_nao_build_avisa(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK)
            write(os.path.join(fdir, "gate-log.jsonl"), gate_rec(level="build") + gate_rec(level="quick", tests_total=3))
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
        self.assertEqual(rc, 0, out)
        self.assertIn("last recorded gate is 'quick', not 'build'", out)
        self.assertNotIn("test count dropped", out)  # quick não é comparado com build

    def test_gate_log_contagem_caiu_reprova_salvo_allow_decrease(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK)
            log = os.path.join(fdir, "gate-log.jsonl")
            write(log, gate_rec(tests_total=42) + gate_rec(level="quick", tests_total=5) + gate_rec(tests_total=40))
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertEqual(rc, 1)
            self.assertIn("test count dropped (42 → 40)", out)
            write(log, gate_rec(tests_total=42) + gate_rec(tests_total=40, allow_decrease="teste duplicado removido"))
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertEqual(rc, 0, out)
            # O allow_decrease zera a base (como o previous_max do run_gate.py): 40 vira o novo piso, não 42.
            write(log, gate_rec(tests_total=42) + gate_rec(tests_total=40, allow_decrease="motivo") + gate_rec(tests_total=40))
            self.assertEqual(run_capture(validate_state.main, [fdir, "--root", tmp])[0], 0)
            write(log, gate_rec(tests_total=42) + gate_rec(tests_total=40, allow_decrease="motivo") + gate_rec(tests_total=39))
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertEqual(rc, 1)
            self.assertIn("test count dropped (40 → 39)", out)
            write(log, gate_rec(tests_total=42) + gate_rec(tests_total=None) + "\nnão é json\n")
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertEqual(rc, 0, out)  # null não compara; linha ilegível só avisa
            self.assertIn("unreadable line(s)", out)
            write(log, "\n")
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertIn("empty", out)

    def test_gate_log_skipped_rose_or_test_of_the_base_lost_fails_unless_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            fdir = self.feature(tmp, validation=VALIDATION_OK)
            log = os.path.join(fdir, "gate-log.jsonl")
            # same total, one more skipped
            write(log, gate_rec(tests_skipped=1) + gate_rec(exit=1, tests_skipped=0) + gate_rec(tests_skipped=2))
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertEqual(rc, 1)
            self.assertIn("skipped tests rose (1 → 2)", out)  # the failed run does not lower the baseline
            self.assertNotIn("test count dropped", out)
            write(log, gate_rec(tests_skipped=1) + gate_rec(tests_skipped=2, allow_decrease="reason"))
            self.assertEqual(run_capture(validate_state.main, [fdir, "--root", tmp])[0], 0)
            write(log, gate_rec(tests_skipped=1) + gate_rec(tests_skipped=2, allow_decrease="reason") + gate_rec(tests_skipped=2))
            self.assertEqual(run_capture(validate_state.main, [fdir, "--root", tmp])[0], 0)
            write(log, gate_rec(level="quick", tests_skipped=0) + gate_rec(tests_skipped=0, scoped=True) + gate_rec(tests_skipped=3))
            self.assertEqual(run_capture(validate_state.main, [fdir, "--root", tmp])[0], 0)  # other level and slice: no baseline
            # names against the base of the branch
            lost = {"tests_gone": ["tests/a.py::test_one"], "tests_skipped_new": ["tests/a.py::test_two"]}
            write(log, gate_rec(result="FAIL", **lost))
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertEqual(rc, 1)
            self.assertIn("2 test(s) that existed at the base of the branch are gone or skipped in the 'build' gate "
                          "(tests/a.py::test_one, tests/a.py::test_two)", out)
            write(log, gate_rec(allow_decrease="the task replaces it", tests_ack=sum(lost.values(), []), **lost))
            self.assertEqual(run_capture(validate_state.main, [fdir, "--root", tmp])[0], 0)
            write(log, gate_rec(result="FAIL", **lost) + gate_rec(tests_gone=None, tests_skipped_new=None))
            self.assertEqual(run_capture(validate_state.main, [fdir, "--root", tmp])[0], 0)  # restored: the last gate decides
            write(log, "\n")
            rc, out = run_capture(validate_state.main, [fdir, "--root", tmp])
            self.assertEqual(rc, 0, out)
            self.assertIn("gate-log.jsonl empty", out)


TEST_FILE_OK = "\n".join(["# teste"] + [f"linha {i}" for i in range(2, 12)] + ["    assert r.status == 201", "fim"]) + "\n"


class TestValidateStateGit(GitEnv):
    """Checks que exigem repositório: conteúdo da evidência (A3), árvore limpa (A6), tarefa <-> commit (A7)."""

    def git_feature(self, tasks=None, validation=None, test_file=TEST_FILE_OK, task_commits=("T1",), name="repo"):
        """Repositório <tmp>/<name> com tests/test_a.py + src/a.py commitados (um commit por tarefa, sem citar
        a tarefa na mensagem) e artefatos FORA dele em <tmp>/art-<name>/Plan/NN-1 (intervalo do diff = init..HEAD).
        No tasks.md, '{T<N>}' vira o hash do commit daquela tarefa."""
        repo = git_repo(self.tmp.name, name)
        init = git(repo, "rev-parse", "HEAD")
        write(os.path.join(repo, "tests", "test_a.py"), test_file)
        write(os.path.join(repo, "src", "a.py"), "x = 1\n")
        self.shas = {tid: commit_all(repo, f"feat(a): parte {i}\n\nRefs: NN-1") for i, tid in enumerate(task_commits, 1)}
        content = tasks if tasks is not None else "### T1: x\n\n**Hash**: {T1}\n\n- [x] ok\n"
        for tid, sha in self.shas.items():
            content = content.replace("{" + tid + "}", sha[:7])
        fdir = os.path.join(self.tmp.name, f"art-{name}", "Plan", "NN-1")
        write(os.path.join(fdir, "tasks.md"), content)
        v = (validation if validation is not None else VALIDATION_OK).replace("abc123..def456", f"{init}..HEAD")
        write(os.path.join(fdir, "validation.md"), v)
        return repo, fdir

    def run_state(self, fdir, repo, *extra):
        return run_capture(validate_state.main, [fdir, "--root", repo, *extra])

    def test_pass_completo_com_git_aprova(self):
        repo, fdir = self.git_feature()
        write(os.path.join(fdir, "gate-log.jsonl"), gate_rec(level="build", exit=0, tests_total=10))
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ERROR", out)
        self.assertNotIn("gate-log.jsonl missing", out)
        self.assertNotIn("task <-> commit cross-check", out)

    def test_evidencia_sem_assercao_reprova(self):
        # A3: a linha 12 existe, mas nada em 10..14 parece asserção.
        plain = "\n".join(f"linha {i}" for i in range(1, 21)) + "\n"
        repo, fdir = self.git_feature(test_file=plain)
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 1)
        self.assertIn("evidence tests/test_a.py:12 contains no assertion", out)

    def test_evidencia_linha_inexistente_reprova(self):
        repo, fdir = self.git_feature(test_file="# curto\n")
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 1)
        self.assertIn("evidence tests/test_a.py:12 cites a line that does not exist", out)

    def test_evidencia_expressao_citada_conta_como_assercao(self):
        # A3: sem token de asserção na janela, mas a expressão citada entre crases está na linha (ex.: helper próprio).
        body = "\n".join(f"linha {i}" for i in range(1, 12)) + "\n    ok = resultado == 201\nlinha 13\n"
        v = VALIDATION_OK.replace("tests/test_a.py:12 - assert r.status == 201", "`tests/test_a.py:12` - `resultado == 201`")
        repo, fdir = self.git_feature(test_file=body, validation=v)
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 0, out)
        # Janela N-2..N+2: a asserção duas linhas abaixo da citada também conta.
        v2 = VALIDATION_OK.replace("tests/test_a.py:12 - assert r.status == 201", "tests/test_a.py:10 - preparação")
        repo2, fdir2 = self.git_feature(validation=v2, name="repo2")
        self.assertEqual(self.run_state(fdir2, repo2)[0], 0)

    def test_citacoes_do_sensor_nao_exigem_assercao(self):
        # O File:line do Discrimination Sensor aponta para o código mutado: só a existência é verificada.
        self.assertEqual(validate_state._evidence_cites(VALIDATION_OK), [("tests/test_a.py", 12, "assert r.status == 201")])
        tmpl = "| WHEN X THEN Y | 1 | `tests/x.spec.ts:42` - `expect(a).toBe(b)` | ✅ PASS |\nveja src/z.ts:3 fora de tabela\n"
        self.assertEqual(validate_state._evidence_cites(tmpl), [("tests/x.spec.ts", 42, "expect(a).toBe(b)")])
        self.assertEqual(validate_state._evidence_paths(tmpl), ["tests/x.spec.ts", "src/z.ts"])

    def test_arvore_suja_reprova_e_allow_dirty_rebaixa(self):
        repo, fdir = self.git_feature()
        write(os.path.join(repo, "mutante.tmp"), "mutação do sensor não revertida\n")
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 1)
        self.assertIn("ERROR dirty tree", out)
        self.assertIn("mutante.tmp", out)
        rc, out = self.run_state(fdir, repo, "--allow-dirty")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  dirty tree", out)

    def test_tarefa_sem_hash_reprova(self):
        repo, fdir = self.git_feature(tasks="### T1: a\n\n**Hash**: {T1}\n\n- [x] ok\n\n### T2: b\n\n- [x] ok\n", task_commits=("T1",))
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 1)
        self.assertIn("task T2 without the commit '**Hash**' in tasks.md", out)
        self.assertNotIn("task T1 without", out)

    def test_commit_sem_registro_avisa(self):
        repo, fdir = self.git_feature(task_commits=("T1", "T9"))
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"WARN  NN-1: commit {self.shas['T9'][:9]} of the range is not recorded in any task", out)

    def test_mensagem_que_cita_tarefa_avisa(self):
        repo, fdir = self.git_feature()
        sha = commit_all(repo, "fix(a): ajuste\n\nTask: T2")
        tasks = os.path.join(fdir, "tasks.md")
        write(tasks, open(tasks, encoding="utf-8").read() + f"\n### T2: y\n\n**Hash**: {sha[:7]}\n\n- [x] ok\n")
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"message of commit {sha[:9]}: footer 'Task:'", out)

    def test_commit_fora_do_intervalo_nao_conta(self):
        # O commit da T1 é anterior ao início do intervalo (a..b exclui 'a' e o que vem antes).
        repo, fdir = self.git_feature()
        head = git(repo, "rev-parse", "HEAD")
        commit_all(repo, "chore: nada\n")
        v = VALIDATION_OK.replace("abc123..def456", f"{head}..HEAD")
        write(os.path.join(fdir, "validation.md"), v)
        rc, out = self.run_state(fdir, repo)
        self.assertEqual(rc, 1)
        self.assertIn(f"the '**Hash**' {self.shas['T1'][:7]} of task T1 is not a commit of the range", out)


VALIDACAO_OK = """---
criado_em: 2026-11-08
atualizado_em: 2026-11-08
---

# Validação final de Exportar pedidos

**Veredito**: APROVADO
**Intervalo do diff**: `{init}..HEAD`
**Rodadas**: 2/5
**Verifier reexecutado**: sim - PASS

## Pedido e fontes

- **Pedido do usuário:** exportar os pedidos em CSV

## Validação de negócio

| ID | Item pedido | Origem | Status | Implementação | Teste |
| -- | ----------- | ------ | ------ | ------------- | ----- |
| N-01 | Exportar pedidos em CSV | card | ✅ Atendido | `src/a.py:1` | `tests/test_a.py:12` - `assert r.status == 201` |
| N-02 | Exportar em PDF | card | ➖ Fora do escopo acordado | spec › Out of Scope | - |

### Entregue sem ter sido pedido

Nenhum.

## Code review

### Rodada 1

**Apontamentos**: Alto 1 · Médio 0 · Baixo 1

| ID | Nível | Local | Princípio | Resolução | Commit |
| -- | ----- | ----- | --------- | --------- | ------ |
| R1-01 | Alto | `src/a.py:1` | Bug | Corrigido | `{fix}` |
| R1-02 | Baixo | `src/a.py:1` | KISS | Descartado - o nome segue o padrão do módulo | - |

### Rodada 2

**Apontamentos**: Alto 0 · Médio 0 · Baixo 0

Nenhum apontamento.

## Correções

| Commit | Origem | O que mudou | Gate |
| ------ | ------ | ----------- | ---- |
| `{fix}` | R1-01 | trata lista vazia | quick exit 0 |

## Resumo

Tudo o que foi pedido está entregue; uma correção na rodada 1.
"""


class TestValidateValidation(GitEnv):
    """Gate da etapa Validation (final-validation.md): negócio, rodadas do code review, correções e encadeamento."""

    git_feature = TestValidateStateGit.git_feature

    def validation_feature(self, report=None, name="repo"):
        repo, fdir = self.git_feature(name=name)
        self.init = git(repo, "rev-list", "--max-parents=0", "HEAD")
        write(os.path.join(repo, "src", "a.py"), "x = 2\n")
        self.fix = commit_all(repo, "fix(a): trata lista vazia\n\nRefs: NN-1")
        content = (report if report is not None else VALIDACAO_OK).replace("{init}", self.init).replace("{fix}", self.fix[:7])
        write(os.path.join(fdir, "final-validation.md"), content)
        write(os.path.join(fdir, "gate-log.jsonl"), gate_rec(level="build", exit=0, tests_total=10))
        return repo, fdir

    def run_val(self, fdir, repo, *extra):
        return run_capture(validate_validation.main, [fdir, "--root", repo, *extra])

    def test_aprovado_completo_passa_e_correcao_conta_como_registrada(self):
        repo, fdir = self.validation_feature()
        rc, out = self.run_val(fdir, repo)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("is not recorded in any task", out)  # o commit de correção está nas Correções
        self.assertEqual(validate_tasks.correction_hashes(fdir), [self.fix[:7]])

    def test_relatorio_ausente_reprova(self):
        repo, fdir = self.git_feature()
        rc, out = self.run_val(fdir, repo)
        self.assertEqual(rc, 1)
        self.assertIn("final-validation.md missing", out)

    def test_reprovado_reprova(self):
        repo, fdir = self.validation_feature(VALIDACAO_OK.replace("**Veredito**: APROVADO", "**Veredito**: REPROVADO"))
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 1)
        self.assertIn("verdict REJECTED / REPROVADO", out)

    def test_ultima_rodada_com_medio_reprova(self):
        bad = VALIDACAO_OK.replace("**Apontamentos**: Alto 0 · Médio 0 · Baixo 0", "**Apontamentos**: Alto 0 · Médio 1 · Baixo 0")
        repo, fdir = self.validation_feature(bad)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 1)
        self.assertIn("the last round (Round / Rodada 2) has High / Alto 0 · Medium / Médio 1", out)

    def test_mais_de_cinco_rodadas_reprova(self):
        extra = "\n".join(f"### Rodada {n}\n\n**Apontamentos**: Alto 0 · Médio 0 · Baixo 0\n" for n in (3, 4, 5, 6))
        bad = VALIDACAO_OK.replace("## Correções", extra + "\n## Correções")
        repo, fdir = self.validation_feature(bad)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 1)
        self.assertIn("6 code review rounds - the maximum is 5", out)
        # Escalada depois da rodada 5: a decisão do usuário registrada rebaixa para aviso.
        ok = bad.replace("**Verifier reexecutado**: sim - PASS", "**Verifier reexecutado**: sim - PASS\n**Decisão do usuário**: sexta rodada autorizada pelo usuário em 2026-11-08")
        repo2, fdir2 = self.validation_feature(ok, name="repo2")
        rc, out = self.run_val(fdir2, repo2, "--no-chain")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  NN-1: 6 code review rounds", out)

    def test_item_de_negocio_parcial_ou_sem_evidencia_reprova(self):
        bad = VALIDACAO_OK.replace("| ✅ Atendido | `src/a.py:1` | `tests/test_a.py:12` - `assert r.status == 201` |", "| ⚠️ Parcial | - | - |")
        repo, fdir = self.validation_feature(bad)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 1)
        self.assertIn("business item N-01 ⚠️ Partial / Parcial", out)
        bad2 = VALIDACAO_OK.replace("| ✅ Atendido | `src/a.py:1` | `tests/test_a.py:12` - `assert r.status == 201` |", "| ✅ Atendido | - | - |")
        repo2, fdir2 = self.validation_feature(bad2, name="repo2")
        rc, out = self.run_val(fdir2, repo2, "--no-chain")
        self.assertEqual(rc, 1)
        self.assertIn("item N-01 Met / Atendido without file:line evidence", out)

    def test_alto_descartado_exige_aprovacao_do_usuario(self):
        bad = VALIDACAO_OK.replace("| R1-01 | Alto | `src/a.py:1` | Bug | Corrigido | `{fix}` |", "| R1-01 | Alto | `src/a.py:1` | Bug | Descartado - falso positivo | - |")
        repo, fdir = self.validation_feature(bad)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 1)
        self.assertIn("High / Alto finding R1-01 discarded without 'approved by the user / aprovado pelo usuário'", out)
        ok = bad.replace("Descartado - falso positivo", "Descartado - falso positivo, aprovado pelo usuário")
        repo2, fdir2 = self.validation_feature(ok, name="repo2")
        self.assertEqual(self.run_val(fdir2, repo2, "--no-chain")[0], 0)

    def test_commit_fora_do_intervalo_e_apontamento_em_aberto_reprovam(self):
        bad = VALIDACAO_OK.replace("| R1-02 | Baixo | `src/a.py:1` | KISS | Descartado - o nome segue o padrão do módulo | - |",
                                   "| R1-02 | Baixo | `src/a.py:1` | KISS | Em aberto | - |")
        bad = bad.replace("| `{fix}` | R1-01 |", "| `deadbee` | R1-01 |")
        repo, fdir = self.validation_feature(bad)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 1)
        self.assertIn("finding R1-02 without a resolution", out)
        self.assertIn("the commit deadbee cited in the report is not a commit of the range", out)

    def test_encadeia_validate_state(self):
        repo, fdir = self.validation_feature()
        write(os.path.join(fdir, "validation.md"), VALIDATION_OK.replace("**Veredito**: PASS", "**Veredito**: FAIL"))
        rc, out = self.run_val(fdir, repo)
        self.assertEqual(rc, 1)
        self.assertIn("the completion gate (validate_state) failed", out)

    def test_delivery_encadeia_a_validation(self):
        import validate_resume
        repo, fdir = self.git_feature()  # Verifier PASS, mas sem final-validation.md
        resume_dir = os.path.join(os.path.dirname(os.path.dirname(fdir)), "Resume", "NN-1")
        os.makedirs(resume_dir)
        rc, out = run_capture(validate_resume.main, [resume_dir, "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn("final-validation.md missing", out)
        self.assertIn("the Validation gate (validate_validation, which chains validate_state) failed", out)
        # "Nenhum" na Entrega dispensa os documentos, não a Validation.
        rc, out = run_capture(validate_resume.main, [resume_dir, "--root", repo, "--docs", "nenhum"])
        self.assertEqual(rc, 1)
        self.assertIn("the Validation gate", out)

    def test_delivery_sem_documentos_passa_com_a_validation_aprovada(self):
        import validate_resume
        repo, fdir = self.validation_feature()
        resume_dir = os.path.join(os.path.dirname(os.path.dirname(fdir)), "Resume", "NN-1")
        os.makedirs(resume_dir)
        rc, out = run_capture(validate_resume.main, [resume_dir, "--root", repo, "--docs", "none"])
        self.assertEqual(rc, 0, out)
        self.assertIn("none - Entrega closed without documents", out)
        rc, out = run_capture(validate_resume.main, [resume_dir, "--root", repo])  # sem --docs: os dois são exigidos
        self.assertEqual(rc, 1)
        self.assertIn("pull-request.md: missing", out)
        self.assertNotIn("qa-tests.md", out)  # left the stage: only validated when named
        self.assertIn("decisions.md: missing", out)

    def test_push_so_com_a_validation_aprovada(self):
        import push_feature
        repo, fdir = self.git_feature()  # Verifier PASS, mas sem final-validation.md
        rc, out = run_capture(push_feature.main, [fdir, "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn("result=BLOCKED motivo=validation", out)
        repo2, fdir2 = self.validation_feature(name="repo2")  # Validation aprovada, repositório sem remoto
        rc, out = run_capture(push_feature.main, [fdir2, "--root", repo2])
        self.assertEqual(rc, 0, out)
        self.assertIn("result=NO_REMOTE", out)


class TestValidateTasksCommits(GitEnv):
    """--commits: reconciliação tarefa <-> commit para a retomada."""

    TASKS = TASKS_OK.replace("**Data**: 2026-09-27", "**Data**: 2020-01-01")

    def tasks_file(self, content=None):
        path = os.path.join(self.tmp.name, "art", "Plan", "NN-1", "tasks.md")
        write(path, content if content is not None else self.TASKS)
        return path

    def test_parse_task_boxes(self):
        self.assertEqual(validate_tasks.parse_task_boxes(TASKS_OK.splitlines()), {"T1": [1, 0], "T2": [1, 0], "T3": [1, 0]})
        partial = TASKS_OK.replace("**Depends on**: T2\n**Requirement**: inline\n\n**Done when**:\n\n- [x] feito",
                                   "**Depends on**: T2\n**Requirement**: inline\n\n**Done when**:\n\n- [x] feito\n- [ ] falta")
        self.assertEqual(validate_tasks.parse_task_boxes(partial.splitlines())["T3"], [1, 1])

    def with_hashes(self, shas, content=None):
        """tasks.md com o '**Hash**' de cada tarefa de `shas` logo depois do seu cabeçalho."""
        text = content if content is not None else self.TASKS
        for tid, sha in shas.items():
            head = next(ln for ln in text.splitlines() if ln.startswith(f"### {tid}:"))
            text = text.replace(head, f"{head}\n\n**Hash**: {sha}", 1)
        return text

    def commit_files(self, repo, files, message):
        for f in files:
            write(os.path.join(repo, f), f"// {message}\n")
        return commit_all(repo, message)[:7]

    def test_parse_tasks_le_o_hash(self):
        tasks = validate_tasks.parse_tasks(self.with_hashes({"T2": "abc1234"}).splitlines())
        self.assertEqual(tasks["T2"]["hash"], "abc1234")
        self.assertIsNone(tasks["T1"]["hash"])

    def test_commits_alinhados_sai_com_0(self):
        repo = git_repo(self.tmp.name)
        shas = {tid: self.commit_files(repo, [f], f"feat(x): parte {i}") for i, (tid, f) in
                enumerate([("T1", "src/a.ts"), ("T2", "src/b.ts"), ("T3", "src/c.ts")], 1)}
        rc, out = run_capture(validate_tasks.main, [self.tasks_file(self.with_hashes(shas)), "--commits", "--root", repo])
        self.assertEqual(rc, 0, out)
        for tid, sha in shas.items():
            self.assertRegex(out, rf"\| {tid}\s+\| yes\s+\| {sha}\s+\| yes")
        self.assertIn("since 2020-01-01", out)
        self.assertNotIn("chained gate", out)

    def test_commits_tarefa_concluida_sem_hash_sai_com_1(self):
        repo = git_repo(self.tmp.name)
        shas = {tid: self.commit_files(repo, [f], f"feat(x): parte {tid}") for tid, f in [("T1", "src/a.ts"), ("T2", "src/b.ts")]}
        rc, out = run_capture(validate_tasks.main, [self.tasks_file(self.with_hashes(shas)), "--commits", "--root", repo])
        self.assertEqual(rc, 1)
        self.assertRegex(out, r"\| T3\s+\| yes\s+\| -")
        self.assertIn("1 done task(s) without **Hash** (T3)", out)

    def test_commits_commit_sem_registro_aponta_a_tarefa_provavel(self):
        # Sessão interrompida entre o commit e a anotação: o commit tocou o Where da T3, que ainda não tem hash.
        repo = git_repo(self.tmp.name)
        shas = {tid: self.commit_files(repo, [f], f"feat(x): parte {tid}") for tid, f in [("T1", "src/a.ts"), ("T2", "src/b.ts")]}
        orphan = self.commit_files(repo, ["src/c.ts"], "feat(x): integra")
        self.commit_files(repo, ["docs/outro.md"], "docs: outro assunto")
        pending = self.TASKS.replace("**Depends on**: T2\n**Requirement**: inline\n\n**Done when**:\n\n- [x] feito",
                                     "**Depends on**: T2\n**Requirement**: inline\n\n**Done when**:\n\n- [ ] feito")
        rc, out = run_capture(validate_tasks.main, [self.tasks_file(self.with_hashes(shas, pending)), "--commits", "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn(f"{orphan} feat(x): integra -> likely T3", out)
        self.assertIn("2 commit(s) in the period unrelated to the Where", out)  # chore: init + docs
        self.assertIn("1 commit(s) without a recorded task", out)

    def test_commits_hash_de_tarefa_nao_concluida_sai_com_1(self):
        repo = git_repo(self.tmp.name)
        shas = {tid: self.commit_files(repo, [f], f"feat(x): parte {tid}") for tid, f in
                [("T1", "src/a.ts"), ("T2", "src/b.ts"), ("T3", "src/c.ts")]}
        pending = self.TASKS.replace("**Depends on**: T2\n**Requirement**: inline\n\n**Done when**:\n\n- [x] feito",
                                     "**Depends on**: T2\n**Requirement**: inline\n\n**Done when**:\n\n- [ ] feito")
        rc, out = run_capture(validate_tasks.main, [self.tasks_file(self.with_hashes(shas, pending)), "--commits", "--root", repo])
        self.assertEqual(rc, 1)
        self.assertRegex(out, r"\| T3\s+\| no \(1 open box\(es\)\)")
        self.assertIn("1 task(s) with a hash and open boxes (T3)", out)

    def test_commits_hash_fora_do_head_sai_com_1(self):
        repo = git_repo(self.tmp.name)
        shas = {tid: self.commit_files(repo, [f], f"feat(x): parte {tid}") for tid, f in [("T1", "src/a.ts"), ("T2", "src/b.ts")]}
        shas["T3"] = "deadbee"
        rc, out = run_capture(validate_tasks.main, [self.tasks_file(self.with_hashes(shas)), "--commits", "--root", repo])
        self.assertEqual(rc, 1)
        self.assertRegex(out, r"\| T3\s+\| yes\s+\| deadbee\s+\| NO")
        self.assertIn("1 hash(es) outside HEAD (T3)", out)

    def test_commits_data_do_cabecalho_filtra_commits_antigos(self):
        # Commit de uma feature anterior (antes do **Data** de aprovação) não vira candidato a commit da T1.
        repo = git_repo(self.tmp.name)
        os.environ["GIT_COMMITTER_DATE"] = "2019-06-01T00:00:00"
        self.commit_files(repo, ["src/a.ts"], "feat(x): antigo")
        os.environ.pop("GIT_COMMITTER_DATE")
        shas = {tid: self.commit_files(repo, [f], f"feat(x): parte {tid}") for tid, f in [("T2", "src/b.ts"), ("T3", "src/c.ts")]}
        pending = self.TASKS.replace("**Where**: `src/a.ts`\n", "**Where**: `src/a.ts`\n", 1)
        pending = pending.replace("- [x] feito", "- [ ] feito", 1)
        rc, out = run_capture(validate_tasks.main, [self.tasks_file(self.with_hashes(shas, pending)), "--commits", "--root", repo])
        self.assertEqual(rc, 0, out)
        self.assertNotIn("likely T1", out)
        # Sem data no cabeçalho, todo o histórico (até 500) conta.
        rc, out = run_capture(validate_tasks.main, [self.tasks_file(self.with_hashes(shas, pending.replace("**Data**: 2020-01-01", "**Data**: hoje"))), "--commits", "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn("likely T1", out)

    def test_commits_fora_de_git_sai_com_2(self):
        self.assertEqual(validate_tasks.main([self.tasks_file(), "--commits", "--root", self.tmp.name]), 2)


class TestValidateTasks(unittest.TestCase):
    def run_check(self, content):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, content)
            return validate_tasks.check(path)

    def test_fixture_valida_passa(self):
        errors, _ = self.run_check(TASKS_OK)
        self.assertEqual(errors, [], f"erros inesperados: {errors}")

    def test_fase_correta_por_tarefa(self):
        # Furo B3: toda tarefa recebia a última fase.
        lines = TASKS_OK.splitlines()
        membership = validate_tasks.parse_phase_membership(lines)
        self.assertEqual(membership, {"T1": 1, "T2": 1, "T3": 2})

    def test_dependencia_para_fase_posterior_reprova(self):
        bad = TASKS_OK.replace("**What**: interface\n**Where**: `src/a.ts`\n**Depends on**: None",
                               "**What**: interface\n**Where**: `src/a.ts`\n**Depends on**: T3")
        errors, _ = self.run_check(bad)
        self.assertTrue(any("phase" in e and "T3" in e for e in errors), errors)

    def test_matrix_placeholder_reprova(self):
        bad = TASKS_OK.replace("| Service | unit | todos os branches | src/**/*.spec.ts | yarn test |",
                               "| [camada] | [tipo] | [meta] | [glob] | [comando] |")
        errors, _ = self.run_check(bad)
        self.assertTrue(any("Test Coverage Matrix" in e for e in errors), errors)

    def test_gate_command_placeholder_reprova(self):
        bad = TASKS_OK.replace("| Build | fase | yarn build && yarn test:all |",
                               "| Build | fase | [build + lint + todos os testes] |")
        errors, _ = self.run_check(bad)
        self.assertTrue(any("Build" in e and "placeholder" in e for e in errors), errors)

    def test_cycle_header_missing_warns_and_another_value_fails(self):
        errors, warnings = self.run_check(TASKS_OK)
        missing = any("`**Cycle**: tdd` missing" in w for w in warnings)
        for label in ("Cycle", "Ciclo"):
            with_cycle = TASKS_OK.replace("**Status**:", f"**{label}**: tdd\n**Status**:", 1)
            e2, w2 = self.run_check(with_cycle)
            self.assertEqual(e2, errors)
            self.assertFalse(any("Cycle" in w for w in w2), w2)
        e3, _ = self.run_check(TASKS_OK.replace("**Status**:", "**Cycle**: test-after\n**Status**:", 1))
        self.assertTrue(any("`Cycle` = 'test-after' invalid" in e for e in e3), e3)
        self.assertTrue(missing or "**Cycle**" in TASKS_OK, warnings)

    def test_require_cycle_turns_the_missing_header_into_an_error(self):
        without = "\n".join(ln for ln in TASKS_OK.splitlines() if not ln.startswith(("**Cycle**", "**Ciclo**")))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, without)
            lenient_errors, lenient_warnings = validate_tasks.check(path)
            strict_errors, strict_warnings = validate_tasks.check(path, require_cycle=True)
            write(path, without.replace("**Status**:", "**Cycle**: tdd\n**Status**:", 1))
            ok_errors, _ = validate_tasks.check(path, require_cycle=True)
        self.assertFalse(any("Cycle" in e for e in lenient_errors), lenient_errors)
        self.assertTrue(any("`**Cycle**: tdd` missing" in w for w in lenient_warnings), lenient_warnings)
        self.assertTrue(any("`**Cycle**: tdd` missing - this flow requires it" in e for e in strict_errors), strict_errors)
        self.assertFalse(any("Cycle" in w for w in strict_warnings), strict_warnings)
        self.assertEqual(ok_errors, lenient_errors)

    def test_gate_invalido_reprova(self):
        bad = TASKS_OK.replace("**Tests**: unit\n**Gate**: full", "**Tests**: unit\n**Gate**: rapido")
        errors, _ = self.run_check(bad)
        self.assertTrue(any("`Gate`" in e and "rapido" in e for e in errors), errors)

    def test_requirement_cruzado_com_spec(self):
        spec = """# Spec

## Problem Statement

x

## Out of Scope

x

## Assumptions & Open Questions

Open questions: none

## User Stories

**Acceptance Criteria**:

1. WHEN x THEN system SHALL y

## Requirement Traceability

| ID | Requisito |
| -- | --------- |
| FEAT-01 | y |
| FEAT-02 | z |
"""
        content = TASKS_OK.replace("**Spec**: inline - exportar pedidos em CSV", "**Spec**: spec.md")
        content = content.replace("**Requirement**: inline", "**Requirement**: FEAT-01", 1)
        content = content.replace("**Requirement**: inline", "**Requirement**: FEAT-99", 1)  # ID inexistente
        content = content.replace("**Requirement**: inline", "**Requirement**: FEAT-01", 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, content)
            write(os.path.join(tmp, "NN-1", "spec.md"), spec)
            errors, _ = validate_tasks.check(path)
        self.assertTrue(any("FEAT-99" in e for e in errors), errors)          # ID inventado
        self.assertTrue(any("FEAT-02" in e for e in errors), errors)          # requisito sem tarefa

    def test_checkpoint_encontra_status_depois_do_protocolo(self):
        # header_field antigo parava no primeiro '## ' e nunca achava o Status.
        errors = []
        validate_tasks.check_checkpoint(TASKS_OK.splitlines(), errors)
        self.assertEqual(errors, [], errors)

    def test_checkpoint_no_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "NN-1", "tasks.md")
            write(path, TASKS_OK)
            rc = validate_tasks.main([path, "--checkpoint", "--no-chain"])
            self.assertEqual(rc, 0)


class TestCheckCommit(unittest.TestCase):
    def test_revert_e_tipo_valido(self):
        errors, _ = check_commit.check("revert(api): desfaz mudança de contrato")
        self.assertEqual(errors, [])

    def test_mensagem_nao_cita_tarefa_nem_spec(self):
        errors, _ = check_commit.check("feat(auth): add validation\n\nTask: T3", task="T3")
        self.assertTrue(any("footer 'Task:'" in e for e in errors), errors)
        self.assertTrue(any("task ID" in e for e in errors), errors)
        errors, _ = check_commit.check("feat(auth): add validation do CT-02")
        self.assertTrue(any("CT-02" in e for e in errors), errors)
        errors, _ = check_commit.check("fix(auth): segue o spec.md")
        self.assertTrue(any("spec.md" in e for e in errors), errors)
        errors, warnings = check_commit.check("feat(auth): add validation", task="T3")
        self.assertEqual((errors, warnings), ([], []))

    def test_chave_do_jira_no_rodape_refs(self):
        errors, _ = check_commit.check("feat(auth): add validation", jira="NN-1234")
        self.assertTrue(any("Refs: NN-1234" in e for e in errors), errors)
        errors, _ = check_commit.check("feat(auth): add validation\n\nRefs: NN-9", jira="NN-1234")
        self.assertTrue(any("does not cite the feature card" in e for e in errors), errors)
        errors, warnings = check_commit.check("feat(auth): add validation\n\nRefs: nn-1234", jira="NN-1234")
        self.assertEqual((errors, warnings), ([], []))

    def test_id_de_requisito_avisa_e_siglas_passam(self):
        errors, warnings = check_commit.check("feat(auth): cobre AUTH-01\n\nRefs: NN-1", jira="NN-1")
        self.assertEqual(errors, [])
        self.assertTrue(any("AUTH-01" in w for w in warnings), warnings)
        errors, warnings = check_commit.check("fix(io): lê UTF-8 e valida SHA-256")
        self.assertEqual((errors, warnings), ([], []))

    def test_merge_passa_no_modo_hook(self):
        with tempfile.TemporaryDirectory() as tmp:
            msg = os.path.join(tmp, "COMMIT_EDITMSG")
            write(msg, "Merge branch 'feature/x' into main\n")
            self.assertEqual(check_commit.main([msg]), 0)


class TestValidateResume(unittest.TestCase):
    def test_intervalo_ausente_e_erro(self):
        lines = ["---", "criado_em: 2026-09-27", "atualizado_em: 2026-09-27", "---", "# feat(x): y"]
        errors, _ = check_pr(lines, root=".", rng=None)
        self.assertTrue(any("commit range missing" in e for e in errors), errors)


class TestJarvisPathsGroup(unittest.TestCase):
    """Agrupamento por empresa: <artefatos>/<Empresa>/<Projeto> via JARVIS_PROJECTS_ROOT."""

    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in ("JARVIS_PROJECTS_ROOT", "JARVIS_GROUP", "JARVIS_PROJECT")}

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_grupo_derivado_da_raiz_de_projetos(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "Projetos", "Acme", "pedidos")
            os.makedirs(repo)
            os.environ["JARVIS_PROJECTS_ROOT"] = os.path.join(tmp, "Projetos")
            base = os.path.join(tmp, "artefatos")
            paths = jarvis_paths.resolve(root=repo, base=base)
            self.assertEqual(paths.group, "Acme")
            self.assertEqual(paths.project, "pedidos")
            self.assertEqual(paths.project_dir, os.path.join(base, "Acme", "pedidos"))

    def test_repo_direto_na_raiz_fica_sem_grupo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "Projetos", "pedidos")
            os.makedirs(repo)
            os.environ["JARVIS_PROJECTS_ROOT"] = os.path.join(tmp, "Projetos")
            paths = jarvis_paths.resolve(root=repo, base=tmp)
            self.assertEqual(paths.group, "")
            self.assertEqual(paths.project_dir, os.path.join(tmp, "pedidos"))

    def test_repo_fora_da_raiz_sinaliza(self):
        with tempfile.TemporaryDirectory() as tmp:
            fora = os.path.join(tmp, "outro-lugar", "pedidos")
            os.makedirs(fora)
            os.environ["JARVIS_PROJECTS_ROOT"] = os.path.join(tmp, "Projetos")
            group, inside = jarvis_paths.detect_group(fora)
            self.assertEqual((group, inside), ("", False))

    def test_jarvis_group_forca_o_grupo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "qualquer", "pedidos")
            os.makedirs(repo)
            os.environ["JARVIS_GROUP"] = "Globex"
            paths = jarvis_paths.resolve(root=repo, base=tmp)
            self.assertEqual(paths.project_dir, os.path.join(tmp, "Globex", "pedidos"))

    def test_sem_variaveis_comportamento_plano(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "pedidos")
            os.makedirs(repo)
            paths = jarvis_paths.resolve(root=repo, base=tmp)
            self.assertEqual(paths.group, "")
            self.assertEqual(paths.project_dir, os.path.join(tmp, "pedidos"))


COMPANIES_CFG = {
    "companies": [
        {"id": "acme", "name": "Grupo Acme", "group": "Acme",
         "jira": {"base_url": "https://acme.atlassian.net/", "email": "eu@acme.com", "token": "tok-acme", "store_token": True}},
        {"id": "globex", "name": "Globex", "group": "Globex",
         "jira": {"base_url": "https://globex.atlassian.net", "email": "eu@globex.com", "token": "", "store_token": False}},
    ],
}


def companies_with_dirs(tmp):
    """Empresas com diretório de artefatos próprio (e uma raiz de projetos própria na Acme) + padrão global."""
    return {
        "artifacts": {"dir": os.path.join(tmp, "padrao"), "projects_root": os.path.join(tmp, "Projetos")},
        "companies": [
            {"id": "acme", "name": "Acme",
             "artifacts": {"dir": os.path.join(tmp, "art-acme"), "projects_root": os.path.join(tmp, "Projetos", "Acme")},
             "jira": {"base_url": "https://acme.atlassian.net", "email": "eu@acme.com", "token": "t"}},
            {"id": "globex", "name": "Globex",
             "artifacts": {"dir": os.path.join(tmp, "art-globex")},
             "jira": {"base_url": "https://globex.atlassian.net", "email": "eu@globex.com", "token": "t"}},
            {"id": "initech", "name": "Initech",  # sem dir próprio: usa o padrão global
             "jira": {"base_url": "https://initech.atlassian.net", "email": "eu@initech.com", "token": "t"}},
        ],
    }


class TestJarvisPathsWorktree(GitEnv):
    """Worktrees of the same repository share the project, the group and the artifacts."""

    def setUp(self):
        super().setUp()
        self._saved_paths = {k: os.environ.pop(k, None) for k in ("JARVIS_PROJECTS_ROOT", "JARVIS_GROUP", "JARVIS_PROJECT")}
        self.projects = os.path.join(self.tmp.name, "Projetos")
        os.makedirs(os.path.join(self.projects, "Acme"))
        self.repo = git_repo(os.path.join(self.projects, "Acme"), "api-pedidos")
        os.makedirs(os.path.join(self.repo, "src", "deep"))
        self.wt = os.path.join(self.tmp.name, "worktrees", "nn-1234-orca")
        git(self.repo, "worktree", "add", "-q", "-b", "feat/nn-1234", self.wt)

    def tearDown(self):
        for k, v in self._saved_paths.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    def test_project_is_the_main_repository_from_every_checkout(self):
        for where in (self.repo, os.path.join(self.repo, "src", "deep"), self.wt):
            with self.subTest(where=where):
                self.assertEqual(jarvis_paths.detect_project(where), "api-pedidos")
                self.assertEqual(os.path.normcase(jarvis_paths.repo_root(where)), os.path.normcase(os.path.realpath(self.repo)))

    def test_a_windows_short_name_is_the_same_folder(self):
        """A runner's temp folder may come as C:\\Users\\RUNNER~1\\...; git prints a worktree's main checkout by its long name."""
        if os.name != "nt":
            self.skipTest("short names exist only on Windows")
        import ctypes
        long_root = os.path.join(self.tmp.name, "a-long-folder-name-for-the-projects")
        os.rename(self.projects, long_root)
        buf = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetShortPathNameW(long_root, buf, 1024)
        if not buf.value or buf.value.lower() == long_root.lower():
            self.skipTest("this volume does not generate short names")
        short_repo = os.path.join(buf.value, "Acme", "api-pedidos")
        git(short_repo, "worktree", "repair", self.wt)
        expected = os.path.normcase(os.path.realpath(short_repo))
        for where in (short_repo, self.wt):
            with self.subTest(where=where):
                self.assertEqual(os.path.normcase(jarvis_paths.repo_root(where)), expected)
                self.assertEqual(jarvis_paths.detect_group(where, projects_root=buf.value), ("Acme", True))

    def test_worktree_outside_the_projects_root_keeps_the_group(self):
        os.environ["JARVIS_PROJECTS_ROOT"] = self.projects
        self.assertEqual(jarvis_paths.detect_group(self.wt), ("Acme", True))
        base = os.path.join(self.tmp.name, "artefatos")
        main_paths = jarvis_paths.resolve(root=self.repo, base=base)
        wt_paths = jarvis_paths.resolve(root=self.wt, base=base)
        self.assertEqual(wt_paths.project_dir, main_paths.project_dir)
        self.assertEqual(wt_paths.project_dir, os.path.join(base, "Acme", "api-pedidos"))

    def test_outside_git_uses_the_folder_name(self):
        plain = os.path.join(self.tmp.name, "solto", "meu-projeto")
        os.makedirs(plain)
        self.assertIsNone(jarvis_paths.repo_root(plain))
        self.assertEqual(jarvis_paths.detect_project(plain), "meu-projeto")


class TestJarvisCompany(unittest.TestCase):
    """Empresas do arquivo de configuração: primeiro passo do fluxo (Jira por empresa)."""

    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in
                       ("JARVIS_ARTIFACTS_DIR", "JARVIS_PROJECTS_ROOT", "JARVIS_GROUP", "JARVIS_PROJECT", "JARVIS_COMPANY",
                        "JARVIS_CONFIG", "JIRA_API_TOKEN", "JIRA_API_TOKEN_GLOBEX", "JIRA_BASE_URL", "JIRA_EMAIL",
                        "TYPESAFE_API_KEY", "TYPESAFE_API_KEY_ACME")}
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = os.path.join(self.tmp.name, "jarvis.config.json")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(COMPANIES_CFG, f)

    def tearDown(self):
        self.tmp.cleanup()
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_lista_normaliza_e_nao_expoe_token(self):
        comps = jarvis_company.companies(jarvis_company.load_config(self.cfg))
        self.assertEqual([c["id"] for c in comps], ["acme", "globex"])
        acme = comps[0]
        self.assertEqual(acme["jira"]["base_url"], "https://acme.atlassian.net")  # barra final removida
        self.assertEqual(acme["jira"]["token_source"], "file")
        self.assertTrue(acme["jira"]["complete"])
        self.assertNotIn("_token", jarvis_company.public(acme))
        self.assertEqual(comps[1]["jira"]["token_env"], "JIRA_API_TOKEN_GLOBEX")
        self.assertFalse(comps[1]["jira"]["complete"])  # sem token no arquivo nem na variável

    def test_token_pela_variavel_de_ambiente(self):
        os.environ["JIRA_API_TOKEN_GLOBEX"] = "tok-env"
        c = jarvis_company.resolve("globex", self.cfg)
        self.assertEqual(c["jira"]["token_source"], "variable JIRA_API_TOKEN_GLOBEX")
        self.assertTrue(c["jira"]["complete"])
        self.assertEqual(jarvis_company.token_env_name("grupo-acme.br"), "JIRA_API_TOKEN_GRUPO_ACME_BR")

    def test_find_por_id_nome_e_numero(self):
        comps = jarvis_company.companies(jarvis_company.load_config(self.cfg))
        self.assertEqual(jarvis_company.find(comps, "Acme")["id"], "acme")
        self.assertEqual(jarvis_company.find(comps, "grupo acme")["id"], "acme")
        self.assertEqual(jarvis_company.find(comps, "2")["id"], "globex")
        self.assertIsNone(jarvis_company.find(comps, "3"))
        self.assertIsNone(jarvis_company.find(comps, "initech"))
        with self.assertRaises(jarvis_company.CompanyNotFound):
            jarvis_company.resolve("initech", self.cfg)

    def test_sugestao_pela_posicao_do_repositorio(self):
        comps = jarvis_company.companies(jarvis_company.load_config(self.cfg))
        self.assertEqual(jarvis_company.suggest(comps, self.tmp.name), (None, ""))
        repo = os.path.join(self.tmp.name, "Projetos", "Globex", "faturamento")
        os.makedirs(repo)
        os.environ["JARVIS_PROJECTS_ROOT"] = os.path.join(self.tmp.name, "Projetos")
        sug, reason = jarvis_company.suggest(comps, repo)
        self.assertEqual(sug["id"], "globex")
        self.assertIn("projects root", reason)  # JARVIS_PROJECTS_ROOT ou artifacts.projects_root do arquivo
        os.environ["JARVIS_COMPANY"] = "acme"  # a variável vence a posição
        self.assertEqual(jarvis_company.suggest(comps, repo)[0]["id"], "acme")

    def test_sem_empresas_e_erro(self):
        empty = os.path.join(self.tmp.name, "empty.json")
        with open(empty, "w", encoding="utf-8") as f:
            json.dump({"artifacts": {"dir": "x"}}, f)
        with self.assertRaises(jarvis_company.ConfigError):
            jarvis_company.load_companies(empty)
        self.assertEqual(jarvis_company.main(["--config", empty, "list"]), 2)

    def test_company_define_o_grupo_dos_artefatos(self):
        os.environ["JARVIS_CONFIG"] = self.cfg
        repo = os.path.join(self.tmp.name, "qualquer", "pedidos")
        os.makedirs(repo)
        base = os.path.join(self.tmp.name, "artefatos")
        paths = jarvis_paths.resolve(root=repo, base=base, company="acme")
        self.assertEqual(paths.project_dir, os.path.join(base, "Acme", "pedidos"))
        os.environ["JARVIS_COMPANY"] = "globex"  # variável, sem --company
        self.assertEqual(jarvis_paths.resolve(root=repo, base=base).group, "Globex")
        # --group explícito vence a empresa
        self.assertEqual(jarvis_paths.resolve(root=repo, base=base, group="Outro", company="acme").group, "Outro")
        with self.assertRaises(jarvis_paths.PathError):
            jarvis_paths.resolve(root=repo, base=base, company="initech")

    def test_diretorio_de_artefatos_por_empresa(self):
        cfg = os.path.join(self.tmp.name, "dirs.json")
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump(companies_with_dirs(self.tmp.name), f)
        os.environ["JARVIS_CONFIG"] = cfg
        os.environ["JARVIS_PROJECTS_ROOT"] = os.path.join(self.tmp.name, "Projetos")
        repo = os.path.join(self.tmp.name, "Projetos", "Acme", "pedidos")
        os.makedirs(repo)
        # dir próprio da empresa vence a variável global; a raiz global de projetos NÃO agrupa de novo
        os.environ["JARVIS_ARTIFACTS_DIR"] = os.path.join(self.tmp.name, "global-env")
        paths = jarvis_paths.resolve(root=repo, company="globex")
        self.assertEqual(paths.project_dir, os.path.join(self.tmp.name, "art-globex", "pedidos"))
        # raiz de projetos própria: o subdiretório entre ela e o repositório vira o grupo
        sub = os.path.join(self.tmp.name, "Projetos", "Acme", "squad", "faturamento")
        os.makedirs(sub)
        self.assertEqual(jarvis_paths.resolve(root=sub, company="acme").project_dir,
                         os.path.join(self.tmp.name, "art-acme", "squad", "faturamento"))
        self.assertEqual(jarvis_paths.resolve(root=repo, company="acme").project_dir,
                         os.path.join(self.tmp.name, "art-acme", "pedidos"))
        # empresa sem dir próprio: variável global + agrupamento pela raiz global (comportamento anterior)
        self.assertEqual(jarvis_paths.resolve(root=repo, company="initech").project_dir,
                         os.path.join(self.tmp.name, "global-env", "Acme", "pedidos"))
        # sem a variável: cai no artifacts.dir da raiz do arquivo
        del os.environ["JARVIS_ARTIFACTS_DIR"]
        self.assertEqual(jarvis_paths.resolve(root=repo, company="initech").base, os.path.join(self.tmp.name, "padrao"))
        self.assertEqual(jarvis_paths.default_base(), os.path.join(self.tmp.name, "padrao"))
        # --base explícito vence tudo
        self.assertEqual(jarvis_paths.resolve(root=repo, base=self.tmp.name, company="acme").base, self.tmp.name)
        # sugestão: repositório dentro da artifacts.projects_root da empresa
        comps = jarvis_company.companies(jarvis_company.load_config(cfg))
        sug, reason = jarvis_company.suggest(comps, sub)
        self.assertEqual(sug["id"], "acme")
        self.assertIn("projects_root", reason)
        self.assertIn("art-acme", jarvis_company.artifacts_label(comps[0], cfg))
        self.assertIn("(default:", jarvis_company.artifacts_label(comps[2], cfg))

    def test_jev_por_empresa_e_bloco_da_raiz(self):
        """JEV: bloco por empresa (chave em TYPESAFE_API_KEY_<ID>) e bloco da raiz (roteador, TYPESAFE_API_KEY), nunca a chave impressa."""
        cfg = os.path.join(self.tmp.name, "jev.json")
        with open(cfg, "w", encoding="utf-8") as f:
            json.dump({"jev": {"enabled": True, "api_key": "k-root", "model": "jev-1.13.0"},
                       "companies": [{"id": "acme", "name": "Acme", "jira": {}, "jev": {"enabled": True, "store_key": False, "shadow": True}},
                                     {"id": "globex", "name": "Globex", "jira": {}}]}, f)
        acme, globex = jarvis_company.companies(jarvis_company.load_config(cfg))
        self.assertTrue(acme["jev"]["enabled"])
        self.assertFalse(acme["jev"]["complete"])  # habilitada, sem chave
        self.assertEqual(acme["jev"]["key_env"], "TYPESAFE_API_KEY_ACME")
        self.assertEqual(acme["jev"]["model"], "jev-latest")
        self.assertTrue(acme["jev"]["shadow"])
        self.assertEqual(jarvis_company.jev_label(acme["jev"]), "enabled, no key (TYPESAFE_API_KEY_ACME)")
        os.environ["TYPESAFE_API_KEY_ACME"] = "k-env"
        acme = jarvis_company.resolve("acme", cfg)
        self.assertTrue(acme["jev"]["complete"])
        self.assertEqual(acme["jev"]["key_source"], "variable TYPESAFE_API_KEY_ACME")
        self.assertEqual(acme["jev"]["_key"], "k-env")
        self.assertNotIn("_key", jarvis_company.public(acme)["jev"])
        self.assertNotIn("_token", jarvis_company.public(acme))
        self.assertFalse(globex["jev"]["enabled"])  # bloco ausente = desabilitado
        self.assertEqual(jarvis_company.jev_label(globex["jev"]), "disabled")
        _, gj = jarvis_company.load_global_jev(cfg)
        self.assertEqual((gj["complete"], gj["key_source"], gj["key_env"], gj["model"]), (True, "file", "TYPESAFE_API_KEY", "jev-1.13.0"))
        self.assertEqual(jarvis_company.jev_key_env_name("grupo-acme.br"), "TYPESAFE_API_KEY_GRUPO_ACME_BR")
        _, none = jarvis_company.load_global_jev(os.path.join(self.tmp.name, "inexistente.json"))
        self.assertFalse(none["enabled"])
        rc, out = run_capture(jarvis_company.main, ["--config", cfg, "list", "--root", self.tmp.name])
        self.assertEqual(rc, 0)
        self.assertIn("shadow mode", out)
        self.assertNotIn("k-env", out)
        self.assertNotIn("k-root", out)

    def test_cli_list_e_resolve(self):
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(jarvis_company.main(["--config", self.cfg, "list", "--json", "--root", self.tmp.name]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual([c["id"] for c in data["companies"]], ["acme", "globex"])
        self.assertIsNone(data["suggested"])
        self.assertNotIn("tok-acme", out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(jarvis_company.main(["--config", self.cfg, "resolve", "Globex"]), 0)
        self.assertIn("--company globex", out.getvalue())
        self.assertEqual(jarvis_company.main(["--config", self.cfg, "resolve", "initech"]), 2)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(jarvis_company.main(["--config", self.cfg, "env", "acme"]), 0)
        self.assertIn("export JIRA_API_TOKEN='tok-acme'", out.getvalue())
        self.assertEqual(jarvis_company.main(["--config", self.cfg, "env", "globex"]), 2)  # sem token


# --------------------------------------------------------------------------- #
# validate_spec: lint de vagueza dos critérios EARS (A5)
# --------------------------------------------------------------------------- #

import io  # noqa: E402
from contextlib import redirect_stderr, redirect_stdout  # noqa: E402

import agent_conventions  # noqa: E402
import validate_constitution  # noqa: E402
import validate_spec  # noqa: E402

SPEC_OK = """# Especificação de Login

## Problem Statement

Usuários não conseguem entrar no portal.

## Out of Scope

| Feature | Motivo |
| ------- | ------ |
| SSO | próxima fase |

## Assumptions & Open Questions

| Premissa / decisão | Chosen default | Rationale | Confirmado? |
| ------------------ | -------------- | --------- | ----------- |
| Expiração do token | 15 minutos | padrão do time | s |

**Open questions:** none

## User Stories

### P1: Login

**Acceptance Criteria**:

1. WHEN o usuário envia credenciais válidas THEN the system SHALL retornar 200 com o token
2. IF o token expirou THEN the system SHALL retornar 401 com a mensagem "token expirado"

## Requirement Traceability

| Requirement ID | História | Fase | Status |
| -------------- | -------- | ---- | ------ |
| AUTH-01 | P1: Login | Plan | Pending |
"""

AC_CONCRETO = "1. WHEN o usuário envia credenciais válidas THEN the system SHALL retornar 200 com o token"
AC_VAGO = "1. WHEN o usuário envia credenciais válidas THEN the system SHALL responder rapidamente"
AC_IFTHEN_OK = '2. IF o token expirou THEN the system SHALL retornar 401 com a mensagem "token expirado"'


class TestValidateSpecEars(unittest.TestCase):
    """Lint de vagueza (A5): termo vago e IF/THEN sem resultado concreto; --strict-ears vira ERROR."""

    def check(self, content, **kw):
        errors, warnings, _ = validate_spec.check_spec(content.splitlines(), **kw)
        return errors, warnings

    def test_criterio_concreto_nao_gera_nada(self):
        errors, warnings = self.check(SPEC_OK)
        self.assertEqual(errors, [], errors)
        self.assertEqual(warnings, [], warnings)

    def test_termo_vago_vira_warn(self):
        errors, warnings = self.check(SPEC_OK.replace(AC_CONCRETO, AC_VAGO))
        self.assertEqual(errors, [], errors)
        self.assertTrue(any("vague term 'rapidamente'" in w for w in warnings), warnings)
        # multi-palavra, inglês e sem acento também contam
        for ac in ("2. IF a senha é inválida THEN the system SHALL falhar de forma elegante com 400",
                   "2. IF a senha é inválida THEN the system SHALL retornar 400 as expected",
                   "2. IF a senha é inválida THEN the system SHALL retornar 400 de modo rapido"):
            _, w = self.check(SPEC_OK.replace(AC_IFTHEN_OK, ac))
            self.assertTrue(any("vague term" in x for x in w), (ac, w))
        # 'seguro' qualificado não é vago
        _, w = self.check(SPEC_OK.replace(AC_CONCRETO, "1. The system SHALL manter o token seguro contra replay por 15 minutos"))
        self.assertFalse(any("vague term" in x for x in w), w)

    def test_strict_ears_vira_error(self):
        errors, warnings = self.check(SPEC_OK.replace(AC_CONCRETO, AC_VAGO), strict_ears=True)
        self.assertTrue(any("vague term 'rapidamente'" in e for e in errors), errors)
        self.assertFalse(any("vague term" in w for w in warnings), warnings)
        # pela linha de comando: --strict-ears reprova a spec
        with tempfile.TemporaryDirectory() as tmp:
            spec = os.path.join(tmp, "AUTH-1", "spec.md")
            write(spec, SPEC_OK.replace(AC_CONCRETO, AC_VAGO))
            out = io.StringIO()
            with redirect_stdout(out):
                rc = validate_spec.main([spec, "--root", tmp, "--strict-ears"])
            self.assertEqual(rc, 1)
            self.assertIn("ERROR L", out.getvalue())
            self.assertIn("vague term 'rapidamente'", out.getvalue())

    def test_ifthen_sem_resultado_concreto(self):
        vago = SPEC_OK.replace(AC_IFTHEN_OK, "2. IF o token expirou THEN the system SHALL encerrar a sessão do usuário")
        errors, warnings = self.check(vago)
        self.assertEqual(errors, [], errors)
        self.assertTrue(any("IF/THEN criterion without a concrete result" in w for w in warnings), warnings)
        errors, _ = self.check(vago, strict_ears=True)
        self.assertTrue(any("IF/THEN criterion without a concrete result" in e for e in errors), errors)
        # número, aspas/crases ou verbo de resultado tornam o critério concreto
        for ac in (AC_IFTHEN_OK,
                   "2. IF o token expirou THEN the system SHALL rejeitar a requisição",
                   "2. IF o token expirou THEN the system SHALL redirecionar para `/login`"):
            _, w = self.check(SPEC_OK.replace(AC_IFTHEN_OK, ac))
            self.assertFalse(any("IF/THEN" in x for x in w), (ac, w))


# --------------------------------------------------------------------------- #
# validate_constitution: atualização por mudança das fontes (P7)
# --------------------------------------------------------------------------- #

GUIDELINES_BODY = """# Guidelines - proj

## Princípios de engenharia

- Simplicidade primeiro: código pequeno, testado e legível.

## Padrões de código

- Nomes em inglês, funções curtas, sem duplicação.

## Tratamento de erros e logs

- Erros de domínio viram exceções tipadas; logs estruturados em JSON.

## Estratégia de testes

- Cobertura mínima: 80% nas camadas de domínio e aplicação.

## Regras de segurança

- Autenticação e autorização por token JWT em toda rota.
- Validação de entrada conforme OWASP em todo endpoint.
- Segredos só em variáveis de ambiente ou cofre.
- Dados pessoais (LGPD) mascarados em logs.

## Padrões de API

- REST com JSON; erros no formato problem+json.

## Versionamento

- Branches feature/*, commits em Conventional Commits e PRs com revisão.

## Definition of Done

- [ ] Testes passando
- [ ] Revisão aprovada

## Regras de operação da IA

- Sempre ler o Constitution antes de agir.
- Não adicionar dependência fora das aprovadas.
- Perguntar em caso de dúvida.

## Histórico de alterações

- 2026-09-01: criado
"""

BUSINESS_BODY = """# Business - proj

## Visão do produto

- Portal de pedidos para clientes B2B.

## Objetivos e métricas de sucesso

- Reduzir o tempo de pedido para menos de 2 minutos.

## Perfis de usuários e permissões

- Cliente: cria pedidos. Operador: aprova pedidos.

## Escopo

### Dentro do escopo

- Criação e acompanhamento de pedidos.

### Fora do escopo

- Faturamento.

## Regras de negócio

- BR-001: um pedido deve ter ao menos um item.

## Glossário do domínio

- Pedido: solicitação de compra de um cliente.

## Restrições regulatórias e de compliance

- LGPD: dados de clientes só com consentimento.

## Stakeholders

- Comercial e Operações.

## Histórico de alterações

- 2026-09-01: criado
"""

ARCHITECTURE_BODY = """# Architecture - proj

## Tech stack

| Camada | Tecnologia | Versão |
| ------ | ---------- | ------ |
| Backend | Node.js | 20 |

## Estilo arquitetural e padrões

- Monólito modular em camadas.

## Componentes e responsabilidades

```
API -> Serviço -> Repositório
```

## Estrutura de pastas e camadas

- src/api, src/domain, src/infra.

## Integrações externas e contratos

- N/A - sem integrações nesta fase.

## Arquitetura de dados

- PostgreSQL com migrations versionadas.

## Requisitos não funcionais

- Performance: p95 < 300 ms. Disponibilidade: 99,9%. Escalabilidade horizontal. Observabilidade com logs e métricas.

## Ambientes e CI/CD

- dev, staging e prod; pipeline no GitHub Actions.

## Decisões arquiteturais

- ADR-0001: monólito modular.

## Dependências permitidas e proibidas

### Permitidas

- express

### Proibidas

- N/A - nenhuma por enquanto.

## Histórico de alterações

- 2026-09-01: criado
"""


def constitution_docs(fontes_hash, created="2026-09-01", updated="2026-09-20"):
    """Os três documentos válidos do Constitution com o fontes_hash informado ('' = sem a linha).

    fontes_hash: um hash para os três, ou {documento: hash} (hash por documento)."""
    def head(doc):
        h = fontes_hash.get(f"{doc}.md", "") if isinstance(fontes_hash, dict) else fontes_hash
        hash_line = f"fontes_hash: {h}\n" if h else ""
        return f"---\ndocumento: {doc}\nprojeto: proj\ncriado_em: {created}\natualizado_em: {updated}\n{hash_line}---\n\n"
    return {
        "guidelines.md": head("guidelines") + GUIDELINES_BODY,
        "business.md": head("business") + BUSINESS_BODY,
        "architecture.md": head("architecture") + ARCHITECTURE_BODY,
    }


class TestVersoesDosDocumentos(unittest.TestCase):
    """Versões por execução: <nome>_vN.md, cópia na escrita, leitura da última, N nunca reutilizado."""

    def test_copia_na_escrita_leitura_da_ultima_e_numero_novo(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = os.path.join(tmp, "Plan", "NN-1")
            write(os.path.join(d, "spec_v1.md"), "v1")
            write(os.path.join(d, "tasks_v1.md"), "# Tasks\n")
            self.assertEqual(jarvis_paths.latest(d, "spec.md"), os.path.join(d, "spec_v1.md"))
            # sem registro de execuções, mas com v1 no disco: a execução nova é a 2 (nunca reescreve a v1)
            self.assertEqual(jarvis_paths.existing_max_version(tmp, "NN-1"), 1)
            self.assertEqual(jarvis_paths.execution_number(d, "s#1", floor=jarvis_paths.existing_max_version(tmp, "NN-1")), 2)
            self.assertEqual(jarvis_paths.execution_number(d, "s#1", floor=9), 2)  # a mesma execução mantém o N
            self.assertIsNone(jarvis_paths.execution_number(d, "s#7", create=False))
            p2 = jarvis_paths.doc_for_write(d, "spec.md", 2)
            self.assertEqual(os.path.basename(p2), "spec_v2.md")
            with open(p2, encoding="utf-8") as f:
                self.assertEqual(f.read(), "v1")  # nasce como cópia da última
            write(p2, "v2")
            with open(os.path.join(d, "spec_v1.md"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "v1")  # a versão anterior fica intacta
            self.assertEqual(jarvis_paths.latest(d, "spec.md"), p2)
            # arquivo sem sufixo (anterior ao versionamento) = versão 0
            write(os.path.join(d, "clarify.md"), "legado")
            self.assertEqual(jarvis_paths.versions(d, "clarify.md")[0][0], 0)
            self.assertEqual(os.path.basename(jarvis_paths.doc_for_write(d, "clarify.md", 2)), "clarify_v2.md")
            # os validadores leem a última versão
            write(os.path.join(d, "tasks_v2.md"), "# Tasks v2\n")
            self.assertEqual(os.path.basename(validate_tasks.resolve_tasks("NN-1", os.path.join(tmp, "Plan"))), "tasks_v2.md")
            self.assertEqual(jarvis_paths.split_version("nn-1234_v3.md"), ("nn-1234", 3, ".md"))


class TestValidateConstitutionSources(unittest.TestCase):
    """fontes_hash por documento + carência: o Constitution é revisado quando as fontes DELE mudam e o
    documento tem mais de 4 dias (carência); a revisão é incremental (só os arquivos e seções que mudaram)."""

    TODAY = "2026-09-25"

    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in
                       ("JARVIS_ARTIFACTS_DIR", "JARVIS_PROJECTS_ROOT", "JARVIS_GROUP", "JARVIS_PROJECT", "JARVIS_COMPANY")}
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "repo")
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "4.19.0"}}\n')
        self.base = os.path.join(self.tmp.name, "artefatos")
        self.constitution = os.path.join(self.base, "proj", "Constitution")
        self.hash = validate_constitution.sources_hash(self.root)
        self.hashes = validate_constitution.Sources(self.root).hashes
        self.write_docs(self.hashes)

    def tearDown(self):
        self.tmp.cleanup()
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def write_docs(self, fontes_hash, **kw):
        for name, content in constitution_docs(fontes_hash, **kw).items():
            write(os.path.join(self.constitution, name), content)

    def run_main(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = validate_constitution.main(["--root", self.root, "--base", self.base, "--project", "proj", "--today", self.TODAY, *extra])
        return rc, out.getvalue()

    def test_sources_hash_muda_so_com_arquivo_fonte(self):
        self.assertRegex(self.hash, r"^[0-9a-f]{12}$")
        write(os.path.join(self.root, "src", "app.js"), "console.log(1)\n")  # fora dos globs
        write(os.path.join(self.root, "node_modules", "x", "package.json"), "{}\n")  # diretório ignorado
        self.assertEqual(validate_constitution.sources_hash(self.root), self.hash)
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "5.0.0"}}\n')
        self.assertNotEqual(validate_constitution.sources_hash(self.root), self.hash)
        write(os.path.join(self.root, "docs", "adr", "0001-x.md"), "# ADR\n")  # glob com **
        self.assertIn("docs/adr/0001-x.md", validate_constitution.source_files(self.root))
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(validate_constitution.sources_hash(empty), "vazio")

    def test_hash_por_documento_e_lockfile_fora(self):
        before = validate_constitution.Sources(self.root).hashes
        self.assertEqual(before["business.md"], "vazio")  # package.json não alimenta o business
        write(os.path.join(self.root, "package-lock.json"), '{"lockfileVersion": 3}\n')
        self.assertEqual(validate_constitution.Sources(self.root).hashes, before)  # lockfile não entra
        write(os.path.join(self.root, ".eslintrc.json"), "{}\n")
        after = validate_constitution.Sources(self.root).hashes
        self.assertNotEqual(after["guidelines.md"], before["guidelines.md"])
        self.assertEqual(after["architecture.md"], before["architecture.md"])  # lint só alimenta o guidelines
        write(os.path.join(self.root, "README.md"), "# proj\n")
        readme = validate_constitution.Sources(self.root).hashes
        self.assertTrue(all(readme[d] != after[d] for d in validate_constitution.DOCS))  # contexto alimenta os três

    def test_plan_carencia_de_4_dias(self):
        rc, out = self.run_main("--plan")
        self.assertEqual(rc, 0)
        self.assertIn(f"guidelines {self.hashes['guidelines.md']}", out)
        self.assertEqual(out.count("KEEP"), 3, out)
        self.write_docs("000000000000", updated=self.TODAY)  # fontes mudaram hoje: carência
        rc, out = self.run_main("--plan")
        self.assertEqual(out.count("KEEP"), 3, out)
        self.assertNotIn("UPDATE", out)
        self.assertIn("grace period:", out)
        self.assertIn("review released from 2026-09-30", out)
        self.assertIn("grace period 4 days", out)
        self.write_docs("000000000000", updated="2026-09-21")  # 4 dias: ainda na carência
        self.assertNotIn("UPDATE", self.run_main("--plan")[1])
        self.write_docs("000000000000", updated="2026-09-20")  # 5 dias: revisão liberada
        rc, out = self.run_main("--plan")
        self.assertEqual(out.count("UPDATE"), 3, out)
        self.assertIn(f"sources changed (hash 000000000000 → {self.hashes['guidelines.md']})", out)
        self.write_docs("000000000000", updated=self.TODAY)
        self.assertEqual(self.run_main("--plan", "--min-age", "0")[1].count("UPDATE"), 3)  # 0 desliga a carência
        os.remove(os.path.join(self.constitution, "business.md"))
        self.assertIn("GENERATE", self.run_main("--plan")[1])  # ausente gera sempre

    def test_plan_incremental_lista_arquivos_e_secoes(self):
        self.assertEqual(self.run_main("--stamp", "guidelines.md,business.md,architecture.md")[0], 0)
        self.assertTrue(os.path.isfile(os.path.join(self.constitution, ".sources.json")))
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "5.0.0"}}\n')
        write(os.path.join(self.root, ".eslintrc.json"), "{}\n")
        rc, out = self.run_main("--plan", "--today", "2026-10-10")
        lines = out.splitlines()
        self.assertIn("KEEP", next(ln for ln in lines if "business.md" in ln))
        self.assertIn("UPDATE", next(ln for ln in lines if "Constitution/guidelines.md" in ln))
        g = out.split("Constitution/guidelines.md")[1].split("Constitution/business.md")[0]
        self.assertIn("changed: package.json", g)
        self.assertIn("new: .eslintrc.json", g)
        self.assertIn("review only the sections: Estratégia de testes, Padrões de código", g)
        a = out.split("Constitution/architecture.md")[1]
        self.assertIn("changed: package.json", a)
        self.assertNotIn(".eslintrc.json", a)
        self.assertIn("review only the sections: Dependências permitidas e proibidas, Tech stack", a)
        os.remove(os.path.join(self.root, ".eslintrc.json"))
        write(os.path.join(self.root, "README.md"), "# proj\n")
        out = self.run_main("--plan", "--today", "2026-10-10")[1]
        self.assertIn("review: the whole document", out.split("Constitution/business.md")[1].split("Constitution/architecture.md")[0])

    def test_plan_sem_registro_usa_o_git(self):
        def git(*a):
            subprocess.run(["git", "-C", self.root, *a], check=True, capture_output=True)
        git("init", "-q")
        git("-c", "user.email=t@t", "-c", "user.name=t", "add", ".")
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "init")
        self.write_docs("000000000000", updated="2026-09-01")  # sem .sources.json, fora da carência
        write(os.path.join(self.root, ".golangci.yml"), "linters: {}\n")  # pendente na árvore
        out = self.run_main("--plan")[1]
        g = out.split("Constitution/guidelines.md")[1].split("Constitution/business.md")[0]
        self.assertIn("from git", g)
        self.assertIn(".golangci.yml", g)
        self.assertIn("review only the sections:", g)
        self.assertNotIn(".golangci.yml", out.split("Constitution/architecture.md")[1])  # lint não é fonte do architecture

    def test_gate_carencia_rebaixa_e_reprova_depois(self):
        rc, out = self.run_main()
        self.assertEqual(rc, 0, out)
        self.write_docs("000000000000", updated="2026-09-22")  # 3 dias: carência
        rc, out = self.run_main()
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  sources changed since the last update", out)
        self.assertIn("grace period of 4 days", out)
        self.write_docs("000000000000")  # atualizado em 2026-09-20: 5 dias, fora da carência de 4
        self.assertEqual(self.run_main()[0], 1)
        self.write_docs("000000000000", updated="2026-09-22")
        rc, out = self.run_main("--min-age", "0")
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR sources changed since the last update", out)
        self.write_docs("000000000000", updated="2026-09-10")  # 15 dias: fora da carência
        rc, out = self.run_main()
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR sources changed since the last update", out)
        rc, out = self.run_main("--resuming")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  sources changed since the last update", out)

    def test_stamp_grava_atualizado_em_e_fontes_hash(self):
        docs = constitution_docs("", updated="2026-06-01")  # sem fontes_hash e desatualizado
        write(os.path.join(self.constitution, "guidelines.md"), docs["guidelines.md"])
        rc, out = self.run_main("--plan")
        self.assertIn("UPDATE", out)
        self.assertIn("no sources_hash / fontes_hash", out)
        rc, out = self.run_main("--stamp", "guidelines.md")
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.constitution, "guidelines.md"), encoding="utf-8") as f:
            stamped = f.read()
        self.assertIn("criado_em: 2026-09-01\n", stamped)
        self.assertIn(f"atualizado_em: {self.TODAY}\n", stamped)
        self.assertIn(f"fontes_hash: {self.hashes['guidelines.md']}\n", stamped)
        self.assertLess(stamped.index("atualizado_em:"), stamped.index("fontes_hash:"))
        self.assertEqual(stamped.count("fontes_hash:"), 1)
        with open(os.path.join(self.constitution, ".sources.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest["documentos"]["guidelines.md"]["fontes_hash"], self.hashes["guidelines.md"])
        self.assertIn("package.json", manifest["documentos"]["guidelines.md"]["arquivos"])
        rc, out = self.run_main("--plan")
        self.assertEqual(out.count("KEEP"), 3, out)
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(self.run_main("--stamp", "inexistente.md")[0], 2)

    def test_digest_specify_traz_o_mapa_e_digest_testes(self):
        out = self.run_main("--digest", "specify")[1]
        self.assertIn("architecture.md › Componentes e responsabilidades", out)
        self.assertIn("architecture.md › Estrutura de pastas e camadas", out)
        out = self.run_main("--digest", "tests")[1]
        for section in ("Ambientes e CI/CD", "Integrações externas e contratos", "Arquitetura de dados", "Regras de segurança"):
            self.assertIn(section, out)


# --------------------------------------------------------------------------- #
# agent_conventions: seção de convenções do agente para o worker (P11)
# --------------------------------------------------------------------------- #

AGENT_WITH_SECTION = """---
name: foo-agent
description: "Agente de exemplo para testes. Faz coisas."
model: sonnet
tools: Read, Grep
---

# Foo Agent

Texto do agente.

## Conventions for jarvis-dev tasks

- Sempre rode `make test` antes do commit.

### Detalhe

- Sub-item.

## Retorno ao caller

Não deve aparecer.
"""


class TestAgentConventions(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = agent_conventions.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_extrai_a_secao(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "development", "foo-agent.md"), AGENT_WITH_SECTION)
            write(os.path.join(tmp, "_templates", "foo-agent.md"), "# template\n")  # ignorado
            rc, out, err = self.run_main(["foo-agent", "--agents-dir", tmp])
            self.assertEqual(rc, 0, err)
            lines = out.splitlines()
            self.assertEqual(lines[0], "# foo-agent - conventions for the worker")
            self.assertEqual(lines[1], "## Conventions for jarvis-dev tasks")
            self.assertIn("make test", out)
            self.assertIn("### Detalhe", out)
            self.assertNotIn("Retorno ao caller", out)
            self.assertNotIn("Texto do agente", out)

    def test_sem_secao_usa_description_e_sai_1(self):
        without = AGENT_WITH_SECTION.split("## Conventions")[0].replace("name: foo-agent", "name: bar-agent")
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "tools", "bar-agent.md"), without)
            rc, out, err = self.run_main(["bar-agent", "--agents-dir", tmp])
            self.assertEqual(rc, 1)
            self.assertIn("# bar-agent - conventions for the worker", out)
            self.assertIn("Agente de exemplo para testes", out)
            self.assertIn("does not have the '## Conventions for jarvis-dev tasks' section", err)

    def test_agente_inexistente_sai_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "tools"))
            rc, out, err = self.run_main(["nao-existe", "--agents-dir", tmp])
            self.assertEqual(rc, 2)
            self.assertIn("not found", err)



class TestCompanyLanguage(unittest.TestCase):
    """Idioma dos artefatos por empresa: companies[].language > language da raiz > en."""

    def setUp(self):
        import contextlib, io as _io, json as _json, tempfile as _tempfile
        self._io, self._ctx = _io, contextlib
        self.tmp = _tempfile.mkdtemp()
        self.cfg_path = os.path.join(self.tmp, "config.json")
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            _json.dump({"artifacts": {"dir": os.path.join(self.tmp, "art")}, "language": "pt-BR",
                        "companies": [{"id": "initech", "name": "INITECH", "language": "en", "jira": {}},
                                      {"id": "beta", "name": "Beta", "jira": {}}]}, f)
        self._env = {k: os.environ.get(k) for k in ("JARVIS_CONFIG", "JARVIS_COMPANY", "JARVIS_LANGUAGE")}
        os.environ["JARVIS_CONFIG"] = self.cfg_path
        for k in ("JARVIS_COMPANY", "JARVIS_LANGUAGE"):
            os.environ.pop(k, None)

    def tearDown(self):
        import shutil as _shutil
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        _shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, argv):
        import jarvis_company as jc
        buf = self._io.StringIO()
        with self._ctx.redirect_stdout(buf), self._ctx.redirect_stderr(self._io.StringIO()):
            rc = jc.main(argv)
        return rc, buf.getvalue()

    def test_idioma_da_empresa_e_fallback_para_a_raiz(self):
        import jarvis_company as jc
        comps = jc.companies(jc.load_config(self.cfg_path))
        self.assertEqual({c["id"]: c["language"] for c in comps}, {"initech": "en", "beta": "pt-BR"})
        self.assertEqual(jc.company_language("initech", self.cfg_path), "en")
        self.assertEqual(jc.default_language(self.cfg_path), "pt-BR")
        self.assertEqual(jc.language_label("pt-BR"), "Portuguese (pt-BR)")
        self.assertEqual(jc.language_label("xx"), "xx")

    def test_sem_language_no_arquivo_vale_ingles(self):
        import json as _json, jarvis_company as jc, jarvis_paths as jp
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            _json.dump({"companies": [{"id": "solo", "jira": {}}]}, f)
        comps = jc.companies(jc.load_config(self.cfg_path))
        self.assertEqual(comps[0]["language"], "en")
        self.assertEqual(jc.default_language(self.cfg_path), "en")
        self.assertEqual(jp.resolve_language(None, None), "en")
        self.assertEqual(jp.resolve_language("solo", None), "en")

    def test_comando_language_imprime_so_o_codigo(self):
        rc, out = self._run(["--config", self.cfg_path, "language", "initech"])
        self.assertEqual((rc, out.strip()), (0, "en"))
        rc, out = self._run(["--config", self.cfg_path, "language", "beta"])
        self.assertEqual((rc, out.strip()), (0, "pt-BR"))  # sem idioma próprio: o da raiz
        rc, out = self._run(["--config", self.cfg_path, "language"])
        self.assertEqual((rc, out.strip()), (0, "pt-BR"))
        rc, out = self._run(["--config", os.path.join(self.tmp, "nao-existe.json"), "language"])
        self.assertEqual((rc, out.strip()), (0, "en"))

    def test_list_resolve_e_env_mostram_o_idioma(self):
        rc, out = self._run(["--config", self.cfg_path, "list", "--root", self.tmp])
        self.assertEqual(rc, 0)
        self.assertIn("language", out)
        self.assertRegex(out, r"initech\s+INITECH.*\ben\b")
        rc, out = self._run(["--config", self.cfg_path, "resolve", "beta"])
        self.assertEqual(rc, 0)
        self.assertIn("Portuguese (pt-BR)", out)
        rc, out = self._run(["--config", self.cfg_path, "resolve", "initech", "--json"])
        self.assertEqual(json.loads(out)["language"], "en")

    def test_resolve_language_precedencia(self):
        import jarvis_paths as jp
        self.assertEqual(jp.resolve_language("initech", None), "en")
        self.assertEqual(jp.resolve_language("beta", None), "pt-BR")
        self.assertEqual(jp.resolve_language("initech", "es"), "es")
        os.environ["JARVIS_COMPANY"] = "initech"
        self.assertEqual(jp.resolve_language(None, None), "en")
        os.environ.pop("JARVIS_COMPANY")
        os.environ["JARVIS_LANGUAGE"] = "fr"
        self.assertEqual(jp.resolve_language(None, None), "fr")
        os.environ.pop("JARVIS_LANGUAGE")
        self.assertEqual(jp.resolve_language(None, None), "pt-BR")
        self.assertEqual(jp.resolve_language("inexistente", None), "pt-BR")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestValidateStateQuickProfile(GitEnv):
    """Perfil compacto (`**Profile**: quick` no cabeçalho do tasks.md): sem validation.md, o gate prova a conclusão pelo
    intervalo <hash da primeira tarefa>^..HEAD, pelo gate-log e pela árvore limpa."""

    TASKS_QUICK = (
        "# Feature Tasks\n\n**Spec**: inline - x\n**Status**: Approved\n**Profile**: quick\n\n"
        "## Task Breakdown\n\n### T1: x\n\n**Hash**: {T1}\n\n- [x] ok\n"
    )

    def quick_feature(self, tasks=None, name="repo"):
        repo = git_repo(self.tmp.name, name)
        write(os.path.join(repo, "tests", "test_a.py"), TEST_FILE_OK)
        write(os.path.join(repo, "src", "a.py"), "x = 1\n")
        sha = commit_all(repo, "feat(a): parte 1\n\nRefs: NN-1")
        fdir = os.path.join(self.tmp.name, f"art-{name}", "Plan", "NN-1")
        write(os.path.join(fdir, "tasks.md"), (tasks if tasks is not None else self.TASKS_QUICK).replace("{T1}", sha[:7]))
        return repo, fdir, sha

    def test_perfil_quick_sem_validation_aprova(self):
        repo, fdir, _ = self.quick_feature()
        write(os.path.join(fdir, "gate-log.jsonl"), gate_rec(level="quick", exit=0, tests_total=3))
        rc, out = run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ERROR", out)
        self.assertNotIn("not 'build'", out)
        self.assertEqual(validate_state.feature_profile(fdir), "quick")

    def test_perfil_quick_em_portugues(self):
        tasks = self.TASKS_QUICK.replace("**Profile**: quick", "**Perfil**: compacto")
        repo, fdir, _ = self.quick_feature(tasks=tasks, name="repo-pt")
        write(os.path.join(fdir, "gate-log.jsonl"), gate_rec(level="full", exit=0, tests_total=3))
        rc, out = run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 0, out)
        self.assertEqual(validate_state.feature_profile(fdir), "quick")

    def test_sem_perfil_exige_validation(self):
        tasks = self.TASKS_QUICK.replace("**Profile**: quick\n", "")
        repo, fdir, _ = self.quick_feature(tasks=tasks, name="repo-full")
        rc, out = run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn("no validation.md", out)
        self.assertEqual(validate_state.feature_profile(fdir), "full")
        # A opção --profile quick sobrepõe o cabeçalho.
        write(os.path.join(fdir, "gate-log.jsonl"), gate_rec(level="quick", exit=0, tests_total=3))
        rc, out = run_capture(validate_state.main, [fdir, "--root", repo, "--profile", "quick"])
        self.assertEqual(rc, 0, out)

    def test_perfil_quick_hash_fora_do_repositorio_reprova(self):
        repo, fdir, _ = self.quick_feature(tasks=self.TASKS_QUICK.replace("{T1}", "abcdef1"), name="repo-hash")
        rc, out = run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn("is not a commit of", out)

    def test_perfil_quick_ultimo_gate_vermelho_reprova(self):
        repo, fdir, _ = self.quick_feature(name="repo-gate")
        write(os.path.join(fdir, "gate-log.jsonl"), gate_rec(level="quick", exit=1, tests_total=3))
        rc, out = run_capture(validate_state.main, [fdir, "--root", repo])
        self.assertEqual(rc, 1)
        self.assertIn("last recorded gate failed", out)
