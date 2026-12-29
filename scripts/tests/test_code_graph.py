#!/usr/bin/env python3
"""Testes do grafo de código (code_graph.py) e das integrações: marcador {affected_tests} do run_gate.py, `Where`
do validate_tasks.py, fonte `grafo:estrutura` e fidelidade do validate_constitution.py, leitura de código do stats.py.

    python3 -m unittest discover -s scripts/tests
"""
import argparse
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import code_graph  # noqa: E402
import run_gate  # noqa: E402
import stats  # noqa: E402
import validate_constitution  # noqa: E402
import validate_tasks  # noqa: E402

FILES = {
    "go.mod": "module ex.com/app\n\ngo 1.22\n",
    "internal/a/a.go": (
        'package a\n\nimport "fmt"\n\nconst limite = 3\n\n// T guarda o nome.\ntype T struct {\n\tNome string\n}\n\n'
        "func Hello(nome string) string {\n\treturn fmt.Sprintf(\"oi %s\", nome)\n}\n\n"
        "func (t *T) Saudar(\n\tprefixo string,\n) string {\n\tif prefixo == \"\" {\n\t\treturn Hello(t.Nome)\n\t}\n\treturn prefixo + Hello(t.Nome)\n}\n"),
    "internal/a/a_test.go": 'package a\n\nimport "testing"\n\nfunc TestHello(t *testing.T) {\n\tif Hello("x") == "" {\n\t\tt.Fatal()\n\t}\n}\n',
    "internal/b/b.go": (
        'package b\n\nimport (\n\t"strings"\n\n\ta "ex.com/app/internal/a"\n)\n\n'
        "func Gritar(n string) string {\n\treturn strings.ToUpper(a.Hello(n))\n}\n"),
    "internal/b/b_test.go": 'package b\n\nimport "testing"\n\nfunc TestGritar(t *testing.T) {\n\t_ = Gritar("x")\n}\n',
    "cmd/main.go": 'package main\n\nimport "ex.com/app/internal/b"\n\nfunc main() {\n\tprintln(b.Gritar("x"))\n}\n',
    "tsconfig.json": '{\n  // alias\n  "compilerOptions": { "baseUrl": ".", "paths": { "@/*": ["./src/*"], } }\n}\n',
    "src/lib/util.ts": (
        "import type { X } from './types';\n\nexport interface Opcoes {\n  casas: number;\n}\n\n"
        "export function soma(a: number, b: number): number {\n  return a + b;\n}\n\n"
        "export const dobro = (n: number): number => {\n  const s = `{${n}}`;\n  return soma(n, n) + s.length * 0;\n};\n\n"
        "export const LIMITE = 10;\n\n"
        "export class Calc {\n  private total = 0;\n\n  add(n: number): number {\n    this.total = soma(this.total, n);\n    return this.total;\n  }\n\n"
        "  async zera(): Promise<void> {\n    this.total = 0;\n  }\n}\n"),
    "src/lib/types.ts": "export type X =\n  | 'a'\n  | 'b';\n",
    "src/lib/__tests__/util.test.ts": "import { soma } from '../util';\n\ntest('soma', () => {\n  expect(soma(1, 2)).toBe(3);\n});\n",
    "src/app/page.tsx": "import { dobro } from '@/lib/util';\n\nexport default function Page() {\n  return <b>{dobro(2)}</b>;\n}\n",
    "src/app/page.test.tsx": "import Page from './page';\n\ntest('page', () => {\n  expect(Page).toBeTruthy();\n});\n",
    "pkg/__init__.py": "",
    "pkg/mod.py": "import os\n\n\ndef f(x):\n    return x + 1\n\n\nclass K:\n    def m(self):\n        return f(1)\n\n\ndef _privado():\n    return os.sep\n",
    "tests/test_mod.py": "from pkg.mod import f\n\n\ndef test_f():\n    assert f(1) == 2\n",
    "api/server.py": "from pkg import mod\n\n\n@app.get(\"/pedidos\")\ndef listar():\n    return mod.f(1)\n",
    "README.md": "# app\n",
}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "repo")
        for rel, text in FILES.items():
            write(os.path.join(self.root, rel), text)
        self.store = os.path.join(self.tmp.name, "idx", "graph.json")
        self.env = mock.patch.dict(os.environ, {"JARVIS_ARTIFACTS_DIR": os.path.join(self.tmp.name, "art"), "JARVIS_COMPANY": "",
                                                "JARVIS_PROJECT": "", "JARVIS_GROUP": "", "JARVIS_PROJECTS_ROOT": ""})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def graph(self):
        return code_graph.open_graph(self.root, self.store)

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, "-c", "user.email=t@t", "-c", "user.name=t", *args], check=True, capture_output=True)

    def cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(code_graph, "store_for", lambda a: self.store):
            rc = code_graph.main([*args, "--root", self.root])
        return rc, out.getvalue()


