#!/usr/bin/env python3
"""Testes do push depois da Validation (push_feature.py) e da Entrega com seleção de documentos
(validate_resume.py --docs, pull-request.md autocontido, qa-tests.md com regras e endpoints).

Rode: python3 scripts/tests/test_delivery.py
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import decisions_log  # noqa: E402
import push_feature  # noqa: E402
import validate_resume  # noqa: E402
from test_validators import commit_all, git, git_repo, run_capture, write  # noqa: E402
from validate_resume import check_decisions, check_pr, check_tests, parse_docs  # noqa: E402

PR_OK = """---
criado_em: 2026-11-29
atualizado_em: 2026-11-29
task: NN-1
---

# feat(pedidos): exige aprovação do gestor acima do limite

**Card:** NN-1
**Branch:** `feature/nn-1` → `main`
**Commits:** `abc1234^..def5678` (2 commits)

## What

Pedidos acima de R$ 5.000 passam a exigir a aprovação do gestor antes de seguir para o faturamento.

## Why

Pedidos de alto valor eram faturados sem conferência, o que gerou estornos.

## Detalhes de negócio

- **Regras de negócio:** pedido com total acima de R$ 5.000 fica com status `AGUARDANDO_APROVACAO` até o gestor aprovar.
- **Comportamentos entregues:** a criação devolve 201 com o status do pedido; a aprovação por quem não é gestor devolve 403.
- **Impacto para o usuário:** o vendedor vê o pedido aguardando aprovação.
- **Fora de escopo:** notificação por e-mail.

## Detalhes técnicos

- **Abordagem:** a regra fica no serviço de pedidos.
- **Decisões:** o limite vem da configuração, e não de uma tabela, porque muda uma vez por ano.
- **Contratos de API:** `POST /api/v1/pedidos` passa a devolver `status`.
- **Dados e migrações:** N/A porque não há mudança de schema.
- **Configuração:** `PEDIDO_LIMITE_APROVACAO`.
- **Dependências:** N/A porque nenhuma foi adicionada.
- **Observabilidade:** N/A porque não há log novo.

## Arquivos alterados

| Arquivo | Status | O que mudou |
| ------- | ------ | ----------- |
| `src/a.py` | M | aplica o limite de aprovação |

## Testes

- **Automatizados:** 4 testes novos de serviço; suíte `pytest` - 42 passaram, 0 falharam
- **O que os testes cobrem:** pedido abaixo, igual e acima do limite; aprovação por perfil sem permissão.
- **Como testar manualmente:** suba a aplicação, envie `POST /api/v1/pedidos` com total 6000 e confira o status.

## Riscos e rollback

- **Riscos:** limite mal configurado segura todos os pedidos.
- **Rollback:** reverter o merge basta.

## Breaking changes

Nenhuma
"""

QA_OK = """---
criado_em: 2026-11-29
atualizado_em: 2026-11-29
task: NN-1
---

# Testes QA - aprovação de pedidos

**Card:** NN-1
**Branch / commit:** `feature/nn-1` @ `def5678`
**Interface:** HTTP
**Base URL:** http://localhost:8080

## Regras de negócio

A feature segura pedidos de alto valor até a aprovação do gestor.

| Regra | Descrição completa | Exemplo | Cenários |
| ----- | ------------------ | ------- | -------- |
| Limite de aprovação | Pedido com total acima de R$ 5.000 fica aguardando a aprovação do gestor | total 6000 → `AGUARDANDO_APROVACAO` | CT-01 |

## Endpoints alterados

Um endpoint alterado.

### POST /api/v1/pedidos

- **Situação:** Alterado
- **O que mudou:** o response passa a trazer `status`.

**Request de exemplo**

```json
{"total": 6000}
```

**Response de exemplo - sucesso (`201 Created`)**

```json
{"id": "1", "status": "AGUARDANDO_APROVACAO"}
```

## O que a alteração afetou

| Área / fluxo | Tipo de impacto | Cenários |
| ------------ | --------------- | -------- |
| criação de pedido | Alterado | CT-01 |

## Roteiro de execução

1. Use o curl.
2. Suba o ambiente e confira o health check.
3. Execute o CT-01 e registre o resultado.

