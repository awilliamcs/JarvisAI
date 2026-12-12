#!/usr/bin/env python3
"""
Testes dos idiomas do painel (scripts/stats_dashboard.html, português e inglês).

O inglês é a fonte: o texto fica no código e o português num dicionário JSON dentro da página
(<script id="jarvis-i18n">, {"pt": {inglês: português}}). Estes testes falham se alguma chave usada na página
(T/TN/TK no script e data-i18n* no HTML) ficar sem entrada em português, e cobrem a escolha do idioma padrão pelo
arquivo de configuração (stats_dashboard.page_language) e a entrega dele à página (<meta name="jarvis-language">).

Rodar: python3 scripts/tests/test_dashboard_i18n.py -v   (só biblioteca padrão)
"""

import html as htmlmod
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

# Este arquivo mora em scripts/tests/; os módulos testados, um nível acima.
SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS_DIR)
import stats_dashboard  # noqa: E402

PAGE = stats_dashboard.HTML_FILE
MOCK_PAGE = os.path.join(os.path.dirname(PAGE), "stats_dashboard.mock.html")
STR = r'"((?:[^"\\]|\\.)*)"'  # string JS entre aspas duplas (as chaves são sempre literais assim)
# chamadas de T sem literal: só as internas do próprio mecanismo
# a definição, o comentário que a explica e o TD (chave registrada por TK, com contexto ou sem o " vN")
T_INTERNAL = {"T(s, vars", "T(s", "T(text", "T(v[1]", "T(`${s}##${ctx}`"}
T_INTERNAL_PREFIX = ("T(n === 1 ? one : many", "T(key, {", "T(el.getAttribute(")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def dictionary(page):
    """(dicionário pt, chaves repetidas no JSON) do bloco <script id="jarvis-i18n">."""
    m = re.search(r'<script id="jarvis-i18n" type="application/json">(.*?)</script>', page, re.S)
    if not m:
        return None, []
    dup = []

    def pairs(items):
        seen = {}
        for k, v in items:
            if k in seen:
                dup.append(k)
            seen[k] = v
        return seen
    return json.loads(m.group(1), object_pairs_hook=pairs).get("pt"), dup


def page_code(page):
    """A página sem os dados do exemplo (window.JARVIS_MOCK) e sem o dicionário."""
    page = re.sub(r"^window\.JARVIS_MOCK = .*$", "", page, flags=re.M)
    return re.sub(r'<script id="jarvis-i18n"[^>]*>.*?</script>', "", page, flags=re.S)


def used_keys(page):
    """Chaves usadas: T("...") / TK("...") / TN(n, "...", "...") no script e data-i18n*="..." no HTML."""
    code = page_code(page)
    keys = [json.loads('"' + m.group(1) + '"') for m in re.finditer(r"\b(?:T|TK)\(\s*" + STR, code)]
    plural = list(re.finditer(r"\bTN\(\s*[^,()]+(?:\([^()]*\))?[^,()]*,\s*" + STR + r"\s*,\s*" + STR, code))
    for m in plural:
        keys += [json.loads('"' + m.group(1) + '"'), json.loads('"' + m.group(2) + '"')]
    keys += [htmlmod.unescape(m.group(1)) for m in re.finditer(r'\bdata-i18n(?:-[a-z-]+)?="([^"]*)"', code)]
    return keys, len(plural)


def placeholders(s):
    return sorted(set(re.findall(r"\{(\w+)\}", s)))