class TestIndice(Repo):
    def sym(self, g, path, name):
        return next(s for s in g.files[path]["sym"] if s[0] == name)

    def test_simbolos_go_com_intervalo_e_receptor(self):
        g = self.graph()
        self.assertEqual(g.files["internal/a/a.go"]["pkg"], "a")
        hello = self.sym(g, "internal/a/a.go", "Hello")
        self.assertEqual(hello[1:4], ["func", 12, 14])
        saudar = self.sym(g, "internal/a/a.go", "Saudar")  # assinatura em várias linhas: fecha no `}` da coluna 0
        self.assertEqual([saudar[1], saudar[2], saudar[3], saudar[5]], ["method", 16, 23, "T"])
        self.assertEqual(self.sym(g, "internal/a/a.go", "T")[1:4], ["struct", 8, 10])
        self.assertEqual(self.sym(g, "internal/a/a.go", "limite")[1], "var")
        self.assertEqual(g.files["internal/a/a_test.go"]["t"], 1)

    def test_simbolos_ts_arrow_classe_metodos_e_tipo_multilinha(self):
        g = self.graph()
        f = "src/lib/util.ts"
        self.assertEqual(self.sym(g, f, "soma")[1:4], ["func", 7, 9])
        self.assertEqual(self.sym(g, f, "dobro")[1:4], ["func", 11, 14])  # chaves dentro de template string não esticam
        self.assertEqual(self.sym(g, f, "LIMITE")[1:4], ["const", 16, 16])
        self.assertEqual(self.sym(g, f, "Calc")[1:4], ["class", 18, 29])
        add = self.sym(g, f, "add")
        self.assertEqual([add[1], add[2], add[3], add[5]], ["method", 21, 24, "Calc"])
        self.assertEqual(self.sym(g, f, "zera")[2:4], [26, 28])
        self.assertEqual(self.sym(g, "src/lib/types.ts", "X")[2:4], [1, 3])
        self.assertTrue(code_graph.is_exported("ts", self.sym(g, f, "soma")))

    def test_simbolos_python_pelo_ast(self):
        g = self.graph()
        self.assertEqual(self.sym(g, "pkg/mod.py", "f")[1:4], ["func", 4, 5])
        m = self.sym(g, "pkg/mod.py", "m")
        self.assertEqual([m[1], m[5]], ["method", "K"])
        self.assertFalse(code_graph.is_exported("py", self.sym(g, "pkg/mod.py", "_privado")))
        self.assertEqual(g.routes(), [("GET", "/pedidos", "api/server.py", 4)])

    def test_imports_resolvidos_por_linguagem(self):
        g = self.graph()
        self.assertEqual(g.deps["internal/b/b.go"], {"internal/a/a.go"})          # módulo do go.mod, sem o teste
        self.assertEqual(g.deps["cmd/main.go"], {"internal/b/b.go"})
        self.assertEqual(g.deps["src/app/page.tsx"], {"src/lib/util.ts"})          # alias @/ do tsconfig (com comentário)
        self.assertEqual(g.deps["src/lib/util.ts"], {"src/lib/types.ts"})
        self.assertEqual(g.deps["src/lib/__tests__/util.test.ts"], {"src/lib/util.ts"})
        self.assertEqual(g.deps["tests/test_mod.py"], {"pkg/mod.py"})
        self.assertIn("pkg/mod.py", g.deps["api/server.py"])
        self.assertEqual(g.rdeps["internal/a/a.go"], {"internal/b/b.go"})

    def test_dependentes_e_testes_alcancados(self):
        g = self.graph()
        self.assertEqual(g.dependents(["internal/a/a.go"]), {"internal/b/b.go": 1, "cmd/main.go": 2})
        self.assertEqual(g.tests_of(["internal/a/a.go"]), ["internal/a/a_test.go", "internal/b/b_test.go"])
        self.assertEqual(g.tests_of(["src/lib/util.ts"]), ["src/app/page.test.tsx", "src/lib/__tests__/util.test.ts"])
        self.assertEqual(g.tests_of(["src/lib/types.ts"], depth=1), [])           # só util.ts importa; o teste dele está a 2
        self.assertEqual(g.tests_of(["pkg/mod.py"]), ["tests/test_mod.py"])
        self.assertEqual(g.tests_of(["src/lib/novo.ts"]), [])                     # arquivo novo sem teste vizinho
        self.assertEqual(code_graph.affected_tests(self.root, ["pkg/mod.py"], self.store), (["tests/test_mod.py"], None))

    def test_usos_por_nome_no_alcance_dos_imports(self):
        g = self.graph()
        hits, total, defs = g.uses("Hello")
        self.assertEqual([d[0] for d in defs], ["internal/a/a.go"])
        self.assertEqual({(f, i) for f, i, _ in hits}, {("internal/a/a.go", 20), ("internal/a/a.go", 22), ("internal/b/b.go", 10),
                                                         ("internal/a/a_test.go", 6)})
        self.assertEqual(total, 4)
        self.assertEqual(g.uses("Hello", exclude={"internal/a/a.go"})[1], 2)
        self.assertEqual(g.defs("Calc.add")[0][1][2], 21)
        self.assertEqual(g.match("util.ts"), ["src/lib/util.ts"])
        self.assertEqual(g.match("nao/existe.ts"), [])

    def test_indice_incremental_e_hash_da_estrutura(self):
        g = self.graph()
        self.assertEqual(g.reindexed, len(g.files))
        h = g.structure_hash()
        self.assertRegex(h, r"^[0-9a-f]{12}$")
        self.assertEqual(self.graph().reindexed, 0)                                # nada mudou: nada reindexado
        write(os.path.join(self.root, "internal/a/outro.go"), "package a\n\nfunc Outro() {}\n")
        g = self.graph()
        self.assertEqual(g.reindexed, 1)
        self.assertEqual(g.structure_hash(), h)                                    # arquivo novo em pasta existente: igual
        write(os.path.join(self.root, "internal/c/c.go"), "package c\n\nfunc C() {}\n")
        h2 = self.graph().structure_hash()
        self.assertNotEqual(h2, h)                                                 # pasta nova: muda
        os.remove(os.path.join(self.root, "internal/c/c.go"))
        g = self.graph()
        self.assertNotIn("internal/c/c.go", g.files)
        self.assertEqual(g.structure_hash(), h)
        write(os.path.join(self.root, "node_modules/x/index.js"), "export function z() {}\n")
        self.assertFalse(any(f.startswith("node_modules") for f in self.graph().files))
        stale = code_graph.Graph(self.root, self.store).load()
        write(os.path.join(self.root, "pkg/mod.py"), "def f(x):\n    return x\n")
        stale.update(write=False)
        self.assertEqual(stale.stale, 1)                                           # --no-update avisa
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(code_graph.structure_hash(empty, os.path.join(empty, "i.json")), "")

    def test_extrator_que_falha_nao_derruba(self):
        write(os.path.join(self.root, "pkg/quebrado.py"), "def (:\n")
        g = self.graph()
        self.assertIn("pkg/quebrado.py", g.files)
        with mock.patch.dict(code_graph.EXTRACTORS, {"go": lambda *_: 1 / 0}):
            write(os.path.join(self.root, "internal/a/a.go"), FILES["internal/a/a.go"] + "\n")
            self.assertEqual(self.graph().files["internal/a/a.go"]["sym"], [])