## Pré-requisitos

### Ambiente

1. `docker compose up -d`

### Autenticação

Gere o token com o usuário de teste.

### Massa de dados

Um cliente com id 10.

## Cenários

### CT-01: pedido acima do limite aguarda aprovação

- **Comportamento esperado:** pedido acima do limite fica aguardando aprovação
- **Regra de negócio:** Limite de aprovação
- **Prioridade:** Crítico

**Passos**

1. Envie `POST /api/v1/pedidos`:

   ```json
   {"total": 6000}
   ```

**Resultado esperado**

- Status `201 Created`

## Regressão

Pedido abaixo do limite continua indo direto para o faturamento (CT-01 com total 100).

## Limpeza

Apague o pedido criado.

## Cobertura

| Comportamento esperado | Regra de negócio | Cenários | Observação |
| ---------------------- | ---------------- | -------- | ---------- |
| pedido acima do limite aguarda aprovação | Limite de aprovação | CT-01 | - |
"""

DEC_OK = """---
criado_em: 2026-11-29
atualizado_em: 2026-11-29
task: NN-1
---

# Decisões - aprovação de pedidos

**Card:** NN-1
**Resumo:** 1 decisão por falta de informação na história · 1 pergunta do fluxo

## Decisões por falta de informação na história

| # | Etapa | Contexto | Pergunta | Opções | Recomendação | Decisão tomada |
| - | ----- | -------- | -------- | ------ | ------------ | -------------- |
| 1 | Specify | A história não dizia a partir de qual valor o pedido exige aprovação | Qual é o limite? | R$ 1.000 · R$ 5.000 · configurável | configurável, porque muda todo ano | configurável, com padrão de R$ 5.000 |

## Perguntas do fluxo