class DictionaryTest(unittest.TestCase):
    def pages(self):
        return [PAGE] + ([MOCK_PAGE] if os.path.exists(MOCK_PAGE) else [])

    def test_toda_chave_usada_tem_portugues(self):
        for path in self.pages():
            page = read(path)
            pt, dup = dictionary(page)
            self.assertTrue(pt, f"{os.path.basename(path)}: dicionário #jarvis-i18n não encontrado")
            self.assertEqual(dup, [], f"{os.path.basename(path)}: chave repetida no dicionário")
            keys, _ = used_keys(page)
            self.assertGreater(len(set(keys)), 300, os.path.basename(path))
            missing = sorted({k for k in keys if k not in pt})
            self.assertEqual(missing, [], f"{os.path.basename(path)}: {len(missing)} chave(s) sem português")
            empty = sorted(k for k, v in pt.items() if not isinstance(v, str) or not v.strip())
            self.assertEqual(empty, [], f"{os.path.basename(path)}: entrada vazia")
            # a chave é o texto em inglês: nada em português nela (o contexto "##x" não aparece em inglês)
            accented = sorted(k for k in pt if re.search(r"[À-ÿ]", k.replace("÷", "").replace("×", "")))
            self.assertEqual(accented, [], f"{os.path.basename(path)}: chave com texto em português")
            self.assertEqual(sorted(k for k in pt if "##" in k and not re.search(r"##\w+$", k)), [])

    def test_dicionario_sem_sobra_e_com_os_mesmos_campos(self):
        page = read(PAGE)
        pt, _ = dictionary(page)
        keys, _ = used_keys(page)
        self.assertEqual(sorted(set(pt) - set(keys)), [], "entrada do dicionário que a página não usa mais")
        for k, v in pt.items():
            self.assertEqual(placeholders(k), placeholders(v), f"campos {{nome}} diferentes em: {k}")
            for tag in ("<b>", "</b>", "<br>", "<code>", "</code>"):
                self.assertEqual(k.count(tag), v.count(tag), f"marcação {tag} diferente em: {k}")

    def test_chaves_sao_literais(self):
        """Uma chave montada em tempo de execução escaparia do teste acima: T/TK só com string literal; valor variável
        passa por TD (tabelas marcadas com TK e rótulos fixos dos dados)."""
        for path in self.pages():
            code = page_code(read(path))
            dynamic = [m.group(0) for m in re.finditer(r"\bTK?\(\s*(?!\")[^)\n]{0,40}", code)
                       if m.group(0) not in T_INTERNAL and not m.group(0).startswith(T_INTERNAL_PREFIX)]
            self.assertEqual(dynamic, [], os.path.basename(path))
            _, plural = used_keys(read(path))
            self.assertEqual(plural, len(re.findall(r"\bTN\(", code)), f"{os.path.basename(path)}: TN fora do formato TN(n, \"um\", \"vários\")")

    def test_exemplo_acompanha_a_pagina(self):
        if not os.path.exists(MOCK_PAGE):
            self.skipTest("sem stats_dashboard.mock.html")
        page, example = read(PAGE), read(MOCK_PAGE)
        self.assertEqual(dictionary(example)[0], dictionary(page)[0], "o exemplo deve levar o mesmo dicionário da página")
        self.assertEqual(len(re.findall(r"^window\.JARVIS_MOCK = ", example, re.M)), 1)

    def test_pagina_tem_seletor_e_marcador_do_idioma(self):
        for path in self.pages():
            page = read(path)
            self.assertEqual(page.count(stats_dashboard.LANG_META), 1, os.path.basename(path))
            self.assertIn('<html lang="en">', page)  # o texto estático é o inglês (a fonte); o script aplica o idioma
            for lang in ("pt", "en"):
                self.assertEqual(len(re.findall(rf'<button type="button" data-lang="{lang}"', page)), 1, os.path.basename(path))


I18N_SPEC = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const html = fs.readFileSync(process.argv[2], "utf8");
const dict = /<script id="jarvis-i18n"[^>]*>([\s\S]*?)<\/script>/.exec(html)[1];
const block = /\n  const I18N = [\s\S]*?\n(?=  const MOCK = )/.exec(html)[0];
// meta: conteúdo do <meta name="jarvis-language"> (null = sem a tag); saved: localStorage (undefined = armazenamento bloqueado)
function load(meta, saved) {
  const document = {
    getElementById: (id) => (id === "jarvis-i18n" ? { textContent: dict } : null),
    querySelector: () => (meta === null ? null : { getAttribute: () => meta }),
  };
  const localStorage = { getItem() { if (saved === undefined) throw new Error("bloqueado"); return saved; } };
  return new Function("document", "localStorage", block +
    "\n  return { lang: LANG, T, TN, TD, tBasis, tPhase, tError, dayMonth, locale, isDone, V };")(document, localStorage);
}
const out = {};
const lang = (meta, saved) => load(meta, saved).lang;
out.padrao = [lang("en", null), lang("en-US", null), lang(" PT-br ", null), lang("pt-BR", null), lang("es", null), lang("", null), lang(null, null)];
out.escolha = [lang("en", "pt"), lang("pt-BR", "en"), lang("pt-BR", "fr"), lang("pt", undefined), lang(null, undefined)];
const pt = load("pt-BR", null), en = load("en", null);
const sample = (x) => [x.T("Overall summary"), x.T("run v{n}", { n: 3 }), x.TN(1, "{n} task", "{n} tasks"), x.TN(2, "{n} task", "{n} tasks"),
  x.TD("Queued"), x.tBasis("history (4 feature(s))"), x.dayMonth("30", "11"), x.locale()];