class TestConsultas(Repo):
    def test_outline_e_simbolo_trazem_validade_e_confianca(self):
        rc, out = self.cli("outline", "internal/a/a.go")
        self.assertEqual(rc, 0)
        self.assertIn("internal/a/a.go (go, package a, 23 lines)", out)
        self.assertRegex(out, r"L12-14\s+func\s+func Hello\(nome string\) string")
        self.assertIn("used by: internal/b/b.go", out)
        self.assertIn("confidence: exact", out)
        self.assertIn("reread the real snippet before editing", out)
        self.assertEqual(sum(1 for ln in out.splitlines() if ln.startswith("-- graph:")), 1)       # rodapé de uma linha
        self.assertFalse(any(ln.startswith("   ") and "graph" in ln for ln in out.splitlines()))
        rc, out = self.cli("symbol", "Hello")
        self.assertIn("internal/a/a.go:12-14 func", out)
        self.assertIn('   13: \treturn fmt.Sprintf("oi %s", nome)', out)            # só o corpo, com número de linha

    def test_usos_e_por_nome_e_vazio_nao_prova_ausencia(self):
        out = self.cli("usages", "Hello")[1]
        self.assertIn("internal/b/b.go:10:", out)
        self.assertIn("confidence: by name", out)
        self.assertIn("confirm in the real code", out)
        out = self.cli("symbol", "NaoExiste")[1]
        self.assertIn("absence from the graph does NOT prove absence from the code", out)
        out = self.cli("usages", "Hello", "--no-update")[1]
        self.assertIn("graph: current", out)
        write(os.path.join(self.root, "pkg/mod.py"), "def f(x):\n    return x\n")
        self.assertIn("stale (1 file(s)", self.cli("usages", "Hello", "--no-update")[1])

    def test_impacto_testes_buscar_recorte_estrutura(self):
        out = self.cli("impact", "internal/a/a.go")[1]
        self.assertIn("2 dependent(s)", out)
        self.assertIn("d1 internal/b/b.go", out)
        self.assertIn("d2 cmd/main.go", out)
        self.assertEqual(self.cli("tests-for", "pkg/mod.py")[1].splitlines()[0], "tests/test_mod.py")
        out = self.cli("search", "gritar pedidos")[1]
        self.assertIn("internal/b/b.go", out)
        self.assertLess(out.index("internal/b/b.go"), out.index("internal/b/b_test.go"))   # código antes dos testes
        out = self.cli("slice", "--where", "`src/lib/util.ts` (modificar), src/lib/novo.ts")[1]
        self.assertIn("src/lib/util.ts (29 lines)", out)
        self.assertIn("used by (1): src/app/page.tsx", out)
        self.assertIn("src/lib/novo.ts: NEW (does not exist)", out)
        self.assertIn("neighbors to follow the pattern: src/lib/types.ts, src/lib/util.ts", out)
        out = self.cli("structure")[1]
        self.assertIn("route GET    /pedidos  api/server.py:4", out)
        self.assertRegex(out, r"internal/b\s+1 files\s+1 tests → internal/a")
        md = self.cli("structure", "--md")[1]
        self.assertIn("| `internal/b` | 1 | 1 | `internal/a` | `cmd` |", md)
        self.assertIn("```mermaid", md)
        # the block goes into architecture.md: it follows the artifacts' language
        with mock.patch.dict(os.environ, {"JARVIS_LANGUAGE": "en"}):
            en = self.cli("structure", "--md")[1]
        with mock.patch.dict(os.environ, {"JARVIS_LANGUAGE": "pt-BR"}):
            pt = self.cli("structure", "--md")[1]
        self.assertIn("| Folder | Files | Tests | Depends on | Used by |", en)
        self.assertIn("Routes (", en)
        self.assertIn("| Pasta | Arquivos | Testes | Depende de | Usado por |", pt)
        self.assertIn("Rotas (", pt)
        self.assertRegex(self.cli("structure", "--hash")[1].strip(), r"^[0-9a-f]{12}$")

    def test_chamadores_e_features_pelo_git(self):
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "feat(a): base\n\nRefs: NN-1")
        write(os.path.join(self.root, "internal/a/a.go"), FILES["internal/a/a.go"].replace('"oi %s"', '"ola %s"'))
        write(os.path.join(self.root, "src/lib/util.ts"), FILES["src/lib/util.ts"].replace(
            "export function soma(a: number, b: number): number {\n  return a + b;\n}\n\n", ""))
        self.git("commit", "-q", "-am", "feat(a): muda a saudacao\n\nRefs: NN-2")
        out = self.cli("callers", "--range", "HEAD~1..HEAD")[1]
        self.assertIn("internal/a/a.go:12 func Hello - 1 use(s) outside the diff (+1 in tests)", out)   # só produção na lista
        self.assertNotIn("a_test.go:6", out)
        self.assertIn("internal/b/b.go:10:", out)
        self.assertIn("REMOVED in the range and still used: soma", out)
        self.assertIn("confidence: by name", out)
        out = self.cli("features", "internal/a/a.go")[1]
        self.assertIn("NN-2: 1 commit(s)", out)
        self.assertIn("NN-1: 1 commit(s)", out)
        self.assertLess(out.index("NN-2"), out.index("NN-1"))
        self.assertIn("d1 internal/b/b.go", self.cli("impact", "--range", "HEAD~1..HEAD")[1])


