#!/usr/bin/env python3
"""Testes do CI do commit publicado: ci_status.py (checks e statuses lidos do GitHub, espera, PR pronto para revisão) e a
etapa `ci` do jarvis-sdlc (PR em rascunho, rodadas de correção de um CI vermelho, CI vermelho como achado bloqueante
do review). O GitHub e a LLM são falsos.

Rode: python3 scripts/tests/test_ci_status.py
"""

import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import ci_status  # noqa: E402
import sdlc_result as sr  # noqa: E402
import sdlc_run  # noqa: E402
from test_sdlc import CARD, FakeGates, FakeTool, config  # noqa: E402
from test_sdlc_pipeline import FakeResponse  # noqa: E402
from test_validators import commit_all, git, git_repo, run_capture, write  # noqa: E402

SHA = "a" * 40
CFG = dict(ci_status.DEFAULTS, interval_s=10, appear_s=60, timeout_s=300)


def run(name, status="completed", conclusion="success", rid=1, annotations=0, summary=None):
    return {"id": rid, "name": name, "status": status, "conclusion": conclusion, "html_url": f"https://gh/run/{rid}",
            "output": {"title": None, "summary": summary, "annotations_count": annotations}}


class FakeForgeApi:
    """Responde check-runs, status, annotations, pulls e graphql; `reads` são as respostas de check-runs em ordem."""

    def __init__(self, reads, statuses=None, pulls=None, annotations=None):
        self.reads, self.statuses, self.pulls = list(reads), statuses or [], pulls or []
        self.annotations, self.calls = annotations or [], []

    def __call__(self, req, timeout=None):
        url, method = req.full_url, req.get_method()
        body = json.loads(req.data.decode("utf-8")) if req.data else None
        if url.endswith("/user"):    # identity check before a write: kept out of `calls`
            return FakeResponse({"login": "jarvis-bot"})
        if re.search(r"/repos/[^/]+/[^/?]+$", url):
            return FakeResponse({"permissions": {"push": True}})
        self.calls.append((method, url, body))
        if url.endswith("/graphql"):
            return FakeResponse({"data": {"markPullRequestReadyForReview": {"pullRequest": {"number": 8, "isDraft": False}}}})
        if "/check-runs?" in url and "/commits/" in url:
            runs = self.reads.pop(0) if len(self.reads) > 1 else self.reads[0]
            return FakeResponse({"total_count": len(runs), "check_runs": runs})
        if "/annotations" in url:
            return FakeResponse(self.annotations)
        if url.endswith("/status"):
            return FakeResponse({"state": "pending" if not self.statuses else "success", "statuses": self.statuses})
        if "/pulls?" in url:
            return FakeResponse(self.pulls)
        raise AssertionError(url)


def forge(api):
    return ci_status.Forge("github.com", "acme", "loja", "tok", api)


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


