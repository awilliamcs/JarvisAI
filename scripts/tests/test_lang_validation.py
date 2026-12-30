#!/usr/bin/env python3
"""Testes das duas estruturas (inglês e português) do relatório da etapa Validation (final-validation.md).

Rode, a partir de scripts/: python3 -B -m unittest tests.test_lang_validation
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lang_util  # noqa: E402
import test_validators as tv  # noqa: E402
import artifact_labels as al  # noqa: E402
import validate_validation  # noqa: E402

KIND = "final-validation"

FINAL_VALIDATION_EN = """---
created_at: 2026-11-08
updated_at: 2026-11-08
---

# Final validation of Export orders

**Verdict**: APPROVED
**Diff range**: `{init}..HEAD`
**Rounds**: 2/5
**Verifier re-run**: yes - PASS

## Request and sources

- **User request:** export the orders as CSV

## Business validation

| ID | Requested item | Source | Status | Implementation | Test |
| -- | -------------- | ------ | ------ | -------------- | ---- |
| N-01 | Export orders as CSV | card | ✅ Met | `src/a.py:1` | `tests/test_a.py:12` - `assert r.status == 201` |
| N-02 | Export as PDF | card | ➖ Out of the agreed scope | spec › Out of Scope | - |

### Delivered without being requested

None.

## Code review

### Round 1

**Findings**: High 1 · Medium 0 · Low 1

| ID | Level | Location | Principle | Resolution | Commit |
| -- | ----- | -------- | --------- | ---------- | ------ |
| R1-01 | High | `src/a.py:1` | Bug | Fixed | `{fix}` |
| R1-02 | Low | `src/a.py:1` | KISS | Discarded - the name follows the module's pattern | - |

### Round 2

**Findings**: High 0 · Medium 0 · Low 0

No findings.

## Fixes

| Commit | Source | What changed | Gate |
| ------ | ------ | ------------ | ---- |
| `{fix}` | R1-01 | handles the empty list | quick exit 0 |

## Summary