class TestRunGate(Repo):
    def test_marcadores_dos_testes_alcancados(self):
        tests = ["src/lib/__tests__/util.test.ts", "internal/a/a_test.go", "internal/b/b_test.go"]
        cmd, scoped = run_gate.expand_placeholders("npx vitest run {affected_tests:ts,tsx} && go test {affected_test_dirs:go}",
                                                   ["src/lib/util.ts"], tests)
        self.assertTrue(scoped)
        self.assertEqual(cmd, "npx vitest run src/lib/__tests__/util.test.ts && go test ./internal/a ./internal/b")
        cmd, _ = run_gate.expand_placeholders("eslint {changed:ts} && pytest {affected_tests:py}", ["src/lib/util.ts"], tests)
        self.assertEqual(cmd, "eslint src/lib/util.ts")                            # sem teste py alcançado: trecho pulado
        many = [f"t/d{i % 3}/x{i}.test.ts" for i in range(run_gate.MAX_INLINE_TESTS + 1)]
        cmd, _ = run_gate.expand_placeholders("vitest run {affected_tests}", [], many)
        self.assertEqual(cmd, "vitest run ./t/d0 ./t/d1 ./t/d2")                   # muitos testes: as pastas
        self.assertEqual(run_gate.expand_placeholders("go test {changed_dirs:go}", ["internal/a/a.go"])[0], "go test ./internal/a")

    def test_grafo_e_fallback(self):
        tests, warn = run_gate.affected_tests(self.root, ["internal/a/a.go"], self.store)
        self.assertEqual(tests, ["internal/a/a_test.go", "internal/b/b_test.go"])
        self.assertIsNone(warn)
        with mock.patch.object(code_graph, "affected_tests", lambda *a: (None, "quebrou")):
            tests, warn = run_gate.affected_tests(self.root, ["x/a_test.go", "x/a.go"], self.store)
        self.assertEqual(tests, ["x/a_test.go"])
        self.assertIn("code graph unavailable (quebrou)", warn)


