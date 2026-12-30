"""Agente de pull request da empresa (custom_agents.pull_request): o frontmatter (branch, targets) e o corpo (regras do
texto) vencem a configuração (pr, sdlc.pr, worktree.branch, sdlc.branch); um agente inválido ou ausente para o fluxo."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)

import jarvis_company as jc  # noqa: E402
import open_pr  # noqa: E402
import pr_agent  # noqa: E402
import pr_settings  # noqa: E402
import worktree  # noqa: E402

AGENT = """---
name: acme-pr
description: regras  # comentário
branch: "feature/{key}"
targets:
  - base: qa
    labels: [qa]
  - { base: hml, labels: [hml], reviewers: [ana, acme/hml-team] }
  - base: main
    draft: true
    title: "[PRD] {title}"
    labels:
      - prd
      - release
---
# Regras
Título `[KEY] descrição`.
"""


class ParseTest(unittest.TestCase):
    def test_frontmatter_e_corpo(self):
        a = pr_agent.parse(AGENT)
        self.assertEqual(a["errors"], [])
        self.assertEqual((a["name"], a["branch"]), ("acme-pr", "feature/{key}"))
        self.assertEqual([t["base"] for t in a["targets"]], ["qa", "hml", "main"])
        self.assertEqual(a["targets"][1]["reviewers"], ["ana"])
        self.assertEqual(a["targets"][1]["team_reviewers"], ["hml-team"])
        self.assertEqual((a["targets"][2]["draft"], a["targets"][2]["title"], a["targets"][2]["labels"]),
                         (True, "[PRD] {title}", ["prd", "release"]))
        self.assertIsNone(a["targets"][0]["draft"])
        self.assertTrue(a["rules"].startswith("# Regras"))

    def test_alvo_unico_no_topo(self):
        a = pr_agent.parse("---\nbase: develop\nlabels: x\ndraft: false\n---\ncorpo\n")
        self.assertEqual([(t["base"], t["labels"], t["draft"]) for t in a["targets"]], [("develop", ["x"], False)])

    def test_sem_frontmatter_so_regras(self):
        a = pr_agent.parse("# Só o texto\n")
        self.assertEqual((a["branch"], a["targets"], a["errors"]), (None, [], []))

    def test_erros(self):
        cases = {
            "---\nbranch: main\n---\n": "has no {key}",
            "---\nbranch: \"{key}\"\ntargets:\n  - base: \"{key}\"\n---\n": "own branch",
            "---\ntargets:\n  - labels: [a]\n---\n": "has no base",
            "---\ntargets:\n  - base: qa\n    colour: red\n---\n": "unknown key",
            "---\ntargets:\n  - base: qa\n  - base: qa\n---\n": "same base",
            "---\ntargets:\n  - base: qa\n    draft: talvez\n---\n": "draft must be",
            "---\ntargets: qa\n---\n": "must be a list",
            "---\ntargets:\n  - base: qa\n   labels: [x]\n---\n": "frontmatter",
        }
        for text, expected in cases.items():
            errors = pr_agent.parse(text)["errors"]
            self.assertTrue(any(expected in e for e in errors), (text, errors))

    def test_modelo_do_setup_e_valido(self):
        a = pr_agent.load(os.path.join(ROOT, "setups", "pull-request-agent.example.md"))
        self.assertEqual(a["errors"], [])
        self.assertEqual([t["base"] for t in a["targets"]], ["qa", "hml", "main"])


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-pr-agent-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.makedirs(os.path.join(self.tmp, "agents"))
        self.write("agents/pr.md", AGENT)
        self.cfg_path = os.path.join(self.tmp, "jarvis.config.json")

    def write(self, rel, text):
        with open(os.path.join(self.tmp, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def config(self, agent="agents/pr.md", **company):
        entry = {"id": "acme", "name": "Acme", "custom_agents": {"pull_request": agent},
                 "sdlc": {"branch": "sdlc/{key}", "pr": {"base": "develop"}}, "worktree": {"branch": "wt/{key}"}}
        entry.update(company)
        cfg = {"companies": [entry]}
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        return cfg

    def test_agente_vence_a_configuracao(self):
        block = pr_settings.effective_block(self.config(pr={"base": "release"}), "acme", self.tmp)
        self.assertEqual(block["branch"], "feature/{key}")
        self.assertEqual([t["base"] for t in block["pr"]["targets"]], ["qa", "hml", "main"])
        self.assertEqual(block["pr"]["base"], "qa")
        self.assertEqual(block["pr"]["agent"]["name"], "acme-pr")
        self.assertEqual(pr_settings.agent_errors(block), [])

    def test_sem_agente_a_configuracao_decide(self):
        block = pr_settings.effective_block(self.config(agent=None, pr={"base": "release", "draft": True}), "acme", self.tmp)
        self.assertEqual((block["branch"], block["pr"]["base"], block["pr"]["draft"]), ("sdlc/{key}", "release", True))
        self.assertNotIn("agent", block["pr"])

    def test_agente_que_so_tem_regras_de_texto(self):
        self.write("agents/texto.md", "---\nname: so-texto\n---\nRegras.\n")
        block = pr_settings.effective_block(self.config(agent="agents/texto.md"), "acme", self.tmp)
        self.assertEqual((block["branch"], block["pr"]["base"]), ("sdlc/{key}", "develop"))
        self.assertEqual(block["pr"]["agent"]["name"], "so-texto")

    def test_agente_ausente_ou_invalido_para(self):
        for agent, text in (("agents/nao-existe.md", None), ("agents/ruim.md", "---\nbranch: main\n---\n")):
            if text:
                self.write(agent, text)
            block = pr_settings.effective_block(self.config(agent=agent), "acme", self.tmp)
            self.assertTrue(pr_settings.agent_errors(block), agent)
            self.assertEqual(block["branch"], "sdlc/{key}")   # nada do agente é aplicado
            with self.assertRaises(open_pr.PrError) as ctx:
                open_pr.branch_name(block, "NN-1")
            self.assertEqual(ctx.exception.result, "AGENT_INVALID")

    def test_worktree_usa_a_branch_do_agente(self):
        self.config()
        self.assertEqual(worktree.company_settings("acme", self.cfg_path)["branch"], "feature/{key}")
        self.config(agent=None)
        self.assertEqual(worktree.company_settings("acme", self.cfg_path)["branch"], "wt/{key}")
        self.write("agents/ruim.md", "---\ntargets: x\n---\n")
        self.config(agent="agents/ruim.md")
        with self.assertRaises(worktree.WorktreeError) as ctx:
            worktree.company_settings("acme", self.cfg_path)
        self.assertEqual(ctx.exception.result, "AGENT_INVALID")

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = jc.main(["--config", self.cfg_path, *argv])
        return rc, out.getvalue()

    def test_comando_e_linha_do_resolve(self):
        self.config()
        rc, out = self.cli("pr-agent", "acme")
        self.assertEqual(rc, 0, out)
        self.assertIn("target  hml", out)
        rc, out = self.cli("pr-agent", "acme", "--json")
        self.assertEqual(json.loads(out)["agent"]["branch"], "feature/{key}")
        c = jc.resolve("acme", self.cfg_path)
        self.assertEqual(c["custom_agents"]["ignored"], [])
        self.assertEqual(c["custom_agents"]["pull_request"]["name"], "acme-pr")
        self.assertIn("pull_request=acme-pr", jc.custom_agents_label(c["custom_agents"]))
        self.config(agent="agents/nao-existe.md")
        self.assertEqual(self.cli("pr-agent", "acme")[0], 3)
        self.write("agents/ruim.md", "---\nbranch: main\n---\n")
        self.config(agent="agents/ruim.md")
        self.assertEqual(self.cli("pr-agent", "acme")[0], 4)
        self.config(agent=None)
        self.assertEqual(self.cli("pr-agent", "acme")[0], 1)


class CompanyTextTest(unittest.TestCase):
    """pull-request.md pelas regras do agente: o modelo do Jarvis sai, as regras do Jarvis ficam."""

    TEXT = """---
