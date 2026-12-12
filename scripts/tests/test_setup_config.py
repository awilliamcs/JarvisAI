"""Arquivo de configuração de uso: modelo das propriedades, atualização de uma instalação anterior sem perder
valores, equivalência null = ausente e escolha do arquivo de uso pelo setup."""

import copy
import importlib.util
import inspect
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
SETUPS = os.path.join(ROOT, "setups")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, SETUPS)

import config_template as ct  # noqa: E402
import jarvis_company as jc  # noqa: E402
import rtk_bridge  # noqa: E402
import jarvis_docs  # noqa: E402


def load_setup():
    spec = importlib.util.spec_from_file_location("jarvis_setup_teste", os.path.join(SETUPS, "setup.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def user_config():
    """Arquivo de uma instalação anterior: valores preenchidos, vazios e null, sem as propriedades novas."""
    return {
        "install": {"target": "claude", "scope": "user", "project_dir": "C:/IA", "enabled": True},
        "artifacts": {"dir": "C:/art", "projects_root": "", "enabled": True},
        "language": "en",
        "rtk": {"enabled": True, "exclude": ["git diff"]},
        "jev": {"enabled": False, "model": "jev-1.13.0"},
        "minha_chave": {"x": 1},
        "companies": [
            {"id": "acme", "name": "Acme", "jira": {"base_url": "https://acme.atlassian.net", "email": "a@b.c", "token": "segredo",
                                                  "store_token": True, "enabled": True, "extra": "fica"},
             "jev": {"enabled": True, "thresholds": {"spec_ready": {"act": 0.9}}}},
            {"id": "outra", "jira": {"enabled": False}},
        ],
    }


class UpgradeTest(unittest.TestCase):
    def test_preenchido_vazio_e_null_ficam_e_o_que_falta_entra(self):
        cfg = user_config()
        before = copy.deepcopy(cfg)
        added, unknown = ct.upgrade(cfg)
        # nenhum valor existente mudou (inclusive "" e listas)
        def same(old, new, path=""):
            for k, v in old.items():
                if isinstance(v, dict):
                    same(v, new[k], f"{path}{k}.")
                elif k == "companies":
                    for o, n in zip(v, new[k]):
                        same(o, n, f"{path}companies[{o.get('id')}].")
                else:
                    self.assertEqual(new[k], v, path + k)
        same(before, cfg)
        # o que faltava entrou, em todos os níveis e em cada empresa, sem valor
        self.assertIsNone(cfg["install"]["mode"])
        self.assertIsNone(cfg["stats"]["dir"])
        self.assertEqual(cfg["jev"]["thresholds"], {})
        self.assertIsNone(cfg["jev"]["base_url"])
        for c in cfg["companies"]:
            self.assertEqual(set(ct.COMPANY) - set(c), set())
            self.assertEqual(set(ct.COMPANY["jira"]) - set(c["jira"]), set())
            self.assertEqual(set(ct.COMPANY["jev"]) - set(c["jev"]), set())
        self.assertIsNone(cfg["companies"][1]["artifacts"]["dir"])
        self.assertIn("stats", added)
        self.assertIn("companies[outra].jira.token", added)
        # limiares são formato livre: não são completados nem conferidos por dentro
        self.assertEqual(cfg["companies"][0]["jev"]["thresholds"], {"spec_ready": {"act": 0.9}})
        # o que o modelo não conhece fica e é listado
        self.assertEqual(cfg["minha_chave"], {"x": 1})
        self.assertEqual(sorted(unknown), ["companies[acme].jira.extra", "minha_chave"])

    def test_segunda_execucao_nao_muda_nada(self):
        cfg = user_config()
        ct.upgrade(cfg)
        snap = json.dumps(cfg, sort_keys=True)
        added, _ = ct.upgrade(cfg)
        self.assertEqual(added, [])
        self.assertEqual(json.dumps(cfg, sort_keys=True), snap)

    def test_tipo_diferente_do_modelo_nao_e_tocado(self):
        cfg = {"stats": "C:/stats", "companies": [{"id": "x", "jira": "texto"}]}
        ct.upgrade(cfg)
        self.assertEqual(cfg["stats"], "C:/stats")
        self.assertEqual(cfg["companies"][0]["jira"], "texto")

    def test_exemplo_e_o_modelo(self):
        with open(ct.EXAMPLE_PATH, encoding="utf-8") as f:
            self.assertEqual(json.load(f), ct.template(),
                             "jarvis.config.example.json desatualizado: python setups/config_template.py --write-example")


class NullIgualAusenteTest(unittest.TestCase):
    """Acrescentar uma propriedade com null não pode mudar o comportamento das skills."""

    def test_empresas_jev_rtk_e_caminhos(self):
        minimal = {"companies": [{"id": "initech"}]}
        full = ct.template()
        full["companies"] = [dict(copy.deepcopy(ct.COMPANY), id="initech")]
        with mock.patch.dict(os.environ, {}, clear=False):
            for k in ("JIRA_API_TOKEN_INITECH", "TYPESAFE_API_KEY_INITECH", "TYPESAFE_API_KEY"):
                os.environ.pop(k, None)
            self.assertEqual(jc.companies(full), jc.companies(minimal))
            self.assertEqual(jc.global_jev(full), jc.global_jev(minimal))
        self.assertEqual(jc.default_language_of(full), jc.default_language_of(minimal))
        a, b = rtk_bridge.normalize_rtk(full["rtk"]), rtk_bridge.normalize_rtk(minimal.get("rtk"))
        self.assertEqual((a["enabled"], a["exclude"]), (b["enabled"], b["exclude"]))
        with tempfile.TemporaryDirectory() as tmp:
            paths = {}
            for name, cfg in (("full", full), ("minimal", minimal)):
                p = os.path.join(tmp, f"{name}.json")
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(cfg, f)
                paths[name] = (jc.default_artifacts_dir(p), jc.default_stats_dir(p), jc.default_projects_root(p))
            self.assertEqual(paths["full"], paths["minimal"])

    def test_modelo_cobre_o_que_as_skills_leem(self):
        flat = set()

        def walk(d):
            for k, v in d.items():
                flat.add(k)
                if isinstance(v, dict) and v:
                    walk(v)
        walk(ct.ROOT)
        walk(ct.COMPANY)
        read = set()
        for fn in (jc._normalize, jc.normalize_jev, jc.normalize_custom_agents, jc._artifacts, jc.default_artifacts_dir, jc.default_stats_dir,
                   jc.default_projects_root, jc.default_language_of, rtk_bridge.normalize_rtk,
                   jarvis_docs.docs_settings):
            read |= set(re.findall(r'\.get\("([a-z_]+)"', inspect.getsource(fn)))
        self.assertEqual(read - flat, set(), "propriedade lida pelas skills fora de setups/config_template.py")


class RaizDeProjetosTest(unittest.TestCase):
    """A raiz global dos projetos vem do arquivo de uso, salvo a variável JARVIS_PROJECTS_ROOT definida à mão."""

    def test_arquivo_vale_sem_a_variavel_e_a_variavel_definida_sobrescreve(self):
        import jarvis_paths as jp
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "c.json")
            root = os.path.join(tmp, "Projetos")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"artifacts": {"projects_root": root}}, f)
            with mock.patch.dict(os.environ, {"JARVIS_CONFIG": cfg}):
                os.environ.pop("JARVIS_PROJECTS_ROOT", None)
                self.assertEqual(jp.default_projects_root(), os.path.abspath(root))
                repo = os.path.join(root, "Acme", "svc")
                os.makedirs(repo)
                self.assertEqual(jp.detect_group(repo), ("Acme", True))
                os.environ["JARVIS_PROJECTS_ROOT"] = ""  # definida vazia = sem agrupamento
                self.assertEqual(jp.default_projects_root(), "")
                self.assertEqual(jp.detect_group(repo), ("", True))