| # | Etapa | Contexto | Pergunta | Opções | Recomendação | Decisão tomada |
| - | ----- | -------- | -------- | ------ | ------------ | -------------- |
| 1 | Entrega | Validation aprovada e commits publicados | Quais documentos gerar? | Todos · Selecionar · Nenhum | Todos | Todos |
"""


def errs_pr(text, spec_ids=()):
    return check_pr(text.splitlines(), root=".", rng="abc..def", spec_req_ids=spec_ids)[0]


class TestPullRequestAutocontido(unittest.TestCase):
    def test_modelo_novo_passa(self):
        self.assertEqual(errs_pr(PR_OK, {"PED-01"}), [])

    def test_referencia_a_documento_do_fluxo_reprova(self):
        for trecho in ("conforme a spec.md", "ver `validation.md`", "cenários em qa-tests.md", "cenários em testes-qa.md",
                       "decisão no state.md",
                       "regra do business.md", "roteiro em testes-manuais_v2.md"):
            errors = errs_pr(PR_OK.replace("Pedidos de alto valor eram", f"({trecho}) Pedidos de alto valor eram"))
            self.assertTrue(any("a flow document" in e for e in errors), (trecho, errors))

    def test_referencia_a_ferramenta_do_fluxo_reprova(self):
        for trecho in ("o Verifier deu PASS", "sensor de discriminação: 5/5", "gate `validate_state.py` verde",
                       "run_gate passou", "permitidas no Constitution", "gerado pela jarvis-dev"):
            errors = errs_pr(PR_OK.replace("- **Riscos:**", f"- **Nota:** {trecho}\n- **Riscos:**"))
            self.assertTrue(any("a flow tool" in e for e in errors), (trecho, errors))

    def test_id_interno_reprova_e_chave_do_card_passa(self):
        errors = errs_pr(PR_OK.replace("pedido com total acima", "(BR-012, AD-003, CT-02) pedido com total acima"))
        self.assertEqual(sum("an internal ID" in e for e in errors), 3, errors)
        errors = errs_pr(PR_OK.replace("a criação devolve 201", "PED-01: a criação devolve 201"), {"PED-01"})
        self.assertTrue(any("an internal ID ('PED-01')" in e for e in errors), errors)
        self.assertEqual(errs_pr(PR_OK.replace("gerou estornos.", "gerou estornos (NN-1)."), {"PED-01"}), [])  # o card é público
        # Projeto do Jira chamado BR: a chave do card não é ID interno.
        br = PR_OK.replace("NN-1", "BR-77")
        self.assertEqual(errs_pr(br), [])

    def test_arquivo_do_repositorio_com_nome_de_artefato_passa_na_tabela(self):
        ok = PR_OK.replace("| `src/a.py` | M | aplica o limite de aprovação |",
                           "| `src/a.py` | M | aplica o limite de aprovação |\n| `docs/architecture.md` | M | descreve o serviço |\n| `plan.md` | A | plano do time |")
        self.assertEqual(errs_pr(ok), [])
        self.assertEqual(errs_pr(PR_OK.replace("a regra fica no serviço", "a regra fica em `docs/architecture.md` e no serviço")), [])

    def test_secoes_removidas_reprovam(self):
        errors = errs_pr(PR_OK + "\n## Como revisar\n\n1. Comece pelo serviço.\n\n## Checklist\n\n- [ ] Testes passando\n")
        self.assertTrue(any("'## How to review / Como revisar' is no longer part of the template" in e for e in errors), errors)
        self.assertTrue(any("'## Checklist' is no longer part of the template" in e for e in errors), errors)


class TestTestesQa(unittest.TestCase):
    def errs(self, text):
        return check_tests(text.splitlines(), {"PED-01"})[0]

    def test_modelo_novo_passa(self):
        self.assertEqual(self.errs(QA_OK), [])

    def test_referencia_a_artefato_do_fluxo_reprova(self):
        for trecho, tipo in (("conforme a spec", "a flow document"), ("ver spec.md", "a flow document"),
                             ("regra BR-012", "an internal ID"), ("decisão AD-003", "an internal ID"), ("ADR-007", "an internal ID"),
                             ("critério PED-01", "an internal ID"), ("dúvida CLR-02", "an internal ID"), ("ver o ADR do time", "a flow document"),
                             ("regras do business.md", "a flow document"), ("aprovado pelo Verifier", "a flow tool"),
                             ("está no Constitution", "a flow tool"), ("detalhes no clarify", "a flow document")):
            errors = self.errs(QA_OK.replace("Apague o pedido criado.", f"Apague o pedido criado ({trecho})."))
            self.assertTrue(any(tipo in e and "copy the information here" in e for e in errors), (trecho, errors))
        # Os CT-NN são do próprio arquivo, e a chave do card é pública.
        self.assertEqual(self.errs(QA_OK.replace("Apague o pedido criado.", "Apague o pedido criado no CT-01 (card NN-1).")), [])

    def test_cobertura_tem_uma_linha_por_requisito_sem_id(self):
        errors = check_tests(QA_OK.splitlines(), {"PED-01", "PED-02"})[0]
        self.assertTrue(any("Coverage / Cobertura has 1 row(s) and the feature has 2" in e for e in errors), errors)
        errors = self.errs(QA_OK.replace("- **Comportamento esperado:** pedido acima", "- **Outro:** pedido acima"))
        self.assertTrue(any("without **Expected behavior / Comportamento esperado:**" in e for e in errors), errors)

    def test_secoes_novas_sao_obrigatorias(self):
        for en, sec in (("Business rules", "Regras de negócio"), ("Changed endpoints", "Endpoints alterados"),
                        ("Execution guide", "Roteiro de execução"), ("Coverage", "Cobertura")):
            errors = self.errs(QA_OK.replace(f"## {sec}", "## Outra coisa"))
            self.assertTrue(any(f"mandatory section missing: ## {en} / {sec}" in e for e in errors), (sec, errors))

    def test_endpoint_sem_exemplo_reprova(self):
        errors = self.errs(QA_OK.replace("**Response de exemplo - sucesso (`201 Created`)**", "**Saída**"))
        self.assertTrue(any("endpoint POST /api/v1/pedidos: without **Example response / Response de exemplo**" in e for e in errors), errors)
        sem_bloco = QA_OK.replace("## O que a alteração afetou", "### GET /api/v1/pedidos/{id}\n\n**Request de exemplo:** só o `id` na rota.\n\n**Response de exemplo:** o pedido.\n\n## O que a alteração afetou")
        errors = self.errs(sem_bloco)
        self.assertTrue(any("endpoint GET /api/v1/pedidos/{id}: without a ```json block" in e for e in errors), errors)

    def test_http_sem_endpoint_reprova_e_na_justificado_passa(self):
        sem = QA_OK.replace("### POST /api/v1/pedidos\n", "**POST /api/v1/pedidos**\n")
        self.assertTrue(any("has no endpoint '### <METHOD> <route>'" in e for e in self.errs(sem)), self.errs(sem))
        na = sem.replace("Um endpoint alterado.", "N/A porque a alteração é só em job agendado.")
        self.assertFalse(any("has no endpoint '### <METHOD> <route>'" in e for e in self.errs(na)), self.errs(na))


class TestDecisoes(unittest.TestCase):
    def errs(self, text, logged=None, spec_ids=("PED-01",)):
        return check_decisions(text.splitlines(), logged, spec_ids)[0]

    def test_modelo_passa(self):
        self.assertEqual(self.errs(DEC_OK, {"gap": 1, "flow": 1}), [])
        self.assertEqual(self.errs(DEC_OK, {"lacuna": 1, "fluxo": 1}), [])  # chaves antigas aceitas

    def test_coluna_ausente_ou_vazia_reprova(self):
        sem_coluna = DEC_OK.replace("| Opções | Recomendação |", "| Alternativas | Recomendação |")
        self.assertTrue(any("table without the column 'Options / Opções'" in e for e in self.errs(sem_coluna)), self.errs(sem_coluna))
        vazia = DEC_OK.replace("| configurável, porque muda todo ano |", "|  |")
        self.assertTrue(any("column 'Recommendation / Recomendação' empty" in e for e in self.errs(vazia)), self.errs(vazia))

    def test_todas_as_perguntas_registradas_entram(self):
        errors = self.errs(DEC_OK, {"gap": 3, "flow": 1})
        self.assertTrue(any("has 1 row(s) and there are 3 recorded question(s)" in e for e in errors), errors)
        na = DEC_OK.split("## Perguntas do fluxo")[0] + "## Perguntas do fluxo\n\nN/A porque o fluxo rodou em avanço automático.\n"
        self.assertEqual(self.errs(na, {"gap": 1, "flow": 0}), [])
        self.assertTrue(any("without a table, but there are 2" in e for e in self.errs(na, {"gap": 1, "flow": 2})))

    def test_secao_ausente_e_referencia_reprovam(self):
        errors = self.errs(DEC_OK.replace("## Perguntas do fluxo", "## Outras"))
        self.assertTrue(any("mandatory section missing: ## Flow questions / Perguntas do fluxo" in e for e in errors), errors)
        for trecho in ("ver a spec", "CLR-03", "AD-002", "PED-01", "no clarify.md"):
            errors = self.errs(DEC_OK.replace("Qual é o limite?", f"Qual é o limite ({trecho})?"))
            self.assertTrue(any("reference to" in e for e in errors), (trecho, errors))

    def test_registro_de_perguntas(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = os.path.join(tmp, "Plan", "NN-1")
            os.makedirs(plan)
            add = lambda *argv: run_capture(decisions_log.main, ["add", plan, *argv])  # noqa: E731
            rc, out = add("--stage", "Specify", "--kind", "gap", "--context", "A história não dizia o limite",
                          "--question", "Qual é o limite?", "--options", "R$ 1.000 | R$ 5.000 | configurável",
                          "--recommended", "configurável", "--decision", "configurável")
            self.assertEqual(rc, 0, out)
            self.assertIn("D-01 recorded", out)
            rc, out = add("--stage", "Specify", "--kind", "lacuna", "--context", "A história não dizia o limite",
                          "--question", "Qual é  o limite?", "--decision", "R$ 5.000", "--by", "premissa")
            self.assertIn("D-01 updated", out)  # a mesma pergunta na mesma etapa não duplica
            add("--stage", "Entrega", "--kind", "fluxo", "--context", "Validation aprovada",
                "--question", "Quais documentos gerar?", "--options", "Todos | Selecionar | Nenhum",
                "--recommended", "Todos", "--decision", "Todos")
            entries = decisions_log.read_log(plan)
            # lacuna / fluxo / premissa entram como aliases e são gravados em inglês
            self.assertEqual([(e["id"], e["kind"]) for e in entries], [("D-01", "gap"), ("D-02", "flow")])
            self.assertEqual(run_capture(decisions_log.main, ["count", plan])[1].strip(), "gap=1 flow=1")
            md = run_capture(decisions_log.main, ["list", plan, "--md", "--language", "pt-BR"])[1]
            self.assertIn("## Decisões por falta de informação na história", md)
            self.assertIn("R$ 5.000 *(premissa assumida, sem pergunta)*", md)
            self.assertIn("Todos · Selecionar · Nenhum", md)
            # As tabelas geradas passam no gate, com frontmatter e título.
            doc = "---\ncriado_em: 2026-11-29\natualizado_em: 2026-11-29\ntask: NN-1\n---\n\n# Decisões - x\n\n" + md
            self.assertEqual(check_decisions(doc.splitlines(), {"gap": 1, "flow": 1})[0], [])
            self.assertEqual(add("--stage", "Plan", "--kind", "flow", "--context", "x", "--question", "y", "--decision", " ")[0], 2)


class TestSelecaoDeDocumentos(unittest.TestCase):
    def test_parse_docs(self):
        self.assertEqual(parse_docs(None), {"pr", "decisions"})  # qa-tests.md left the stage: only when named
        self.assertEqual(parse_docs("all"), {"pr", "decisions"})
        self.assertEqual(parse_docs("todos"), {"pr", "decisions"})
        self.assertEqual(parse_docs("pr,decisions"), {"pr", "decisions"})
        self.assertEqual(parse_docs("pr,decisoes"), {"pr", "decisions"})
        self.assertEqual(parse_docs("decisões"), {"decisions"})
        self.assertEqual(parse_docs("pr,tests"), {"pr", "tests"})
        self.assertEqual(parse_docs("pr,testes"), {"pr", "tests"})
        self.assertEqual(parse_docs("pull-request"), {"pr"})
        self.assertEqual(parse_docs("qa-tests"), {"tests"})
        self.assertEqual(parse_docs("testes-qa"), {"tests"})
        self.assertEqual(parse_docs("none"), set())
        self.assertEqual(parse_docs("nenhum"), set())
        self.assertIsNone(parse_docs("none,pr"))
        self.assertIsNone(parse_docs("spec"))

    def test_so_os_selecionados_sao_exigidos(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = git_repo(tmp)
            resume = os.path.join(tmp, "art", "repo", "Resume", "NN-1")
            write(os.path.join(resume, "pull-request_v1.md"), PR_OK.replace("| `src/a.py` | M | aplica o limite de aprovação |", "N/A porque o intervalo de teste é vazio."))
            run = lambda *argv: run_capture(validate_resume.main, [resume, "--root", repo, "--no-chain", "--range", "HEAD..HEAD", *argv])  # noqa: E731
            rc, out = run("--docs", "pr")
            self.assertEqual(rc, 0, out)
            self.assertIn("selected documents: pull-request.md", out)
            rc, out = run()  # sem --docs: todos
            self.assertEqual(rc, 1)
            self.assertNotIn("qa-tests.md", out)  # not part of the stage any more
            self.assertIn("decisions.md: missing", out)
            write(os.path.join(resume, "decisions_v1.md"), DEC_OK)
            rc, out = run("--docs", "pr,decisions")
            self.assertEqual(rc, 0, out)
            self.assertIn("selected documents: pull-request.md, decisions.md", out)
            rc, out = run("--docs", "tests")  # on request, by name: still validated
            self.assertEqual(rc, 1)
            self.assertIn("qa-tests.md: missing", out)
            rc, out = run("--docs", "none")
            self.assertEqual(rc, 0, out)
            self.assertIn("none - Entrega closed without documents", out)
            self.assertEqual(run("--docs", "nenhum,pr")[0], 2)


class TestPushFeature(unittest.TestCase):
    """push_feature.py --no-chain contra um remoto local (bare)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.repo = git_repo(self.tmp)
        self.remote = os.path.join(self.tmp, "remote.git")
        git(self.tmp, "init", "-q", "--bare", self.remote)

    def tearDown(self):
        self._tmp.cleanup()

    def push(self, *argv):
        rc, out = run_capture(push_feature.main, ["NN-1", "--root", self.repo, "--no-chain", *argv])
        return rc, out.strip().splitlines()[-1], out

    def feature_branch(self):
        git(self.repo, "remote", "add", "origin", self.remote)
        git(self.repo, "checkout", "-q", "-b", "feature/nn-1")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        return commit_all(self.repo, "feat(a): um")

    def test_sem_remoto_avisa_e_segue(self):
        rc, last, _ = self.push()
        self.assertEqual(rc, 0)
        self.assertTrue(last.startswith("result=NO_REMOTE"), last)

    def test_publica_a_branch_nova_com_upstream_e_depois_fica_em_dia(self):
        head = self.feature_branch()
        rc, last, out = self.push()
        self.assertEqual(rc, 0, out)
        self.assertTrue(last.startswith("result=PUSHED"), last)
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/feature/nn-1"), head)
        self.assertEqual(git(self.repo, "config", "--get", "branch.feature/nn-1.remote"), "origin")
        rc, last, _ = self.push()
        self.assertEqual(rc, 0)
        self.assertTrue(last.startswith("result=UP_TO_DATE"), last)
        write(os.path.join(self.repo, "a.txt"), "2\n")
        commit_all(self.repo, "fix(a): dois")
        rc, last, _ = self.push()
        self.assertEqual(rc, 0)
        self.assertIn("result=PUSHED", last)
        self.assertIn("commits=1", last)

    def test_dry_run_nao_publica(self):
        self.feature_branch()
        rc, last, _ = self.push("--dry-run")
        self.assertEqual(rc, 0)
        self.assertTrue(last.startswith("result=DRY_RUN"), last)
        with self.assertRaises(RuntimeError):
            git(self.remote, "rev-parse", "--verify", "refs/heads/feature/nn-1")

    def test_branch_protegida_para_e_so_publica_com_autorizacao(self):
        git(self.repo, "remote", "add", "origin", self.remote)  # continua na main
        rc, last, _ = self.push()
        self.assertEqual(rc, 3)
        self.assertTrue(last.startswith("result=PROTECTED"), last)
        with self.assertRaises(RuntimeError):
            git(self.remote, "rev-parse", "--verify", "refs/heads/main")
        rc, last, out = self.push("--allow-protected")
        self.assertEqual(rc, 0, out)
        self.assertTrue(last.startswith("result=PUSHED"), last)
        for name in ("master", "develop", "release/1.2", "hotfix/x"):
            self.assertTrue(push_feature.is_protected(name), name)
        self.assertFalse(push_feature.is_protected("feature/nn-1"))
        self.assertTrue(push_feature.is_protected("trunk", remote_default="trunk"))

    def test_arvore_suja_bloqueia(self):
        self.feature_branch()
        write(os.path.join(self.repo, "a.txt"), "sujo\n")
        rc, last, _ = self.push()
        self.assertEqual(rc, 1)
        self.assertIn("motivo=arvore-suja", last)

    def test_push_rejeitado_para_sem_forcar(self):
        self.feature_branch()
        self.assertEqual(self.push()[0], 0)
        # Outro clone publica um commit: o remoto fica à frente.
        other = os.path.join(self.tmp, "other")
        git(self.tmp, "clone", "-q", "-b", "feature/nn-1", self.remote, other)
        write(os.path.join(other, "b.txt"), "x\n")
        commit_all(other, "feat(b): outro")
        git(other, "push", "-q", "origin", "feature/nn-1")
        remote_head = git(self.remote, "rev-parse", "refs/heads/feature/nn-1")
        write(os.path.join(self.repo, "a.txt"), "3\n")
        commit_all(self.repo, "fix(a): três")
        rc, last, out = self.push()
        self.assertEqual(rc, 4, out)
        self.assertTrue(last.startswith("result=REJECTED"), last)
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/feature/nn-1"), remote_head)  # nada foi sobrescrito


if __name__ == "__main__":
    unittest.main()