class VerdictTest(unittest.TestCase):
    def test_verde_vermelho_pendente_e_nenhum(self):
        self.assertEqual(ci_status.verdict([]), "NONE")
        self.assertEqual(ci_status.verdict(ci_status.read_checks(forge(FakeForgeApi([[run("test")]])), SHA)), "GREEN")
        reds = [run("test"), run("lint", conclusion="failure", rid=2)]
        self.assertEqual(ci_status.verdict(ci_status.read_checks(forge(FakeForgeApi([reds])), SHA)), "RED")
        mixed = [run("lint", conclusion="failure"), run("test", status="in_progress", conclusion=None, rid=2)]
        self.assertEqual(ci_status.verdict(ci_status.read_checks(forge(FakeForgeApi([mixed])), SHA)), "PENDING")
        skipped = [run("deploy", conclusion="skipped"), run("test", rid=2)]
        self.assertEqual(ci_status.verdict(ci_status.read_checks(forge(FakeForgeApi([skipped])), SHA)), "GREEN")

    def test_status_de_outro_ci_e_ignorados(self):
        api = FakeForgeApi([[run("test")]], statuses=[{"context": "jenkins", "state": "error", "target_url": "https://j"},
                                                      {"context": "codecov/patch", "state": "failure"}])
        items = ci_status.read_checks(forge(api), SHA, ["codecov/*"])
        self.assertEqual([i["name"] for i in items], ["test", "jenkins"])
        self.assertEqual(ci_status.verdict(items), "RED")

    def test_status_combinado_sem_status_nao_e_pendente(self):
        self.assertEqual(ci_status.read_checks(forge(FakeForgeApi([[]])), SHA), [])

    def test_anotacoes_das_falhas_entram_na_descricao(self):
        api = FakeForgeApi([[run("lint", conclusion="failure", annotations=1, summary="1 error")]],
                           annotations=[{"path": "src/a.ts", "start_line": 3, "annotation_level": "failure", "message": "no-unused-vars"}])
        f = forge(api)
        items = ci_status.add_annotations(f, ci_status.read_checks(f, SHA))
        text = "\n".join(ci_status.describe(items))
        self.assertIn("RED   lint (failure) https://gh/run/1", text)
        self.assertIn("1 error", text)
        self.assertIn("src/a.ts:3 no-unused-vars", text)


class WaitTest(unittest.TestCase):
    def test_espera_ate_terminar(self):
        clock = Clock()
        api = FakeForgeApi([[run("test", status="queued", conclusion=None)], [run("test", status="in_progress", conclusion=None)],
                            [run("test")]])
        found, _ = ci_status.wait(forge(api), SHA, CFG, clock.sleep, clock.now, log=lambda *_: None)
        self.assertEqual((found, clock.t), ("GREEN", 20))

    def test_sem_check_depois_do_prazo_de_aparecer_e_none(self):
        clock = Clock()
        found, _ = ci_status.wait(forge(FakeForgeApi([[]])), SHA, CFG, clock.sleep, clock.now)
        self.assertEqual((found, clock.t), ("NONE", 60))

    def test_check_que_aparece_tarde_e_esperado(self):
        clock = Clock()
        api = FakeForgeApi([[], [], [run("test", status="queued", conclusion=None)], [run("test", conclusion="failure")]])
        self.assertEqual(ci_status.wait(forge(api), SHA, CFG, clock.sleep, clock.now, log=lambda *_: None)[0], "RED")

    def test_ainda_rodando_no_fim_do_prazo_e_pending(self):
        clock = Clock()
        api = FakeForgeApi([[run("test", status="in_progress", conclusion=None)]])
        found, _ = ci_status.wait(forge(api), SHA, CFG, clock.sleep, clock.now, log=lambda *_: None)
        self.assertEqual((found, clock.t), ("PENDING", 300))


class ReadyTest(unittest.TestCase):
    def test_rascunho_vira_pronto_pelo_graphql(self):
        api = FakeForgeApi([[]], pulls=[{"number": 8, "draft": True, "node_id": "PR_x", "html_url": "https://gh/pull/8"}])
        self.assertEqual(ci_status.mark_ready(forge(api), "feature/NN-1"), ("READY", "https://gh/pull/8"))
        method, url, body = api.calls[-1]
        self.assertEqual((method, url), ("POST", "https://api.github.com/graphql"))
        self.assertEqual(body["variables"], {"id": "PR_x"})
        self.assertIn("markPullRequestReadyForReview", body["query"])

    def test_ja_pronto_e_sem_pr(self):
        api = FakeForgeApi([[]], pulls=[{"number": 8, "draft": False, "html_url": "u"}])
        self.assertEqual(ci_status.mark_ready(forge(api), "b")[0], "ALREADY")
        self.assertEqual(ci_status.mark_ready(forge(FakeForgeApi([[]])), "b")[0], "NO_PR")