out.pt = sample(pt);
out.en = sample(en);
out.semEntrada = [pt.T("texto livre dos dados"), pt.TD("Exportação assíncrona"), pt.TD(null), pt.T("{a} sem valor", { b: 1 }), pt.tBasis("outra base"),
  pt.TD("Tasks"), pt.TD("Plan (blueprint) v2"), en.TD("Exportação assíncrona")];
const LABELS = ["Delivery", "Small", "Medium", "Large", "Complex", "Running", "Completed", "Skipped", "completed", "in progress", "main", "unknown",
  "no stage", "Statistics v2", "Final validation v1"];
out.rotulos = { pt: LABELS.map((x) => pt.TD(x)), en: LABELS.map((x) => en.TD(x)) };
out.contexto = { pt: [pt.TD("Completed", "task"), pt.TD("completed", "agent"), pt.TD("Completed", "feature"), pt.TD("Running", "task"),
  pt.T("Completed##filter"), pt.TN(1, "{n} completed##one", "{n} completed"), pt.TN(2, "{n} completed##one", "{n} completed")],
  en: [en.TD("Completed", "task"), en.TD("completed", "agent"), en.TD("Completed##feature"), en.TD("Running", "task"),
    en.T("Completed##filter"), en.TN(1, "{n} completed##one", "{n} completed"), en.TN(2, "{n} completed##one", "{n} completed")] };
out.padroes = { pt: [pt.tPhase("Phase 2 - API"), pt.tError("company 'x': boom"), pt.tError("provide ?empresa=<id>"), pt.tError("orchestration s#1: e"),
  pt.tBasis("average of the 2 systems")],
  en: [en.tPhase("Phase 2 - API"), en.tError("company 'x': boom"), en.tError("provide ?empresa=<id>"), en.tError("orchestration s#1: e"),
    en.tBasis("average of the 2 systems")] };
