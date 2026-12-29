#!/usr/bin/env python3
"""
What the Constitution puts into the context, and how its reuse is measured:

  - validate_jira.py --brief / --section: the card in two layers (the brief in the context, the file per section);
  - validate_constitution.py --digest ... --area: component and folder sections cut to the area of the feature;
  - the guidelines rules that come from an instruction file the session already loads are left to that file;
  - stats.py: digest calls, digests repeated in the same thread and Constitution sources re-read after the digest.
"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import stats  # noqa: E402
import validate_constitution as vc  # noqa: E402
import validate_jira as vj  # noqa: E402

NO_TOOL = {"CLAUDECODE": "", "CLAUDE_CODE_SESSION_ID": "", "CODEX_THREAD_ID": "", "CODEX_HOME": ""}
CLAUDE = dict(NO_TOOL, CLAUDECODE="1")

ARCHITECTURE = """---
criado_em: 2026-09-01
---

# Arquitetura

## Componentes e responsabilidades

```mermaid
flowchart LR
  A[`modules/billing`] --> B[`modules/orders`]
```

| Componente | Responsabilidade | Não faz |
| ---------- | ---------------- | ------- |
| `modules/orders` | Pedidos e fechamento | Cobrança |
| `modules/billing` | Cobrança e faturas | Pedidos |
| `pkg/integrations/*` | Clientes de serviços externos | Regra de negócio |
| Fila | Mensageria assíncrona | Atender HTTP |

## Estrutura de pastas e camadas

- `modules/orders/usecases` depende de `modules/orders/domain`.
- `modules/billing` nunca importa `modules/orders`.
- Use cases não dependem de handlers.

## Dependências permitidas e proibidas

- Permitidas: stdlib.
"""

BUSINESS = """# Negócio

## Regras de negócio

| ID | Regra |
| -- | ----- |
| BR-001 | O pedido deve ter ao menos um item. |
"""

GUIDELINES = """# Guidelines

## Padrões de código

| Aspecto | Regra | Ferramenta / origem |
| ------- | ----- | ------------------- |
| Formatação | Prettier, 120 colunas | `.prettierrc` |
| Design system | Só componentes do design system | CLAUDE.md › Design system |
| Idioma | Identificadores em português | AGENTS.md › Language |

## Regras de segurança

- Todo payload é validado na borda (CLAUDE.md › API layer).
- Segredos só no cofre.
"""

CARD = """---
documento: jira
chave: NN-7
criado_em: 2026-09-01
atualizado_em: 2026-09-02
---

# NN-7 - Fechamento com desconto

## Metadados

| Campo | Valor |
| ----- | ----- |
| Chave | NN-7 |
| Tipo | Story |

## Resumo

O total do fechamento deve considerar o desconto.

## Descrição do card

""" + "\n".join(f"Parágrafo {i} da descrição, com a regra e o exemplo numérico do card." for i in range(40)) + """

## Critérios de aceite

- [ ] Total com desconto no fechamento. (Jira)
- [ ] Pedido sem desconto não muda. (Jira)

## Informações do prompt

""" + "\n".join(f"- Informação {i} trazida pelo usuário no prompt." for i in range(30)) + """

## Enriquecimento pelo código

### Arquivos e componentes relacionados
- `modules/orders/usecases/close.go` - calcula o total

### Riscos técnicos
- O total alimenta os juros.

## Dependências e vínculos

- Nenhum

## Lacunas e dúvidas

- O desconto entra antes ou depois do frete?

## Histórico de coleta