class SettingsAndTokenTest(unittest.TestCase):
    def test_padroes_e_valores(self):
        self.assertEqual(ci_status.settings(None), ci_status.DEFAULTS)
        s = ci_status.settings({"enabled": False, "timeout_s": "60", "max_rounds": 0, "required": True, "ignore": ["x/*", ""]})
        self.assertEqual((s["enabled"], s["timeout_s"], s["max_rounds"], s["required"], s["ignore"]), (False, 60, 2, True, ["x/*"]))

    def test_nunca_o_login_do_gh_nem_o_generico_fora_de_ci(self):
        class Out:
            returncode, stdout = 0, "gho_cli\n"
        self.assertEqual(ci_status.token_for({}, "acme", "github.com", env={}, run=lambda *a, **k: Out()), "")
        self.assertEqual(ci_status.token_for({}, "acme", "github.com", env={"GITHUB_TOKEN": "g"}), "")
        self.assertEqual(ci_status.token_for({}, "acme", "github.com", env={"GITHUB_TOKEN": "g", "CI": "1"}), "g")
        self.assertEqual(ci_status.token_for({}, "acme", "github.com", env={"JARVIS_GITHUB_TOKEN_ACME": "t"}), "t")


class MainTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = self._tmp.name
        self.repo = git_repo(tmp, "loja")
        git(self.repo, "remote", "add", "origin", "https://github.com/acme/loja.git")
        git(self.repo, "checkout", "-q", "-b", "feature/NN-1")
        write(os.path.join(self.repo, "a.txt"), "1\n")
        self.head = commit_all(self.repo, "feat: a")
        self.base = os.path.join(tmp, "art")
        self.plan = os.path.join(self.base, "loja", "Plan", "NN-1")
        os.makedirs(self.plan)
        write(os.path.join(self.plan, "push.json"), json.dumps({"sha": self.head, "branch": "feature/NN-1"}))
        self.cfg = os.path.join(tmp, "jarvis.config.json")
        write(self.cfg, json.dumps({"companies": [{"id": "acme", "ci": {"appear_s": 0, "interval_s": 1, "timeout_s": 0}}]}))

    def main(self, api, *argv):
        clock = Clock()
        return run_capture(lambda a: ci_status.main(a, opener=api, sleep=clock.sleep, now=clock.now,
                                                    env={"JARVIS_GITHUB_TOKEN_ACME": "tok"}),
                           list(argv) + ["NN-1", "--company", "acme", "--root", self.repo, "--base", self.base,
                                         "--project", "loja", "--config", self.cfg])

    def test_vermelho_grava_o_status_e_sai_com_1(self):
        api = FakeForgeApi([[run("lint", conclusion="failure"), run("test", rid=2)]])
        rc, out = self.main(api, "wait")
        self.assertEqual(rc, 1, out)
        self.assertIn(f"result=RED sha={self.head[:12]} checks=2 failed=1", out)
        self.assertIn(f"/commits/{self.head}/check-runs", api.calls[0][1])  # o commit publicado, não um palpite
        data = ci_status.read_status(self.plan)
        self.assertEqual((data["sha"], data["verdict"], len(data["checks"])), (self.head, "RED", 2))

    def test_sem_check_e_none(self):
        rc, out = self.main(FakeForgeApi([[]]), "wait")
        self.assertEqual(rc, 5, out)
        self.assertIn("result=NONE", out)

    def test_forja_que_nao_e_github(self):
        git(self.repo, "remote", "set-url", "origin", "https://gitlab.com/acme/loja.git")
        rc, out = run_capture(lambda a: ci_status.main(a, env={"GITHUB_TOKEN": "t"}),
                              ["status", "NN-1", "--company", "acme", "--root", self.repo, "--config", self.cfg])
        self.assertEqual(rc, 3)
        self.assertIn("result=UNSUPPORTED", out)


# --------------------------------------------------------------------------- the `ci` stage of jarvis-sdlc