out.comparacao = [pt.isDone("completed"), pt.isDone("concluída"), pt.isDone("em andamento"), pt.V("em andamento"), pt.V("nova execução"), pt.V("x")];
process.stdout.write(JSON.stringify(out));
"""


class PageLanguageTest(unittest.TestCase):
    """O trecho da página que escolhe o idioma e traduz, rodado no Node com um DOM mínimo (sem Node, pulado)."""

    def test_idioma_ativo_e_traducao(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node não instalado")
        tmp = tempfile.mkdtemp(prefix="jarvis-i18n-")
        try:
            spec = os.path.join(tmp, "spec.js")
            with open(spec, "w", encoding="utf-8") as f:
                f.write(I18N_SPEC)
            r = subprocess.run([node, spec, PAGE], capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = json.loads(r.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        # padrão pelo <meta>: começa com "pt" (sem diferenciar maiúsculas) -> português; o resto, vazio ou sem a tag -> inglês
        self.assertEqual(out["padrao"], ["en", "en", "pt", "pt", "en", "en", "en"])
        # a escolha salva vale mais que o padrão; valor estranho ou armazenamento bloqueado caem no padrão
        self.assertEqual(out["escolha"], ["pt", "en", "pt", "pt", "en"])
        self.assertEqual(out["pt"], ["Resumo geral", "execução v3", "1 tarefa", "2 tarefas", "Na fila", "histórico (4 feature(s))", "30/11", "pt-BR"])
        self.assertEqual(out["en"], ["Overall summary", "run v3", "1 task", "2 tasks", "Queued", "history (4 feature(s))", "11/30", "en-US"])
        # sem entrada no dicionário: o texto fica como veio (inclusive uma palavra dos dados que também é texto da página)
        self.assertEqual(out["semEntrada"], ["texto livre dos dados", "Exportação assíncrona", None, "{a} sem valor", "outra base",
                                             "Tasks", "Plan (blueprint) v2", "Exportação assíncrona"])
        self.assertEqual(out["rotulos"]["pt"], ["Entrega", "Pequeno", "Médio", "Grande", "Complexo", "Em execução", "Finalizado", "Pulada",
                                                "concluída", "em andamento", "principal", "desconhecido", "sem etapa", "Estatísticas v2",
                                                "Validação final v1"])
        self.assertEqual(out["rotulos"]["en"], ["Delivery", "Small", "Medium", "Large", "Complex", "Running", "Completed", "Skipped",
                                                "completed", "in progress", "main", "unknown", "no stage", "Statistics v2", "Final validation v1"])
        # o mesmo inglês com duas palavras em português: o contexto escolhe; em inglês ele não aparece
        self.assertEqual(out["contexto"]["pt"], ["Finalizada", "concluído", "Concluída", "Em execução", "Concluídas", "1 concluída", "2 concluídas"])
        self.assertEqual(out["contexto"]["en"], ["Completed", "completed", "Completed", "Running", "Completed", "1 completed", "2 completed"])
        self.assertEqual(out["padroes"]["pt"], ["Fase 2 - API", "empresa 'x': boom", "informe ?empresa=<id>", "orquestração s#1: e",
                                                "média dos 2 sistemas"])
        self.assertEqual(out["padroes"]["en"], ["Phase 2 - API", "company 'x': boom", "provide ?empresa=<id>", "orchestration s#1: e",
                                                "average of the 2 systems"])
        # comparações com valores dos dados aceitam o inglês e o português do JSON gravado antes
        self.assertEqual(out["comparacao"], [True, True, False, "in progress", "new run", "x"])

    def test_scripts_da_pagina_passam_no_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node não instalado")
        tmp = tempfile.mkdtemp(prefix="jarvis-i18n-")
        try:
            for path in [PAGE] + ([MOCK_PAGE] if os.path.exists(MOCK_PAGE) else []):
                blocks = re.findall(r"<script(?: id=\"jarvis-graph-model\")?>(.*?)</script>", read(path), re.S)
                self.assertGreaterEqual(len(blocks), 2, path)
                for i, block in enumerate(blocks):
                    js = os.path.join(tmp, f"bloco{i}.js")
                    with open(js, "w", encoding="utf-8") as f:
                        f.write(block)
                    r = subprocess.run([node, "--check", js], capture_output=True, text=True, encoding="utf-8", errors="replace")
                    self.assertEqual(r.returncode, 0, f"{os.path.basename(path)} bloco {i}: {r.stderr}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ConfigLanguageTest(unittest.TestCase):
    """Idioma padrão vindo do `language` da raiz do arquivo de configuração."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="jarvis-i18n-cfg-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def cfg(self, content, name="cfg.json"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content if isinstance(content, str) else json.dumps(content))
        return path

    def test_language_do_arquivo(self):
        lang = stats_dashboard.page_language
        self.assertEqual(lang(self.cfg({"language": "en"})), "en")
        self.assertEqual(lang(self.cfg({"language": "en-US"})), "en")
        self.assertEqual(lang(self.cfg({"language": " PT-br "})), "pt-BR")
        self.assertEqual(lang(self.cfg({"language": "pt-BR"})), "pt-BR")
        self.assertEqual(lang(self.cfg({"language": "pt"})), "pt-BR")
        self.assertEqual(lang(self.cfg({"language": "es"})), "en")
        self.assertEqual(lang(self.cfg({"language": None})), "en")
        self.assertEqual(lang(self.cfg({"companies": []})), "en")  # sem o campo
        # o idioma de uma empresa não muda o painel: só o `language` da raiz
        self.assertEqual(lang(self.cfg({"language": "pt-BR", "companies": [{"id": "acme", "language": "en"}]})), "pt-BR")

    def test_arquivo_ausente_ou_ilegivel(self):
        lang = stats_dashboard.page_language
        self.assertEqual(lang(os.path.join(self.tmp, "nao-existe.json")), "en")
        self.assertEqual(lang(self.cfg("{ isto não é JSON")), "en")
        self.assertEqual(lang(self.cfg('["pt-BR"]')), "en")  # JSON válido, mas não é um objeto

    def test_arquivo_da_variavel_de_ambiente(self):
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg({"language": "en-US"})}):
            self.assertEqual(stats_dashboard.page_language(), "en")
        with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg({"language": "pt-BR"}, "pt.json")}):
            self.assertEqual(stats_dashboard.page_language(), "pt-BR")

    def test_servidor_entrega_o_idioma_na_pagina(self):
        with socket.socket() as sk:
            sk.bind(("127.0.0.1", 0))
            port = sk.getsockname()[1]
        srv = stats_dashboard.ThreadingHTTPServer(("127.0.0.1", port), stats_dashboard.make_handler(object(), port))  # "/" não usa o monitor
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def meta():
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/?view=geral&empresa=acme", timeout=5) as r:
                    page = r.read().decode("utf-8")
                found = re.findall(r'<meta name="jarvis-language" content="([^"]*)">', page)
                self.assertEqual(len(found), 1)
                self.assertEqual(page.replace(f'content="{found[0]}"', 'content=""', 1), read(PAGE), "só o marcador do idioma muda")
                return found[0]
            with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg({"language": "en"})}):
                self.assertEqual(meta(), "en")
            with mock.patch.dict(os.environ, {"JARVIS_CONFIG": self.cfg({"language": "pt-BR"}, "pt.json")}):
                self.assertEqual(meta(), "pt-BR")
            with mock.patch.object(stats_dashboard, "page_language", lambda: "en"):  # arquivo ausente/ilegível cai aqui
                self.assertEqual(meta(), "en")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