Everything that was requested is delivered; one fix in round 1.
"""

# Metade dos nomes em inglês, metade em português: o gate aceita o documento misturado.
FINAL_VALIDATION_MIXED = (
    FINAL_VALIDATION_EN
    .replace("created_at:", "criado_em:")
    .replace("**Verdict**: APPROVED", "**Veredito**: APROVADO")
    .replace("## Business validation", "## Validação de negócio")
    .replace("| Status | Implementation | Test |", "| Status | Implementação | Teste |")
    .replace("✅ Met", "✅ Atendido")
    .replace("### Round 2", "### Rodada 2")
    .replace("**Findings**: High 0 · Medium 0 · Low 0", "**Apontamentos**: Alto 0 · Medium 0 · Baixo 0")
    .replace("| Fixed |", "| Corrigido |")
    .replace("## Summary", "## Resumo")
)


class TestPairs(unittest.TestCase):
    def test_pares_sem_inconsistencia(self):
        self.assertEqual(al.problems(), [])

    def test_tipo_do_arquivo(self):
        self.assertEqual(al.kind_of("Plan/NN-1/final-validation.md"), KIND)
        self.assertEqual(al.kind_of("Plan/NN-1/final-validation_v3.md"), KIND)
        self.assertEqual(al.kind_of("Plan/NN-1/validacao-final.md"), KIND)  # nome antigo
        self.assertEqual(al.kind_of("Plan/NN-1/validacao-final_v3.md"), KIND)

    def test_valores_fixos(self):
        for en, pt in (("APPROVED", "APROVADO"), ("REJECTED", "REPROVADO"), ("Met", "Atendido"), ("Partial", "Parcial"),
                       ("Not met", "Não atendido"), ("Out of the agreed scope", "Fora do escopo acordado"),
                       ("Fixed", "Corrigido"), ("Discarded - false positive", "Descartado - false positive"),
                       ("High", "Alto"), ("Medium", "Médio"), ("Low", "Baixo")):
            self.assertEqual(al.value(en, KIND), pt)
            self.assertEqual(al.value(pt, KIND), pt)
        self.assertEqual(al.value("⚠️ Partial", KIND), "⚠️ Parcial")
        self.assertEqual(al.name("Correções", KIND, "en"), "Fixes")
        self.assertEqual(al.name("Correções", KIND, "pt-BR"), "Correções")
        self.assertEqual(al.name("APROVADO", KIND, "es"), "APPROVED")

    def test_canon_do_relatorio_em_ingles(self):
        text = al.canon(FINAL_VALIDATION_EN, KIND)
        self.assertEqual(len(text.split("\n")), len(FINAL_VALIDATION_EN.split("\n")))
        for expected in ("criado_em: 2026-11-08", "atualizado_em: 2026-11-08", "# Validação final de Export orders",
                         "**Veredito**: APROVADO", "**Intervalo do diff**: `{init}..HEAD`", "**Rodadas**: 2/5",
                         "## Pedido e fontes", "**Pedido do usuário:**", "## Validação de negócio", "| ✅ Atendido |",
                         "| ➖ Fora do escopo acordado |", "### Entregue sem ter sido pedido", "### Rodada 1", "### Rodada 2",
                         "**Apontamentos**:", "| R1-01 | Alto |", "| Corrigido |", "| Descartado - the name follows",
                         "Nenhum apontamento.", "## Correções", "| Commit | Origem | O que mudou | Gate |", "## Resumo"):
            self.assertIn(expected, text)
        self.assertEqual(al.canon(tv.VALIDACAO_OK, KIND), tv.VALIDACAO_OK)  # o relatório em português passa intacto

    def test_convert_para_ingles(self):
        text = al.convert(tv.VALIDACAO_OK, KIND, to="en")
        for expected in ("**Verdict**: APPROVED", "## Business validation", "### Round 1", "**Findings**:", "| ✅ Met |",
                         "| Fixed |", "## Fixes", "## Summary", "No findings."):
            self.assertIn(expected, text)


class TestTemplates(unittest.TestCase):
    def blocks(self, name):
        return lang_util.template_blocks(lang_util.reference(name))

    def test_template_em_ingles_tem_a_estrutura_do_portugues(self):
        en, pt = self.blocks("final-validation-template.md"), self.blocks("final-validation-template.pt-BR.md")
        self.assertEqual(len(en), 1)
        self.assertEqual(len(pt), 1)
        self.assertEqual(lang_util.structure_diff(en[0], pt[0], KIND), [])
        self.assertEqual(len(en[0].split("\n")), len(pt[0].split("\n")))

    def test_template_em_ingles_sem_sobra_de_portugues(self):
        en = self.blocks("final-validation-template.md")[0]
        self.assertEqual(lang_util.portuguese_residue(en), [])
        self.assertTrue(al.looks_english(en, KIND))
        self.assertIn("created_at: YYYY-MM-DD", en)
        self.assertNotIn("AAAA-MM-DD", en)

    def test_template_em_portugues_mantem_os_nomes_atuais(self):
        pt = self.blocks("final-validation-template.pt-BR.md")[0]
        for expected in ("criado_em: AAAA-MM-DD", "**Veredito**: [APROVADO | REPROVADO]", "## Pedido e fontes",
                         "## Validação de negócio", "### Rodada 1", "**Apontamentos**: Alto [N] · Médio [N] · Baixo [N]",
                         "## Correções", "## Resumo", "**Decisão do usuário**:"):
            self.assertIn(expected, pt)


class TestValidateValidationLanguages(tv.GitEnv):
    """validate_validation.py com o relatório na estrutura em inglês e com as duas estruturas misturadas."""

    git_feature = tv.TestValidateStateGit.git_feature

    def validation_feature(self, report=FINAL_VALIDATION_EN, name="repo"):
        repo, fdir = self.git_feature(name=name)
        self.init = tv.git(repo, "rev-list", "--max-parents=0", "HEAD")
        tv.write(os.path.join(repo, "src", "a.py"), "x = 2\n")
        self.fix = tv.commit_all(repo, "fix(a): handles the empty list\n\nRefs: NN-1")
        content = report.replace("{init}", self.init).replace("{fix}", self.fix[:7])
        tv.write(os.path.join(fdir, "final-validation.md"), content)
        tv.write(os.path.join(fdir, "gate-log.jsonl"), tv.gate_rec(level="build", exit=0, tests_total=10))
        return repo, fdir

    def run_val(self, fdir, repo, *extra):
        return tv.run_capture(validate_validation.main, [fdir, "--root", repo, *extra])

    def assert_fails(self, report, message, name="repo"):
        repo, fdir = self.validation_feature(report, name=name)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 1, out)
        self.assertIn(message, out)
        return out

    def test_relatorio_em_ingles_passa_sem_erros(self):
        repo, fdir = self.validation_feature()
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 0, out)
        # O único aviso é o mesmo do relatório em português: a rodada 1 teve um Alto e não há lição registrada.
        self.assertIn("validate_validation: 0 error(s), 1 warning(s)", out)
        self.assertIn("no lesson recorded", out)

    def test_relatorio_em_ingles_passa_encadeado(self):
        repo, fdir = self.validation_feature()
        rc, out = self.run_val(fdir, repo)
        self.assertEqual(rc, 0, out)
        self.assertIn("validate_validation: 0 error(s)", out)

    def test_relatorio_misturado_passa(self):
        repo, fdir = self.validation_feature(FINAL_VALIDATION_MIXED)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 0, out)
        self.assertIn("validate_validation: 0 error(s), 1 warning(s)", out)

    def test_relatorio_em_portugues_continua_passando(self):
        repo, fdir = self.validation_feature(tv.VALIDACAO_OK)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 0, out)
        self.assertIn("validate_validation: 0 error(s), 1 warning(s)", out)

    def test_final_de_linha_crlf(self):
        repo, fdir = self.validation_feature()
        path = os.path.join(fdir, "final-validation.md")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace("\n", "\r\n"))
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 0, out)

    def test_frontmatter_sem_data_reprova(self):
        self.assert_fails(FINAL_VALIDATION_EN.replace("updated_at: 2026-11-08\n", ""), "front matter without 'updated_at / atualizado_em: YYYY-MM-DD'")

    def test_veredito_ausente_placeholder_ou_rejected_reprova(self):
        self.assert_fails(FINAL_VALIDATION_EN.replace("**Verdict**: APPROVED\n", ""), "without the canonical line '**Verdict / Veredito**", "r1")
        self.assert_fails(FINAL_VALIDATION_EN.replace("**Verdict**: APPROVED", "**Verdict**: [APPROVED | REJECTED]"),
                          "is still a placeholder or ambiguous", "r2")
        self.assert_fails(FINAL_VALIDATION_EN.replace("**Verdict**: APPROVED", "**Verdict**: REJECTED"), "verdict REJECTED / REPROVADO", "r3")

    def test_intervalo_do_diff_ausente_reprova(self):
        self.assert_fails(FINAL_VALIDATION_EN.replace("**Diff range**: `{init}..HEAD`\n", ""), "'**Diff range / Intervalo do diff**' missing or placeholder")

    def test_secao_obrigatoria_ausente_reprova(self):
        cases = (("## Request and sources", "Pedido e fontes"), ("## Business validation", "Validação de negócio"),
                 ("## Fixes", "Correções"), ("## Summary", "Resumo"))
        for i, (heading, title) in enumerate(cases):
            with self.subTest(heading=heading):
                self.assert_fails(FINAL_VALIDATION_EN.replace(heading, "## Other"), f"section '## {heading[3:]} / {title}' missing", f"r{i}")

    def test_secao_so_com_placeholder_reprova(self):
        bad = FINAL_VALIDATION_EN.replace("Everything that was requested is delivered; one fix in round 1.", "[2-4 sentences]")
        self.assert_fails(bad, "section '## Summary / Resumo' empty or with only a placeholder")

    def test_item_de_negocio_fora_de_atendido_reprova(self):
        row = "| ✅ Met | `src/a.py:1` | `tests/test_a.py:12` - `assert r.status == 201` |"
        self.assert_fails(FINAL_VALIDATION_EN.replace(row, "| ⚠️ Partial | - | - |"), "business item N-01 ⚠️ Partial / Parcial", "r1")
        self.assert_fails(FINAL_VALIDATION_EN.replace(row, "| Not met | - | - |"), "business item N-01 ❌ Not met / Não atendido", "r2")
        self.assert_fails(FINAL_VALIDATION_EN.replace(row, "| Met | - | - |"), "item N-01 Met / Atendido without file:line evidence", "r3")
        self.assert_fails(FINAL_VALIDATION_EN.replace(row, "| Done | `src/a.py:1` | - |"), "item N-01 without a recognised status", "r4")
        self.assert_fails(FINAL_VALIDATION_EN.replace("`src/a.py:1` | `tests/test_a.py:12`", "`src/missing.py:1` | `tests/test_a.py:12`"),
                          "item N-01 cites 'src/missing.py'", "r5")

    def test_fora_do_escopo_sem_citar_o_acordo_avisa(self):
        bad = FINAL_VALIDATION_EN.replace("| ➖ Out of the agreed scope | spec › Out of Scope | - |", "| Out of the agreed scope | - | - |")
        repo, fdir = self.validation_feature(bad)
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  NN-1: item N-02 Out of the agreed scope / Fora do escopo acordado without citing where it was agreed", out)

    def test_rodadas_e_contagem(self):
        no_round = FINAL_VALIDATION_EN.replace("### Round 1", "### First pass").replace("### Round 2", "### Second pass")
        self.assert_fails(no_round, "Code review with no '### Round / Rodada N'", "r1")
        self.assert_fails(FINAL_VALIDATION_EN.replace("**Findings**: High 0 · Medium 0 · Low 0", "Clean."),
                          "Round / Rodada 2 without the line '**Findings / Apontamentos**", "r2")
        self.assert_fails(FINAL_VALIDATION_EN.replace("**Findings**: High 0 · Medium 0 · Low 0", "**Findings**: High 0 · Medium 1 · Low 0"),
                          "the last round (Round / Rodada 2) has High / Alto 0 · Medium / Médio 1", "r3")

    def test_mais_de_cinco_rodadas_e_decisao_do_usuario(self):
        extra = "\n".join(f"### Round {n}\n\n**Findings**: High 0 · Medium 0 · Low 0\n" for n in (3, 4, 5, 6))
        bad = FINAL_VALIDATION_EN.replace("## Fixes", extra + "\n## Fixes")
        self.assert_fails(bad, "6 code review rounds - the maximum is 5", "r1")
        self.assert_fails(bad.replace("**Rounds**: 2/5", "**Rounds**: 6/5\n**User decision**: none"), "6 code review rounds", "r2")
        ok = bad.replace("**Rounds**: 2/5", "**Rounds**: 6/5\n**User decision**: sixth round authorized by the user on 2026-11-08")
        repo, fdir = self.validation_feature(ok, name="r3")
        rc, out = self.run_val(fdir, repo, "--no-chain")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  NN-1: 6 code review rounds", out)

    def test_resolucao_dos_apontamentos(self):
        fixed = "| R1-01 | High | `src/a.py:1` | Bug | Fixed | `{fix}` |"
        discarded = "| R1-02 | Low | `src/a.py:1` | KISS | Discarded - the name follows the module's pattern | - |"
        self.assert_fails(FINAL_VALIDATION_EN.replace(discarded, "| R1-02 | Low | `src/a.py:1` | KISS | Open | - |"),
                          "finding R1-02 without a resolution", "r1")
        self.assert_fails(FINAL_VALIDATION_EN.replace(discarded, "| R1-02 | Low | `src/a.py:1` | KISS | Discarded | - |"),
                          "finding R1-02 discarded without a reason", "r2")
        self.assert_fails(FINAL_VALIDATION_EN.replace(fixed, "| R1-01 | High | `src/a.py:1` | Bug | Fixed | - |"),
                          "finding R1-01 'Fixed / Corrigido' without the hash of the fix commit", "r3")
        high = FINAL_VALIDATION_EN.replace(fixed, "| R1-01 | High | `src/a.py:1` | Bug | Discarded - false positive | - |")
        self.assert_fails(high, "High / Alto finding R1-01 discarded without 'approved by the user / aprovado pelo usuário'", "r4")
        ok = high.replace("Discarded - false positive", "Discarded - false positive, approved by the user")
        repo, fdir = self.validation_feature(ok, name="r5")
        self.assertEqual(self.run_val(fdir, repo, "--no-chain")[0], 0)

    def test_decisao_autonoma_so_com_autonomous(self):
        fixed = "| R1-01 | High | `src/a.py:1` | Bug | Fixed | `{fix}` |"
        risk = FINAL_VALIDATION_EN.replace(fixed, "| R1-01 | High | `src/a.py:1` | Bug | Discarded - accepted risk "
                                                  "(autonomous): the fix needs a schema change | - |")
        self.assert_fails(risk, "High / Alto finding R1-01 discarded without", "a1")
        repo, fdir = self.validation_feature(risk, name="a2")
        rc, out = self.run_val(fdir, repo, "--no-chain", "--autonomous")
        self.assertEqual(rc, 0, out)
        extra = "\n".join(f"### Round {n}\n\n**Findings**: High 0 · Medium 0 · Low 0\n" for n in (3, 4, 5, 6))
        rounds = FINAL_VALIDATION_EN.replace("## Fixes", extra + "\n## Fixes").replace(
            "**Rounds**: 2/5", "**Rounds**: 6/5\n**User decision**: autonomous - sixth round, the finding was close to fixed")
        self.assert_fails(rounds, "is a decision of the agent", "a3")
        repo, fdir = self.validation_feature(rounds, name="a4")
        rc, out = self.run_val(fdir, repo, "--no-chain", "--autonomous")
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN  NN-1: 6 code review rounds", out)

    def test_commit_fora_do_intervalo_reprova(self):
        self.assert_fails(FINAL_VALIDATION_EN.replace("| `{fix}` | R1-01 |", "| `deadbee` | R1-01 |"),
                          "the commit deadbee cited in the report is not a commit of the range")


if __name__ == "__main__":
    unittest.main()