class CiGates(FakeGates):
    """Gates falsos; ci_status.py responde, em ordem, o que `ci` manda (wait) e READY no ready."""

    def __init__(self, ci=()):
        super().__init__()
        self.ci = list(ci)

    def __call__(self, argv, ctx):
        if argv[0] == "ci_status.py":
            self.calls.append(argv)
            if argv[1] == "ready":
                return 0, "result=READY url=https://gh/pull/8"
            word = self.ci.pop(0) if self.ci else "GREEN"
            detail = "  RED   lint (failure) https://gh/run/1\n        src/a.ts:3 no-unused-vars\n" if word == "RED" else ""
            return ci_status.EXIT.get(word, 3), f"{detail}result={word} sha=abc checks=2"
        return super().__call__(argv, ctx)


class CiStageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        self.comments = []

    def make(self, ci=(), cfg=None, script=None, applies=True):
        ctx = sdlc_run.Context("NN-1", "acme", self.tmp.name, self.dir, cfg=cfg or config(), tool="claude")
        self.tool, self.gates = FakeTool(script), CiGates(ci)
        return sdlc_run.Orchestrator(ctx, agent=self.tool, gate=self.gates, out=lambda *_: None, jira=lambda *a, **k: None,
                                     acceptance=lambda c: False, ci=lambda c: applies, comment=self.comments.append)

    def developed(self, orch):
        orch.plan()
        orch.approve("Maria Souza", "https://x/p1")
        return orch.run(CARD)

    def ci_calls(self):
        return [c[1] for c in self.gates.calls if c[0] == "ci_status.py"]

    def test_verde_marca_o_pull_request_pronto(self):
        orch = self.make(["GREEN"])
        self.assertEqual(self.developed(orch), 0)
        result = sr.load(self.dir)
        ci = sr.stage_entry(result, "ci")
        self.assertEqual((ci["status"], [r["result"] for r in ci["rounds"]]), ("done", ["GREEN"]))
        self.assertIn("READY", ci["summary"])
        self.assertEqual(self.ci_calls(), ["wait", "ready"])
        names = [s["name"] for s in result["stages"]]
        self.assertLess(names.index("pr"), names.index("ci"))

    def test_vermelho_volta_para_correcao_push_e_nova_leitura(self):
        orch = self.make(["RED", "GREEN"])
        self.assertEqual(self.developed(orch), 0)
        result = sr.load(self.dir)
        self.assertEqual([s["name"] for s in result["stages"]][-3:], ["ci", "ci-fix-1", "push-c1"])
        fix_prompt = self.tool.prompts[self.tool.calls.index("fix")]
        self.assertIn("CI checks to fix (round 1)", fix_prompt)
        self.assertIn("src/a.ts:3 no-unused-vars", fix_prompt)
        self.assertIn("Never change the CI configuration", fix_prompt)
        self.assertEqual(self.ci_calls(), ["wait", "wait", "ready"])
        scripts = [g[0] for g in self.gates.calls]
        self.assertLess(scripts.index("validate_validation.py", scripts.index("open_pr.py")),
                        len(scripts) - 1 - scripts[::-1].index("push_feature.py"))  # a correção passa no gate e é publicada

    def test_vermelho_depois_das_rodadas_chama_uma_pessoa_e_proceed_entrega(self):
        cfg = config(run_decisions="ask")
        cfg["companies"][0]["ci"] = {"max_rounds": 1}
        orch = self.make(["RED", "RED"], cfg=cfg)
        self.assertEqual(self.developed(orch), 10)
        result = sr.load(self.dir)
        self.assertEqual((result["status"], result["stop"]), (sr.NEEDS_INPUT, "ci-red"))
        self.assertIn("no-unused-vars", result["question"]["text"])
        self.assertEqual(self.tool.calls.count("fix"), 1)
        orch.answer("proceed - a person looks at the lint", by="João Lima")
        self.assertEqual(orch.resume(), 0)
        ci = sr.stage_entry(sr.load(self.dir), "ci")
        self.assertEqual((ci["status"], ci["accepted_by"]), ("done", "João Lima"))
        self.assertEqual(self.tool.calls.count("fix"), 1)
        self.assertEqual(self.ci_calls()[-1], "ready")

    def test_resposta_comum_compra_mais_uma_rodada(self):
        cfg = config(run_decisions="ask")
        cfg["companies"][0]["ci"] = {"max_rounds": 1}
        orch = self.make(["RED", "RED", "GREEN"], cfg=cfg)
        self.assertEqual(self.developed(orch), 10)
        orch.answer("try once more", by="João Lima")
        self.assertEqual(orch.resume(), 0)
        self.assertEqual(self.tool.calls.count("fix"), 2)
        self.assertEqual([s["name"] for s in sr.load(self.dir)["stages"]][-2:], ["ci-fix-2", "push-c2"])

    def test_sem_ci_entrega_e_obrigatorio_pergunta(self):
        orch = self.make(["NONE"])
        self.assertEqual(self.developed(orch), 0)
        self.assertIn("runs none", sr.stage_entry(sr.load(self.dir), "ci")["summary"])
        self.tmp.cleanup()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "Plan", "NN-1", "sdlc")
        cfg = config()
        cfg["companies"][0]["ci"] = {"required": True}
        orch = self.make(["NONE"], cfg=cfg)
        self.assertEqual(self.developed(orch), 10)
        self.assertEqual(sr.load(self.dir)["stop"], "ci-none")

    def test_ainda_rodando_pergunta_e_a_resposta_espera_de_novo(self):
        orch = self.make(["PENDING", "GREEN"], cfg=config(run_decisions="ask"))
        self.assertEqual(self.developed(orch), 10)
        self.assertEqual(sr.load(self.dir)["stop"], "ci-pending")
        orch.answer("wait", by="Ana")
        self.assertEqual(orch.resume(), 0)
        self.assertEqual(self.ci_calls(), ["wait", "wait", "ready"])

    def test_desligado_ou_outra_forja_pula(self):
        orch = self.make(applies=False)
        self.assertEqual(self.developed(orch), 0)
        self.assertEqual(sr.stage_entry(sr.load(self.dir), "ci")["status"], "skipped")
        self.assertEqual(self.ci_calls(), [])

    def test_ci_vermelho_no_review_e_achado_bloqueante(self):
        orch = self.make(["GREEN", "RED", "GREEN"],
                         script={"review": [{"status": "done", "summary": "ok", "findings": []},
                                            {"status": "done", "summary": "ok", "findings": []}]})
        self.assertEqual(self.developed(orch), 0)
        before = len(self.tool.calls)
        self.assertEqual(orch.review(), 0)
        self.assertEqual(self.tool.calls[before:], ["review", "fix", "review"])
        rounds = sr.load(self.dir)["review"]["rounds"]
        self.assertEqual(rounds[0]["blocking"], 1)
        self.assertEqual(rounds[0]["findings"][0]["file"], "CI")
        self.assertIn("lint (failure)", rounds[0]["findings"][0]["title"])
        self.assertIn("src/a.ts:3 no-unused-vars", self.tool.prompts[before + 1])

    def test_rodada_de_correcao_de_ci_conta_como_autora(self):
        self.assertTrue(sdlc_run.AUTHOR_ROUNDS.match("ci-fix-2"))


class ConfigApplyTest(unittest.TestCase):
    def test_ci_applies_pelo_bloco_e_pela_forja(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = git_repo(tmp)
            git(repo, "remote", "add", "origin", "https://github.com/acme/loja.git")
            ctx = sdlc_run.Context("NN-1", "acme", repo, os.path.join(tmp, "sdlc"), cfg=config(), tool="claude")
            self.assertTrue(sdlc_run.ci_applies(ctx))
            off = config()
            off["companies"][0]["ci"] = {"enabled": False}
            self.assertFalse(sdlc_run.ci_applies(sdlc_run.Context("NN-1", "acme", repo, os.path.join(tmp, "s"), cfg=off, tool="claude")))
            git(repo, "remote", "set-url", "origin", "https://gitlab.com/acme/loja.git")
            self.assertFalse(sdlc_run.ci_applies(ctx))


if __name__ == "__main__":
    unittest.main()