class TestValidateTasksWhere(Repo):
    def tasks(self, **where):
        return {tid: {"where": w} for tid, w in where.items()}

    def args(self):
        return argparse.Namespace(root=self.root, project=None, base=None, group=None, company=None)

    def test_so_roda_em_repositorio_git(self):
        self.assertEqual(validate_tasks.check_where(self.tasks(T1="`nao/existe.ts` (modificar)"), self.args()), ([], []))

    def test_existente_que_nao_existe_ambiguo_e_novo(self):
        self.git("init", "-q")
        write(os.path.join(self.root, "src/app/util.ts"), "export const a = 1;\n")
        warnings, infos = validate_tasks.check_where(self.tasks(
            T1="`src/lib/util.ts` (modificar)", T2="`src/lib/sumiu.ts` (modificar)", T3="`src/lib/novo.ts`", T4="`util.ts` (alterar)",
            T5="`docs/guia.md` (modificar)"), self.args())
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("T2: `Where` marks src/lib/sumiu.ts as existing", warnings[0])
        self.assertIn("T4: `Where` = util.ts matches 2 files", warnings[1])
        self.assertEqual(len(infos), 1)
        self.assertIn("Where: 1 existing file(s), 1 new; 1 dependent(s)", infos[0])            # page.tsx; testes não contam
        self.assertIn("--files-touched 2", infos[0])