class ArquivoDeUsoTest(unittest.TestCase):
    def setUp(self):
        self.setup = load_setup()
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.home_cfg = os.path.join(t, "home", ".jarvis", "config.json")
        self.ia = os.path.join(t, "IA")
        self.live = os.path.join(self.ia, "jarvis.config.json")
        self.patches = [mock.patch.object(self.setup, "HOME_CONFIG", self.home_cfg),
                        mock.patch.object(self.setup, "persist_env", lambda *a, **k: None),  # nunca o registro real
                        mock.patch.dict(os.environ, {"JARVIS_CONFIG": ""})]
        for p in self.patches:
            p.start()
        for name in ("JARVIS_ARTIFACTS_DIR", "JARVIS_PROJECTS_ROOT", "JARVIS_STATS_DIR"):  # restauradas pelo patch.dict
            os.environ.pop(name, None)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def write(self, path, cfg):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def args(self):
        import argparse
        return argparse.Namespace(config=None, scope=None, project_dir=None)

    def test_primeira_instalacao_copia_o_arquivo_da_home_para_a_pasta_de_instalacao(self):
        self.write(self.home_cfg, {"install": {"scope": "user", "project_dir": self.ia}})
        live, seed = self.setup.resolve_config(self.args())
        self.assertEqual((os.path.normcase(live), seed), (os.path.normcase(self.live), self.home_cfg))

    def test_instalacao_anterior_usa_o_arquivo_de_uso(self):
        self.write(self.live, {"install": {"scope": "user", "project_dir": self.ia}})
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.live}):
            live, seed = self.setup.resolve_config(self.args())
        self.assertEqual((os.path.normcase(live), seed), (os.path.normcase(self.live), None))

    def test_sem_nenhum_arquivo_parte_do_exemplo(self):
        live, seed = self.setup.resolve_config(self.args())
        self.assertEqual((live, seed), (self.home_cfg, ct.EXAMPLE_PATH))

    def run_setup(self):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = self.setup.main(["--non-interactive", "--skip-test"])
        return rc, out.getvalue()

    def test_setup_completa_a_instalacao_anterior_sem_perder_valores(self):
        art = os.path.join(self.tmp.name, "artefatos")
        cfg = {"install": {"enabled": False, "scope": "user", "project_dir": self.ia},
               "artifacts": {"enabled": True, "dir": art, "projects_root": ""},
               "stats": {"dir": ""}, "language": "pt-BR", "rtk": {"enabled": False, "exclude": []},
               "jev": {"enabled": False},
               "companies": [{"id": "acme", "name": "Acme", "group": "",
                              "artifacts": {"dir": "", "projects_root": ""}, "language": "pt-BR",
                              "jira": {"enabled": False, "base_url": "https://acme.atlassian.net", "token": "segredo"}}]}
        self.write(self.live, cfg)
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.live}):
            rc, out = self.run_setup()
            self.assertEqual(rc, 0, out)
            with open(self.live, encoding="utf-8") as f:
                got = json.load(f)
            backups = [n for n in os.listdir(self.ia) if n.startswith("jarvis.config.json.bak-")]
            self.assertEqual(len(backups), 1, out)
            with open(os.path.join(self.ia, backups[0]), encoding="utf-8") as f:
                self.assertEqual(json.load(f), cfg)  # o backup é o arquivo como estava
            acme = got["companies"][0]
            self.assertEqual((acme["jira"]["token"], acme["jira"]["base_url"], acme["jira"]["enabled"]),
                             ("segredo", "https://acme.atlassian.net", False))
            self.assertEqual((got["rtk"]["exclude"], got["artifacts"]["projects_root"]), ([], ""))
            self.assertIsNone(got["install"]["mode"])
            self.assertIsNone(acme["jev"]["model"])
            self.assertIn("new property(ies) added", out)
            # segunda execução: nada novo a acrescentar, nenhum backup novo e o arquivo igual
            rc, out = self.run_setup()
            self.assertEqual(rc, 0, out)
            self.assertEqual(len([n for n in os.listdir(self.ia) if n.startswith("jarvis.config.json.bak-")]), 1)
            with open(self.live, encoding="utf-8") as f:
                self.assertEqual(json.load(f), got)


if __name__ == "__main__":
    unittest.main()