- 2026-09-01 - criado
"""


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    return path


def run(fn, argv, env=NO_TOOL):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, env), redirect_stdout(out), redirect_stderr(err):
        try:
            rc = fn(argv)
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue(), err.getvalue()


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-ctx-")
        self.base = os.path.join(self.tmp, "artifacts")
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        con = os.path.join(self.base, "svc", "Constitution")
        write(os.path.join(con, "architecture.md"), ARCHITECTURE)
        write(os.path.join(con, "business.md"), BUSINESS)
        write(os.path.join(con, "guidelines.md"), GUIDELINES)
        self.card = write(os.path.join(con, "jira", "nn-7.md"), CARD)

    def digest(self, phase, *extra, env=NO_TOOL):
        return run(vc.main, ["--digest", phase, "--root", self.repo, "--base", self.base, "--project", "svc", *extra], env)


class CardBriefTest(Env):
    def test_brief_keeps_criteria_and_leaves_the_rest_in_the_file(self):
        rc, out, _ = run(vj.main, [self.card, "--brief"])
        self.assertEqual(rc, 0)
        self.assertIn("# NN-7 - Fechamento com desconto (brief of the card)", out)
        self.assertIn("Chave: NN-7 · Tipo: Story", out)
        for kept in ("O total do fechamento deve considerar o desconto.", "Total com desconto no fechamento.",
                     "Pedido sem desconto não muda.", "O desconto entra antes ou depois do frete?", "Informação 0 "):
            self.assertIn(kept, out)
        for left in ("Parágrafo 0 da descrição", "close.go", "O total alimenta os juros.", "2026-09-01 - criado"):
            self.assertNotIn(left, out)
        self.assertIn("- Descrição do card: 40 line(s)", out)
        self.assertIn("- Enriquecimento pelo código:", out)
        self.assertLess(len(out), len(CARD) // 2)

    def test_limit_cuts_only_the_capped_sections(self):
        rc, out, _ = run(vj.main, [self.card, "--brief", "--max-chars", "600"])
        self.assertEqual(rc, 0)
        self.assertIn("Pedido sem desconto não muda.", out)        # criteria: never cut
        self.assertNotIn("Informação 29 ", out)
        self.assertIn('line(s) left in the file: --section "Informações do prompt")', out)

    def test_section_in_full_by_either_name_and_subsection(self):
        rc, out, _ = run(vj.main, [self.card, "--section", "Card description"])
        self.assertEqual(rc, 0)
        self.assertIn("## Descrição do card", out)
        self.assertIn("Parágrafo 39 da descrição", out)
        self.assertNotIn("Critérios de aceite", out)
        rc, out, _ = run(vj.main, [self.card, "--section", "Riscos técnicos,Lacunas e dúvidas"])
        self.assertEqual(rc, 0)
        self.assertIn("O total alimenta os juros.", out)
        self.assertIn("O desconto entra antes ou depois do frete?", out)
        self.assertNotIn("close.go", out)

    def test_unknown_section_is_a_usage_error(self):
        rc, _, err = run(vj.main, [self.card, "--section", "Nada"])
        self.assertEqual(rc, 2)
        self.assertIn("section(s) not found", err)

    def test_the_gate_is_unchanged_without_the_flags(self):
        rc, out, _ = run(vj.main, [self.card, "--language", "pt"])
        self.assertEqual(rc, 0, out)


class DigestAreaTest(Env):
    def test_area_keeps_its_items_and_lists_the_others(self):
        rc, out, _ = self.digest("specify", "--area", "modules/orders/usecases/close.go")
        self.assertEqual(rc, 0)
        self.assertIn("| `modules/orders` | Pedidos e fechamento", out)
        self.assertNotIn("| `modules/billing` | Cobrança e faturas", out)
        self.assertNotIn("| `pkg/integrations/*` |", out)
        self.assertIn("| Fila | Mensageria assíncrona", out)                   # cites no path: kept
        self.assertIn("flowchart LR", out)                                     # the diagram is one piece
        self.assertIn("- `modules/orders/usecases` depende de", out)
        self.assertIn("- `modules/billing` nunca importa `modules/orders`.", out)  # cites the area too
        self.assertIn("- Use cases não dependem de handlers.", out)
        self.assertIn("2 item(s) outside the area of the feature omitted", out)
        self.assertIn("`modules/billing`, `pkg/integrations/*`", out)
        self.assertIn("BR-001", out)                                           # the other sections come out whole

    def test_parent_folder_and_several_areas(self):
        _, out, _ = self.digest("specify", "--area", "modules")
        self.assertIn("| `modules/billing` |", out)
        self.assertNotIn("| `pkg/integrations/*` |", out)
        _, out, _ = self.digest("specify", "--area", "modules/billing, pkg\\integrations\\stripe")
        self.assertIn("| `modules/billing` |", out)
        self.assertIn("| `pkg/integrations/*` |", out)
        self.assertNotIn("| `modules/orders` | Pedidos", out)

    def test_area_that_matches_nothing_leaves_the_section_whole(self):
        _, full, _ = self.digest("specify")
        _, out, _ = self.digest("specify", "--area", "does/not/exist")
        self.assertEqual(out, full)
        self.assertNotIn("omitted", out)

    def test_plan_cuts_inside_the_whole_document(self):
        _, out, _ = self.digest("plan", "--area", "modules/orders")
        self.assertIn("## architecture.md (whole document)", out)
        self.assertNotIn("| `modules/billing` | Cobrança e faturas", out)
        self.assertIn("## Dependências permitidas e proibidas", out)
        self.assertIn("outside the area of the feature omitted", out)

    def test_all_prints_everything(self):
        _, full, _ = self.digest("specify")
        _, out, _ = self.digest("specify", "--area", "modules/orders", "--all")
        self.assertEqual(out, full)


class DigestInstructionFileTest(Env):
    def test_without_a_known_tool_nothing_is_omitted(self):
        write(os.path.join(self.repo, "CLAUDE.md"), "# rules\n")
        _, out, _ = self.digest("execute")
        self.assertIn("| Design system |", out)
        self.assertNotIn("omitted", out)

    def test_claude_code_leaves_the_rules_of_claude_md_to_it(self):
        write(os.path.join(self.repo, "CLAUDE.md"), "# rules\n")
        write(os.path.join(self.repo, "AGENTS.md"), "# rules\n")
        _, out, _ = self.digest("execute", env=CLAUDE)
        self.assertNotIn("| Design system |", out)
        self.assertIn("Todo payload é validado na borda", out)                       # security is never left to another file
        self.assertIn("| Idioma | Identificadores em português | AGENTS.md", out)   # AGENTS.md is not loaded by itself
        self.assertIn("| Formatação |", out)
        self.assertIn("- Segredos só no cofre.", out)
        self.assertIn("1 rule(s) omitted: they come from CLAUDE.md", out)
        self.assertIn("Design system", out.split("rule(s) omitted")[1])

    def test_agents_md_imported_by_claude_md_counts_as_loaded(self):
        write(os.path.join(self.repo, "CLAUDE.md"), "See the rules:\n@AGENTS.md\n")
        write(os.path.join(self.repo, "AGENTS.md"), "# rules\n")
        self.assertEqual(vc.loaded_instruction_files(self.repo, CLAUDE), ["AGENTS.md", "CLAUDE.md"])
        _, out, _ = self.digest("execute", env=CLAUDE)
        self.assertNotIn("| Idioma |", out)

    def test_missing_file_and_codex(self):
        self.assertEqual(vc.loaded_instruction_files(self.repo, CLAUDE), [])     # cited, but not in the repository
        write(os.path.join(self.repo, "AGENTS.md"), "# rules\n")
        write(os.path.join(self.repo, "CLAUDE.md"), "# rules\n")
        self.assertEqual(vc.loaded_instruction_files(self.repo, dict(NO_TOOL, CODEX_THREAD_ID="thr_1")), ["AGENTS.md"])

    def test_all_prints_the_rules(self):
        write(os.path.join(self.repo, "CLAUDE.md"), "# rules\n")
        _, out, _ = self.digest("execute", "--all", env=CLAUDE)
        self.assertIn("| Design system |", out)


class ConstitutionReuseStatsTest(unittest.TestCase):
    def test_classification(self):
        nav = stats.nav_class
        self.assertEqual(nav("Bash", {"command": "python3 x/scripts/validate_constitution.py --digest execute --company a"}), ["k", "execute"])
        self.assertIsNone(nav("Bash", {"command": "python3 x/scripts/validate_constitution.py --plan"}))
        self.assertEqual(nav("Read", {"file_path": "C:\\repo\\package.json"}), ["c", "package.json"])
        self.assertEqual(nav("Read", {"file_path": "/repo/.github/workflows/ci.yml"}), ["c", "workflows/ci.yml"])
        self.assertEqual(nav("Bash", {"command": "grep -n lint package.json"}), ["c", "package.json"])
        self.assertIsNone(nav("Read", {"file_path": "/repo/config/app.yml"}))
        self.assertIsNone(nav("Bash", {"command": "npm run lint"}))
        self.assertEqual(nav("Read", {"file_path": "/repo/src/a.go"})[0], "r")   # code reading is what it was

    def test_sources_after_the_digest_per_thread(self):
        rows = [(1, "c", 3600, "go.mod", "main"),        # before the digest: not a re-read
                (2, "k", 7200, "execute", "main"),
                (3, "c", 3600, "go.mod", "main"),
                (4, "k", 7200, "execute", "main"),       # same phase again in the same thread
                (5, "k", 7200, "resume", "main"),        # another phase: not a repeat
                (6, "c", 360, "Makefile", "a1"),         # the subagent has not loaded its digest yet
                (7, "k", 720, "execute", "a1"),
                (8, "c", 360, "Makefile", "a1"),
                (9, "r", 360, "src/a.go", "a1")]
        got = stats.summarize_reading(rows, lambda ts: "execute" if ts < 8 else "validation",
                                      lambda o: "main" if o == "main" else "phase-batch-worker")
        con = got["constitution"]
        self.assertEqual(got["digest"], {"calls": 4, "tokens": 6200})
        self.assertEqual(con["digest_repeats"], {"calls": 1, "tokens": 2000})
        self.assertEqual(con["sources_after_digest"], {"calls": 2, "tokens": 1100})
        self.assertEqual(con["by_agent"], [{"agent": "main", "calls": 1, "tokens": 1000},
                                           {"agent": "phase-batch-worker", "calls": 1, "tokens": 100}])
        self.assertEqual(con["by_stage"], [{"stage": "execute", "calls": 1, "tokens": 1000},
                                           {"stage": "validation", "calls": 1, "tokens": 100}])
        self.assertEqual(got["navigation"], {"calls": 1, "tokens": 100})          # only the code Read

    def test_merge_adds_up_and_accepts_a_run_without_the_counter(self):
        rows = [(1, "k", 3600, "execute", "main"), (2, "c", 3600, "go.mod", "main")]
        one = stats.summarize_reading(rows, lambda ts: "execute", lambda o: o)
        old = stats.summarize_reading([(1, "r", 360, "a.go", "main")])
        del old["constitution"]
        merged = stats._merge_reading([one, one, old])
        self.assertEqual(merged["constitution"]["sources_after_digest"], {"calls": 2, "tokens": 2000})
        self.assertEqual(merged["constitution"]["by_stage"], [{"stage": "execute", "calls": 2, "tokens": 2000}])
        self.assertEqual(merged["digest"]["calls"], 2)


if __name__ == "__main__":
    unittest.main()