class TestConstitution(Repo):
    def test_estrutura_e_fonte_so_do_architecture(self):
        plain = validate_constitution.Sources(self.root)
        with_graph = validate_constitution.Sources(self.root, "abc123abc123")
        self.assertEqual(with_graph.hashes["guidelines.md"], plain.hashes["guidelines.md"])
        self.assertEqual(with_graph.hashes["business.md"], plain.hashes["business.md"])
        self.assertNotEqual(with_graph.hashes["architecture.md"], plain.hashes["architecture.md"])
        self.assertEqual(with_graph.plain, plain.hashes)
        self.assertTrue(with_graph.accepts("architecture.md", plain.hashes["architecture.md"]))   # carimbado antes do grafo
        self.assertTrue(with_graph.accepts("architecture.md", with_graph.hashes["architecture.md"]))
        self.assertFalse(with_graph.accepts("architecture.md", "000000000000"))
        self.assertEqual(with_graph.sections_for("architecture.md", validate_constitution.GRAPH_SOURCE),
                         set(validate_constitution.GRAPH_SECTIONS))
        other = validate_constitution.Sources(self.root, "ffffffffffff")
        self.assertNotEqual(other.hashes["architecture.md"], with_graph.hashes["architecture.md"])
        self.assertEqual(validate_constitution.Sources(self.root, "").hashes, plain.hashes)       # sem código: como antes
        self.assertEqual(validate_constitution.MIN_AGE_DAYS, 4)

    def test_plano_pede_revisao_quando_a_estrutura_muda(self):
        def run(*extra):
            out = io.StringIO()
            with redirect_stdout(out):
                rc = validate_constitution.main(["--root", self.root, "--base", os.path.join(self.tmp.name, "art"), "--project", "proj",
                                                 *extra])
            return rc, out.getvalue()
        const = os.path.join(self.tmp.name, "art", "proj", "Constitution")
        for name in validate_constitution.DOCS:
            write(os.path.join(const, name), f"---\ndocumento: {name[:-3]}\ncriado_em: 2026-09-01\natualizado_em: 2026-09-01\n---\n# x - proj\n")
        self.assertEqual(run("--stamp", "guidelines.md,business.md,architecture.md", "--today", "2026-09-01")[0], 0)
        self.assertTrue(os.path.isfile(os.path.join(const, code_graph.INDEX_NAME)))               # índice junto do Constitution
        out = run("--plan", "--today", "2026-09-10")[1]
        self.assertIn("code structure (graph):", out)
        self.assertEqual(out.count("KEEP"), 3, out)
        write(os.path.join(self.root, "internal/a/mais.go"), "package a\n\nfunc Mais() {}\n")     # mesma pasta: nada muda
        self.assertEqual(run("--plan", "--today", "2026-09-10")[1].count("KEEP"), 3)
        write(os.path.join(self.root, "internal/fila/consumidor.go"), "package fila\n\nfunc Consumir() {}\n")
        out = run("--plan", "--today", "2026-09-10")[1]
        arch = out.split("Constitution/architecture.md")[1]
        self.assertIn("UPDATE", out.split("Constitution/business.md")[1])
        self.assertIn("code structure changed", arch)
        self.assertIn("review only the sections: Componentes e responsabilidades, Estrutura de pastas e camadas, Integrações externas e contratos", arch)
        self.assertIn("KEEP", next(ln for ln in out.splitlines() if "Constitution/guidelines.md" in ln))
        self.assertIn("grace period:", run("--plan", "--today", "2026-09-04")[1].split("Constitution/architecture.md")[1])  # 3 dias
        out = run("--plan", "--today", "2026-09-10", "--no-graph")[1]                              # sem grafo: vale a estrutura
        self.assertEqual(out.count("KEEP"), 3, out)                                              # do último --stamp
        self.assertIn("not checked now", out)

    def test_fidelidade_caminho_inexistente_e_pasta_fora_do_documento(self):
        g = self.graph()
        for i in range(3):
            write(os.path.join(self.root, f"internal/fila/c{i}.go"), "package fila\n")
        g = self.graph()
        text = ("## Componentes e responsabilidades\n`internal/a` faz x; veja `internal/a/a.go` e `internal/a/sumiu.go`.\n"
                "Rota `GET /pedidos`, imagem `org/app`, comando `go test ./...`, `src/lib/util.ts:7`.\n")
        self.assertEqual(code_graph.cited_paths(text, self.root, g), ["internal/a/sumiu.go"])
        self.assertEqual(code_graph.uncovered_groups(text, g), [("internal/fila", 3)])           # src/lib citada pelo arquivo
        self.assertEqual(code_graph.uncovered_groups("nada", g), [("internal/fila", 3)])               # src/lib tem só 2 arquivos
        self.assertEqual(code_graph.uncovered_groups(text + "Fora do mapa: `internal/fila` - gerado\n", g), [])
        errors, warnings = [], []
        validate_constitution.check_fidelity(text, self.root, g, errors, warnings)
        self.assertEqual((len(errors), len(warnings)), (0, 2))
        self.assertIn("fidelity: cited path does not exist in the repository: `internal/a/sumiu.go`", warnings[0])
        validate_constitution.check_fidelity(text, self.root, g, errors, [], strict=True)
        self.assertEqual(len(errors), 2)
        validate_constitution.check_fidelity(text, self.root, None, errors, warnings)             # sem grafo: nada a dizer
        self.assertEqual(len(warnings), 2)