created_at: 2026-12-30
updated_at: 2026-12-30
task: NN-1
---

# [NN-1] feat: aprovação acima do limite

## Contexto

Pedidos acima do limite esperam o gerente.

## Checklist

- [ ] Migrations revisadas
"""

    def check(self, text):
        import validate_resume as vr
        return vr.check_pr_company(text.splitlines(), ROOT, None, (), "acme-pr")

    def test_modelo_da_empresa_passa(self):
        errors, _ = self.check(self.TEXT)
        self.assertEqual(errors, [])

    def test_regras_do_jarvis_continuam(self):
        errors, _ = self.check(self.TEXT + "\nConforme a spec.md e o BR-012.\n")
        self.assertTrue(any("spec.md" in e for e in errors), errors)
        errors, _ = self.check(self.TEXT + "\nCloses #12\n")
        self.assertTrue(any("closes the issue" in e for e in errors), errors)
        errors, _ = self.check(self.TEXT.replace("# [NN-1] feat: aprovação acima do limite\n", ""))
        self.assertTrue(any("title missing" in e for e in errors), errors)
        errors, _ = self.check(self.TEXT.replace("created_at: 2026-12-30\n", ""))
        self.assertTrue(errors)

    def test_sem_agente_o_modelo_do_jarvis_recusa_checklist(self):
        import validate_resume as vr
        errors, _ = vr.check_pr(self.TEXT.splitlines(), ROOT, "HEAD~1..HEAD")
        self.assertTrue(any("Checklist" in e for e in errors), errors)

    def test_titulo_sem_frontmatter_vai_para_a_forja(self):
        self.assertEqual(open_pr.split_text(self.TEXT)[0], "[NN-1] feat: aprovação acima do limite")
        self.assertFalse(open_pr.split_text(self.TEXT)[1].startswith("---"))


class PackageTest(SettingsTest):
    def test_pacote_traz_as_regras_da_empresa(self):
        import delivery_prepare
        import types
        self.config()
        args = types.SimpleNamespace(company="acme", config=self.cfg_path, target="NN-1")
        out = []
        self.assertEqual(delivery_prepare.pr_agent_section(args, out), "acme-pr")
        text = "\n".join(out)
        self.assertIn("## Pull request rules of the company", text)
        self.assertIn("hml", text)
        self.assertIn("never asks to merge", text)
        self.config(agent=None)
        self.assertIsNone(delivery_prepare.pr_agent_section(args, []))


if __name__ == "__main__":
    unittest.main()