class TestLeituraDeCodigo(unittest.TestCase):
    def test_classificacao_das_chamadas(self):
        nc = stats.nav_class
        self.assertEqual(nc("Read", {"file_path": r"C:\r\repo\src\lib\util.ts"}), ["r", "r/repo/src/lib/util.ts"])  # 5 últimos níveis
        self.assertEqual(nc("Read", {"file_path": "/a/b/c/d/e/f/g.go"}), ["r", "c/d/e/f/g.go"])
        self.assertIsNone(nc("Read", {"file_path": "/art/Plan/NN-1/spec_v1.md"}))
        self.assertEqual(nc("Grep", {"pattern": "x"}), ["g", ""])
        self.assertEqual(nc("Bash", {"command": "cd r && sed -n 1,40p internal/app/usecase.go"}), ["s", ""])
        self.assertEqual(nc("Bash", {"command": "rtk grep -rn Foo --include=*.ts src"}), ["s", ""])
        self.assertEqual(nc("Bash", {"command": "python3 s/scripts/code_graph.py outline a.go --root ."}), ["q", "outline"])
        self.assertEqual(nc("Bash", {"command": "git diff HEAD~1 -- src/a.ts"}), ["d", ""])
        self.assertIsNone(nc("Bash", {"command": "python3 s/run_gate.py NN-1 --level quick"}))
        self.assertIsNone(nc("Bash", {"command": "npm test"}))
        self.assertIsNone(nc("Bash", {"command": "cat notas.txt"}))
        self.assertIsNone(nc("Edit", {"file_path": "a.ts"}))

    def test_resumo_releituras_e_soma_das_execucoes(self):
        rows = [(1, "r", 3600, "src/a.ts", "main"), (2, "r", 1800, "src/a.ts", "ag1"), (3, "r", 360, "src/b.ts", "main"),
                (4, "s", 7200, "", "main"), (5, "g", 720, "", "ag1"), (6, "q", 360, "", "main"), (7, "d", 36000, "", "ag1")]
        r = stats.summarize_reading(rows)
        self.assertTrue(r["available"])
        self.assertEqual(r["code_read"], {"calls": 3, "tokens": 1600})
        self.assertEqual(r["navigation"], {"calls": 6, "tokens": 3900})            # Read + shell + Grep + grafo; diff fora
        self.assertEqual(r["rereads"], {"calls": 1, "tokens": 500})
        self.assertEqual(r["graph"], {"calls": 1, "tokens": 100})
        self.assertEqual(r["diff"], {"calls": 1, "tokens": 10000})
        self.assertEqual(r["files"], 2)
        self.assertEqual(r["top_files"][0], {"file": "src/a.ts", "reads": 2, "tokens": 1500, "agents": 2})
        self.assertFalse(stats.summarize_reading([])["available"])
        m = stats._merge_reading([r, None, stats.summarize_reading([]), r])
        self.assertEqual(m["navigation"], {"calls": 12, "tokens": 7800})
        self.assertEqual(m["top_files"][0], {"file": "src/a.ts", "reads": 4, "tokens": 3000, "agents": 2})
        self.assertFalse(stats._merge_reading([None])["available"])

    def test_transcript_gera_as_linhas_de_navegacao(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            tp = os.path.join(tmp, "s.jsonl")
            use = lambda i, name, inp: {"type": "assistant", "timestamp": f"2026-11-28T10:00:0{i}Z", "message": {
                "id": f"m{i}", "content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}}
            res = lambda i, text: {"type": "user", "timestamp": f"2026-11-28T10:00:0{i}Z", "message": {
                "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": text}]}}
            lines = [use(1, "Read", {"file_path": "/r/src/a.ts"}), res(1, "x" * 360),
                     use(2, "Bash", {"command": "python3 code_graph.py symbol Foo"}), res(2, [{"type": "text", "text": "y" * 36}]),
                     use(3, "Bash", {"command": "npm test"}), res(3, "z" * 999)]
            with open(tp, "w", encoding="utf-8") as f:
                f.write("\n".join(json.dumps(x) for x in lines) + "\n")
            store = mock.Mock()
            store.cache_file = lambda p: os.path.join(tmp, "cache.json")
            cache = stats.scan_transcript(store, tp)
            self.assertEqual([row[1:] for row in cache["nav"]], [["r", 360, "/r/src/a.ts"], ["q", 36, "symbol"]])
            self.assertEqual(cache["navp"], {})
            old = dict(cache)
            del old["nav"]                                                         # cache sem a navegação: relê do zero     
            with open(os.path.join(tmp, "cache.json"), "w", encoding="utf-8") as f:
                json.dump(old, f)
            self.assertEqual(len(stats.scan_transcript(store, tp)["nav"]), 2)


if __name__ == "__main__":
    unittest.main()
