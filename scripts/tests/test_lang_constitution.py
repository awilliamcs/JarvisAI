#!/usr/bin/env python3
"""Testes das duas estruturas (inglês e português) do Constitution e do histórico do card do Jira.

Cobrem: pares de nomes coerentes, template em inglês com a mesma estrutura do template em português,
documentos em inglês (e mistos) aprovados pelo gate, as mesmas reprovações quando falta uma seção, um
rótulo ou um valor, o --stamp mantendo as chaves que o documento usa, o plano e o digest citando as seções
como o documento as escreve e a verificação de idioma nos dois sentidos.

Rode: python3 scripts/tests/test_lang_constitution.py
"""

import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lang_util  # noqa: E402
import artifact_labels as al  # noqa: E402
import validate_constitution as vc  # noqa: E402
import validate_jira as vj  # noqa: E402

JARVIS_ROOT = os.path.dirname(lang_util.SCRIPTS)
JIRA_AGENT = os.path.join(JARVIS_ROOT, "agents", "tools", "jira-history.md")
TODAY = "2026-09-25"


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# --------------------------------------------------------------------------- #
# Documentos válidos nas duas estruturas
# --------------------------------------------------------------------------- #

GUIDELINES_EN = """# Guidelines - proj

## Engineering principles

- Simplicity first: small, tested and readable code.

## Code standards

- English names, short functions, no duplication.

## Error handling and logs

- Domain errors become typed exceptions; structured JSON logs.

## Test strategy

- **Minimum coverage:** 80% in the domain and application layers.

## Security rules (non-negotiable)

### Authentication and authorization
- Every route requires authentication by JWT token; authorization is checked by role.

### Input validation
- Every external input is validated by schema at the edge.

### Secrets management
- Secrets only in environment variables or in the vault.

### Sensitive data protection (LGPD)
- Personal data is masked in the logs.

## API standards

- REST with JSON; errors in the problem+json format.

## Versioning

- feature/* branches, Conventional Commits and PRs with review.

## Definition of Done

- [ ] Tests passing
- [ ] Review approved

## AI operating rules

1. Always read the Constitution before acting.
2. Do not add a dependency outside the approved ones.
3. Ask when in doubt.

## Change history

- 2026-09-01: created
"""

BUSINESS_EN = """# Business - proj

## Product vision

- **Problem:** B2B customers place orders by phone.
- **Audience:** purchasing teams.

## Goals and success metrics

| Goal | Metric | Target | Deadline |
| ---- | ------ | ------ | -------- |
| Faster ordering | minutes per order | less than 2 | 2026-Q4 |

## User profiles and permissions

- Customer: creates orders. Operator: approves orders.

## Scope

### In scope
- Creating and tracking orders.

### Out of scope
- Billing.

## Business rules

| ID | Rule | Source |
| -- | ---- | ------ |
| BR-001 | An order must have at least one item. | PO |
| BR-002 | No order is shipped without approval; only the operator approves. | PO |

## Domain glossary

| Term | Definition | Name in the code |
| ---- | ---------- | ---------------- |
| Order | A customer's purchase request | `Order` |

## Regulatory and compliance constraints

- GDPR: customer data only with consent.

## Stakeholders

- Sales and Operations.

## Change history

- 2026-09-01: created
"""

ARCHITECTURE_EN = """# Architecture - proj

## Tech stack

| Layer | Technology | Version | Source |
| ----- | ---------- | ------- | ------ |
| Backend | Node.js | 20 | package.json |

## Architectural style and patterns

- Layered modular monolith.

## Components and responsibilities

```
API -> Service -> Repository
```

## Folder structure and layers

- src/api, src/domain, src/infra.

## External integrations and contracts

- N/A - no integrations in this phase.

## Data architecture

- PostgreSQL with versioned migrations.

## Non-functional requirements

| Attribute | Target | How it is measured |
| --------- | ------ | ------------------ |
| Performance | p95 < 300 ms | APM |
| Availability | 99.9% monthly | APM |
| Scalability | horizontal autoscaling | load test |
| Observability | JSON records and tracing | APM |

## Environments and CI/CD

- dev, staging and prod; pipeline on GitHub Actions.

### Local execution

| Item | How | Source |
| ---- | --- | ------ |
| Application | `npm run start:dev` | package.json |

## Architectural decisions (ADRs)

- ADR-0001: modular monolith.

## Allowed and forbidden dependencies

### Allowed
| Dependency | Use | Version |
| ---------- | --- | ------- |
| express | HTTP | ^4 |

### Forbidden
- N/A - none for now.

## Change history

- 2026-09-01: created
"""

GUIDELINES_PT = """# Guidelines - proj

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

BODIES_EN = {"guidelines.md": GUIDELINES_EN, "business.md": BUSINESS_EN, "architecture.md": ARCHITECTURE_EN}


def head(doc, sources_hash="", english=True, created="2026-09-01", updated="2026-09-20"):
    if english:
        hash_line = f"sources_hash: {sources_hash}\n" if sources_hash else ""
        return f"---\ndocument: {doc}\nproject: proj\ncreated_at: {created}\nupdated_at: {updated}\n{hash_line}---\n\n"
    hash_line = f"fontes_hash: {sources_hash}\n" if sources_hash else ""
    return f"---\ndocumento: {doc}\nprojeto: proj\ncriado_em: {created}\natualizado_em: {updated}\n{hash_line}---\n\n"


JIRA_EN = """---
document: jira
key: NN-1234
created_at: 2026-09-20
updated_at: 2026-09-21
---

# NN-1234 - Export orders as CSV

## Metadata

| Field | Value |
| ----- | ----- |
| Key | NN-1234 |
| Type | Story |
| Status | To Do |
| Priority | High |
| Assignee | Not provided |
| Card source | Jira (REST API) |
| Source code | Analyzed |
| Collected on | 2026-09-20 |

## Summary

The operator needs a CSV export of the approved orders of the month.

## Card description

The export lists every approved order with its items and totals.

## Acceptance criteria

- [ ] The file has one row per order item (Jira)

## Prompt information

- The export must be asynchronous.

## Code enrichment

### Related files and components
- `src/orders/export.service.ts:42` - where the current PDF export lives

### Existing patterns
- Queue jobs follow `src/jobs/base.job.ts`

### Technical risks
- No tests cover the export today.

## Dependencies and links

- None

## Gaps and questions

- The card does not say the maximum period of the export.

## Collection history

- 2026-09-20 - created
"""

JIRA_PT = """---
documento: jira
chave: NN-1234
criado_em: 2026-09-20
atualizado_em: 2026-09-21
---

# NN-1234 - Exportar pedidos em CSV

## Metadados

| Campo | Valor |
| ----- | ----- |
| Chave | NN-1234 |
| Tipo | Story |
| Origem do card | Jira (API REST) |
| Código-fonte | Analisado |
| Coletado em | 2026-09-20 |

## Resumo

O operador precisa exportar em CSV os pedidos aprovados do mês.

## Descrição do card

A exportação lista os pedidos aprovados com itens e totais.

## Critérios de aceite

- [ ] O arquivo tem uma linha por item de pedido (Jira)

## Informações do prompt

- A exportação deve ser assíncrona.

## Enriquecimento pelo código

### Arquivos e componentes relacionados
- `src/orders/export.service.ts:42` - onde está a exportação atual em PDF

## Dependências e vínculos

- Nenhuma

## Lacunas e dúvidas

- O card não informa o período máximo da exportação.

## Histórico de coleta

- 2026-09-20 - criado
"""

# Estrutura em português do histórico do card (o formato que o agente jira-history sempre gravou).
JIRA_TEMPLATE_PT = """---
documento: jira
chave: NN-1234
criado_em: [AAAA-MM-DD]
atualizado_em: [AAAA-MM-DD]
---

# NN-1234 - [Card title]

## Metadados

| Campo | Valor |
| ----- | ----- |
| Chave | NN-1234 |

## Resumo

## Descrição do card

## Critérios de aceite

## Informações do prompt

## Enriquecimento pelo código

### Arquivos e componentes relacionados

### Padrões existentes

### Riscos técnicos

## Dependências e vínculos

## Lacunas e dúvidas

## Histórico de coleta
"""

ENGLISH_PROSE = " ".join(["The user must confirm the order and the system shall send this message when the payment is approved."] * 6)
PORTUGUESE_PROSE = " ".join(["O usuário deve confirmar o pedido e o sistema não pode enviar a mensagem para quem não é o dono dos itens."] * 6)


# --------------------------------------------------------------------------- #
# Pares e templates
# --------------------------------------------------------------------------- #

class TestPairsAndTemplates(unittest.TestCase):

    def test_pairs_files_are_consistent(self):
        self.assertEqual(al.problems(), [])
        for kind in ("guidelines", "business", "architecture", "jira"):
            self.assertIn(kind, al.kinds())

    def test_english_templates_have_the_portuguese_structure(self):
        en = lang_util.template_blocks(lang_util.reference("constitution-templates.md"))
        pt = lang_util.template_blocks(lang_util.reference("constitution-templates.pt-BR.md"))
        self.assertEqual((len(en), len(pt)), (3, 3))
        for kind, en_block, pt_block in zip(("guidelines", "business", "architecture"), en, pt):
            self.assertEqual(lang_util.structure_diff(en_block, pt_block, kind), [], kind)
            self.assertEqual(len(en_block.split("\n")), len(pt_block.split("\n")), kind)
            self.assertEqual(lang_util.portuguese_residue(en_block), [], kind)
            self.assertNotIn("AAAA-MM-DD", en_block)

    def test_every_required_section_has_an_english_name_in_the_template(self):
        en = lang_util.template_blocks(lang_util.reference("constitution-templates.md"))
        for name, block in zip(vc.DOCS, en):
            raw = block.split("\n")
            canon = al.canon(block, name[:-3], values=False).split("\n")
            for section in vc.REQUIRED_SECTIONS[name]:
                self.assertIsNotNone(vj.section_bounds(canon, section), f"{name}: {section}")
                english = al.name(section, name[:-3], "en")
                self.assertIsNotNone(vj.section_bounds(raw, english), f"{name}: {english}")
        for section in list(vc.DIGEST_FILTERABLE) + vc.GRAPH_SECTIONS:
            self.assertNotEqual(al.name(section, None, "en"), section, section)

    def test_jira_history_template_has_the_portuguese_structure(self):
        blocks = lang_util.template_blocks(JIRA_AGENT)
        self.assertTrue(blocks)
        self.assertEqual(lang_util.structure_diff(blocks[0], JIRA_TEMPLATE_PT, "jira"), [])
        self.assertEqual(lang_util.portuguese_residue(blocks[0]), [])
        canon = al.canon(blocks[0], "jira").split("\n")
        for section in vj.REQUIRED_SECTIONS:
            self.assertIsNotNone(vj.section_bounds(canon, section), section)
        self.assertEqual(vj.metadata(canon).get("chave"), "NN-1234")
        self.assertIn("código-fonte", vj.metadata(canon))

    def test_jira_card_content_is_not_translated(self):
        canon = al.canon(JIRA_EN, "jira")
        self.assertIn("| Prioridade | High |", canon)       # o valor que veio do Jira fica como está
        self.assertIn("| Código-fonte | Analisado |", canon)
        self.assertIn("- No tests cover the export today.", canon)


# --------------------------------------------------------------------------- #
# Gate, plano, stamp e digest com documentos em inglês
# --------------------------------------------------------------------------- #

class ConstitutionEnv(unittest.TestCase):
    ENV = ("JARVIS_ARTIFACTS_DIR", "JARVIS_PROJECTS_ROOT", "JARVIS_GROUP", "JARVIS_PROJECT", "JARVIS_COMPANY",
           "JARVIS_LANGUAGE")

    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in self.ENV}
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "repo")
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "4.19.0"}}\n')
        self.base = os.path.join(self.tmp.name, "artefatos")
        self.constitution = os.path.join(self.base, "proj", "Constitution")
        self.hashes = vc.Sources(self.root).hashes
        self.write_docs()

    def tearDown(self):
        self.tmp.cleanup()
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def doc(self, name):
        return os.path.join(self.constitution, name)

    def write_docs(self, bodies=None, hashes=None, **kw):
        hashes = self.hashes if hashes is None else hashes
        for name, body in {**BODIES_EN, **(bodies or {})}.items():
            h = hashes if isinstance(hashes, str) else hashes.get(name, "")
            write(self.doc(name), head(name[:-3], h, **kw) + body)

    def run_main(self, *extra, idioma="en"):
        out, err = io.StringIO(), io.StringIO()
        argv = ["--root", self.root, "--base", self.base, "--project", "proj", "--today", TODAY, "--no-graph"]
        if idioma:
            argv += ["--language", idioma]
        with redirect_stdout(out), redirect_stderr(err):
            rc = vc.main(argv + list(extra))
        return rc, out.getvalue() + err.getvalue()

    def gate_doc(self, name, body, idioma="en"):
        """(erros, avisos) do documento `name` com o corpo informado."""
        write(self.doc(name), head(name[:-3], self.hashes[name]) + body)
        today = datetime.date.fromisoformat(TODAY)
        errors, warnings = [], []
        lines = vc.read_lines(self.doc(name))[1]
        text = vc.read_raw(self.doc(name))[0]
        body_lines = vc.check_common(name, text, lines, today, vc.MAX_AGE_DAYS, errors, warnings, idioma, False,
                                     vc.Sources(self.root))
        vc.CHECKS[name](body_lines, errors, warnings)
        return errors, warnings


class TestEnglishConstitution(ConstitutionEnv):

    def test_english_documents_pass_with_no_errors_or_warnings(self):
        rc, out = self.run_main()
        self.assertEqual(rc, 0, out)
        self.assertIn("0 error(s), 0 warning(s)", out)
        self.assertEqual(out.count("[OK]"), 3, out)
        self.assertEqual(self.run_main("--strict")[0], 0)

    def test_english_templates_only_lack_the_filling(self):
        # o template em inglês, sem preencher, é reconhecido seção por seção: nenhuma "seção obrigatória ausente"
        blocks = lang_util.template_blocks(lang_util.reference("constitution-templates.md"))
        for name, block in zip(vc.DOCS, blocks):
            write(self.doc(name), block + "\n")
        rc, out = self.run_main()
        self.assertEqual(rc, 1, out)
        self.assertNotIn("required section missing", out)
        self.assertNotIn("without the subsection", out)
        self.assertNotIn("' column", out)

    def test_missing_section_label_or_value_fails_like_in_portuguese(self):
        cases = [
            ("guidelines.md", "## Security rules (non-negotiable)", "## Safety", "required section missing: ## Security rules / Regras de segurança"),
            ("guidelines.md", "- Secrets only in environment variables or in the vault.", "- Nothing here.", "Security rules / Regras de segurança do not cover: secrets management"),
            ("guidelines.md", "80% in the", "high in the", "Test strategy / Estratégia de testes does not define the minimum coverage"),
            ("guidelines.md", "- [ ] Tests passing\n- [ ] Review approved", "- Tests passing", "Definition of Done has no checklist items"),
            ("guidelines.md", "3. Ask when in doubt.", "3. Be careful.", "AI operating rules / Regras de operação da IA without the rule: ask when in doubt"),
            ("guidelines.md", "1. Always read the Constitution before acting.", "1. Be consistent.", "without the rule: always read the Constitution"),
            ("business.md", "### Out of scope\n- Billing.", "", "Scope / Escopo without the subsection '### Out of scope / Fora do escopo'"),
            ("business.md", "| BR-001 | An order must", "| BR-1 | An order must", "malformed business rule ID"),
            ("business.md", "| Order | A customer's purchase request | `Order` |", "", "Domain glossary / Glossário do domínio has no term"),
            ("business.md", "## Domain glossary", "## Words", "required section missing: ## Domain glossary / Glossário do domínio"),
            ("architecture.md", "| Layer | Technology | Version | Source |\n| ----- | ---------- | ------- | ------ |\n| Backend | Node.js | 20 | package.json |",
             "| Layer | Technology | Source |\n| ----- | ---------- | ------ |\n| Backend | Node.js | package.json |", "Tech stack without the 'Version / Versão' column"),
            ("architecture.md", "| Backend | Node.js | 20 |", "| Backend | Node.js | - |", "Tech stack without a version for 'Node.js'"),
            ("architecture.md", "### Forbidden\n- N/A - none for now.", "", "Dependências permitidas e proibidas without the subsection '### Forbidden / Proibidas'"),
            ("architecture.md", "## Data architecture\n\n- PostgreSQL with versioned migrations.", "## Data architecture\n", "empty section: ## Data architecture / Arquitetura de dados"),
        ]
        for name, old, new, expected in cases:
            body = BODIES_EN[name]
            self.assertIn(old, body, old)
            errors, _ = self.gate_doc(name, body.replace(old, new))
            self.assertTrue(any(expected in e for e in errors), (expected, errors))
        errors, _ = self.gate_doc("guidelines.md", GUIDELINES_EN)
        self.assertEqual(errors, [])

    def test_english_prose_heuristics(self):
        base = GUIDELINES_EN
        for old, new in [
            ("- Secrets only in environment variables or in the vault.", "- Credentials only in environment variables."),
            ("- Every external input is validated by schema at the edge.", "- The API validates every user input by schema."),
            ("- Personal data is masked in the logs.", "- GDPR fields are masked in the logs."),
            ("1. Always read the Constitution before acting.", "1. The Constitution is consulted before acting, always."),
        ]:
            errors, warnings = self.gate_doc("guidelines.md", base.replace(old, new))
            self.assertEqual(errors, [], new)
        # regra sem verbo normativo: aviso, como em português; regra revogada não avisa
        body = BUSINESS_EN.replace("| BR-002 | No order is shipped without approval; only the operator approves. | PO |",
                                   "| BR-002 | Orders of the month. | PO |\n| BR-003 | Orders of the year (revoked on 2026-09-01). | PO |")
        errors, warnings = self.gate_doc("business.md", body)
        self.assertEqual(errors, [])
        self.assertEqual(sum("has no normative verb" in w for w in warnings), 1, warnings)
        self.assertTrue(any("BR-002" in w for w in warnings))
        errors, warnings = self.gate_doc("business.md", BUSINESS_EN)
        self.assertEqual((errors, warnings), ([], []))
        # requisitos não funcionais: os quatro atributos em inglês; sem um deles, aviso
        errors, warnings = self.gate_doc("architecture.md", ARCHITECTURE_EN)
        self.assertEqual((errors, warnings), ([], []))
        errors, warnings = self.gate_doc("architecture.md", ARCHITECTURE_EN.replace("| Scalability | horizontal autoscaling | load test |\n", ""))
        self.assertTrue(any("Non-functional requirements / Requisitos não funcionais do not cover: scalability" in w for w in warnings), warnings)

    def test_mixed_documents_pass(self):
        mixed_g = (GUIDELINES_EN.replace("## Security rules (non-negotiable)", "## Regras de segurança (inegociáveis)")
                   .replace("## Change history", "## Histórico de alterações")
                   .replace("### Input validation", "### Validação de entrada"))
        mixed_b = BUSINESS_EN.replace("### Out of scope", "### Fora do escopo").replace("| ID | Rule | Source |", "| ID | Regra | Origem |")
        mixed_a = ARCHITECTURE_EN.replace("| Layer | Technology | Version | Source |", "| Camada | Tecnologia | Versão | Origem |").replace("### Allowed", "### Permitidas")
        for name, body in (("guidelines.md", mixed_g), ("business.md", mixed_b), ("architecture.md", mixed_a)):
            # cabeçalho misto: chaves em português num documento de títulos em inglês
            write(self.doc(name), head(name[:-3], self.hashes[name], english=False) + body)
        rc, out = self.run_main()
        self.assertEqual(rc, 0, out)
        self.assertIn("0 error(s), 0 warning(s)", out)

    def test_portuguese_documents_still_pass(self):
        write(self.doc("guidelines.md"), head("guidelines", self.hashes["guidelines.md"], english=False) + GUIDELINES_PT)
        rc, out = self.run_main(idioma="pt-BR")
        self.assertEqual(rc, 0, out)
        self.assertIn("[OK] guidelines.md", out)
        self.assertEqual(al.canon(GUIDELINES_PT, "guidelines", values=False), GUIDELINES_PT)  # português não muda

    def test_header_checks_with_english_keys(self):
        write(self.doc("guidelines.md"), head("guidelines", self.hashes["guidelines.md"]).replace("updated_at: 2026-09-20\n", "") + GUIDELINES_EN)
        rc, out = self.run_main()
        self.assertEqual(rc, 1, out)
        self.assertIn("'updated_at / atualizado_em' missing or invalid", out)
        self.write_docs(hashes="000000000000")  # fontes mudaram, fora da carência
        rc, out = self.run_main()
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR sources changed since the last update", out)
        self.write_docs(updated="2026-06-01")
        self.assertIn("outdated: updated_at / atualizado_em 2026-06-01", self.run_main()[1])
        write(self.doc("business.md"), head("guidelines", self.hashes["business.md"]) + BUSINESS_EN)
        self.assertIn("'document / documento' = 'guidelines' differs from the file", self.run_main()[1])

    def test_stamp_keeps_the_keys_of_the_document(self):
        self.write_docs(hashes="", updated="2026-06-01")  # sem sources_hash e desatualizado
        rc, out = self.run_main("--plan")
        self.assertEqual(out.count("UPDATE"), 3, out)
        rc, out = self.run_main("--stamp", "guidelines.md,business.md,architecture.md")
        self.assertEqual(rc, 0, out)
        for name in vc.DOCS:
            stamped = read(self.doc(name))
            front = stamped.split("---\n")[1]
            self.assertEqual(front, f"document: {name[:-3]}\nproject: proj\ncreated_at: 2026-09-01\nupdated_at: {TODAY}\n"
                                    f"sources_hash: {self.hashes[name]}\n", name)
            self.assertNotIn("atualizado_em", stamped)
            self.assertNotIn("fontes_hash", stamped)
            self.assertTrue(stamped.endswith(BODIES_EN[name]))  # o corpo fica como estava (nunca canonizado no disco)
        manifest = json.loads(read(os.path.join(self.constitution, ".sources.json")))
        self.assertEqual(manifest["documentos"]["guidelines.md"]["fontes_hash"], self.hashes["guidelines.md"])  # formato do manifesto mantido
        rc, out = self.run_main("--plan")
        self.assertEqual(out.count("KEEP"), 3, out)
        self.assertEqual(self.run_main()[0], 0)
        # carimbar de novo troca o valor, sem duplicar a chave
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "5.0.0"}}\n')
        self.assertEqual(self.run_main("--stamp", "architecture.md")[0], 0)
        stamped = read(self.doc("architecture.md"))
        self.assertEqual(stamped.count("sources_hash:"), 1)
        self.assertNotIn(self.hashes["architecture.md"], stamped)

    def test_stamp_in_a_portuguese_document_and_in_a_header_without_known_keys(self):
        write(self.doc("guidelines.md"), head("guidelines", "", english=False) + GUIDELINES_PT)
        self.assertEqual(self.run_main("--stamp", "guidelines.md")[0], 0)  # idioma inglês, documento em português
        stamped = read(self.doc("guidelines.md"))
        self.assertIn(f"atualizado_em: {TODAY}\nfontes_hash: {self.hashes['guidelines.md']}\n", stamped)
        self.assertNotIn("updated_at", stamped)
        self.assertNotIn("sources_hash", stamped)
        # cabeçalho sem nenhuma chave conhecida: a chave nova segue o idioma dos artefatos
        for idioma, keys in (("en", ("updated_at:", "sources_hash:")), ("es", ("updated_at:", "sources_hash:")),
                             ("pt-BR", ("atualizado_em:", "fontes_hash:"))):
            write(self.doc("business.md"), "---\nowner: team\n---\n\n" + BUSINESS_EN)
            self.assertEqual(self.run_main("--stamp", "business.md", idioma=idioma)[0], 0)
            stamped = read(self.doc("business.md"))
            for key in keys:
                self.assertEqual(stamped.count(key), 1, (idioma, stamped[:120]))
            self.assertLess(stamped.index(keys[0]), stamped.index(keys[1]))

    def test_plan_names_the_sections_as_the_document_writes_them(self):
        self.assertEqual(self.run_main("--stamp", "guidelines.md,business.md,architecture.md")[0], 0)
        write(os.path.join(self.root, "package.json"), '{"name": "proj", "dependencies": {"express": "5.0.0"}}\n')
        rc, out = self.run_main("--plan", "--today", "2026-10-10")
        g = out.split("Constitution/guidelines.md")[1].split("Constitution/business.md")[0]
        self.assertIn("UPDATE", out)
        self.assertIn("review only the sections: Code standards, Test strategy", g)
        a = out.split("Constitution/architecture.md")[1]
        self.assertIn("review only the sections: Allowed and forbidden dependencies, Tech stack", a)

    def test_digest_reads_english_documents(self):
        rc, out = self.run_main("--digest", "specify")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("section missing", out)
        self.assertIn("## business.md › Business rules", out)
        self.assertIn("| BR-001 | An order must have at least one item. | PO |", out)
        self.assertIn("## architecture.md › Components and responsibilities", out)
        self.assertIn("### In scope", out)  # o recorte sai como o documento foi escrito
        rc, out = self.run_main("--digest", "tests")
        self.assertIn("### Local execution", out)
        self.assertIn("## guidelines.md › Security rules", out)
        rc, out = self.run_main("--digest", "plan")
        self.assertIn("(whole document)", out)
        self.assertIn("## Allowed and forbidden dependencies", out)

    def test_content_language_check_is_symmetric(self):
        body = GUIDELINES_EN + "\n" + ENGLISH_PROSE + "\n"
        _, warnings = self.gate_doc("guidelines.md", body, idioma="pt-BR")
        self.assertTrue(any("seems to be in English" in w for w in warnings), warnings)
        for idioma in ("en", "en-US", "es"):
            _, warnings = self.gate_doc("guidelines.md", body, idioma=idioma)
            self.assertFalse(any("seems to be in" in w for w in warnings), (idioma, warnings))
        body = GUIDELINES_PT + "\n" + PORTUGUESE_PROSE + "\n"
        _, warnings = self.gate_doc("guidelines.md", body, idioma="en")
        self.assertTrue(any("seems to be in Portuguese" in w for w in warnings), warnings)
        for idioma in ("pt", "pt-BR", "es", "fr"):
            _, warnings = self.gate_doc("guidelines.md", body, idioma=idioma)
            self.assertFalse(any("seems to be in" in w for w in warnings), (idioma, warnings))


class TestLanguageHelpers(unittest.TestCase):

    def test_language_predicates(self):
        for code in ("pt", "pt-BR", "PT_br", "português", "Portuguese"):
            self.assertTrue(vj.is_portuguese(code), code)
        for code in ("en", "en-US", "es", "", None):
            self.assertFalse(vj.is_portuguese(code), code)  # sem idioma: o padrão é inglês
        for code in ("en", "EN-us", "english", "", None):
            self.assertTrue(vj.is_english(code), code)
        self.assertFalse(vj.is_english("es"))
        self.assertEqual(vj.resolved_language("es"), "es")
        self.assertTrue(vj.resolved_language(None))

    def test_language_issue(self):
        self.assertTrue(vj.language_warning(ENGLISH_PROSE))
        self.assertFalse(vj.language_warning(PORTUGUESE_PROSE))
        self.assertTrue(vj.portuguese_warning(PORTUGUESE_PROSE))
        self.assertFalse(vj.portuguese_warning(ENGLISH_PROSE))
        self.assertIn("seems to be in English", vj.language_issue(ENGLISH_PROSE, "pt-BR"))
        self.assertIn("seems to be in Portuguese", vj.language_issue(PORTUGUESE_PROSE, "en"))
        self.assertIsNone(vj.language_issue(ENGLISH_PROSE, "en"))
        self.assertIsNone(vj.language_issue(PORTUGUESE_PROSE, "pt"))
        self.assertIsNone(vj.language_issue(ENGLISH_PROSE, "es"))
        self.assertIsNone(vj.language_issue(PORTUGUESE_PROSE, "es"))


# --------------------------------------------------------------------------- #
# Histórico do card do Jira
# --------------------------------------------------------------------------- #

class TestEnglishJiraCard(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.today = datetime.date.fromisoformat(TODAY)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, content, idioma="en", name="nn-1234.md"):
        path = os.path.join(self.tmp.name, "Constitution", "jira", name)
        write(path, content)
        return vj.check(path, self.today, idioma)

    def test_english_card_passes(self):
        self.assertEqual(self.check(JIRA_EN), ([], []))
        self.assertEqual(self.check(JIRA_EN, name="nn-1234_v2.md"), ([], []))

    def test_portuguese_card_still_passes(self):
        self.assertEqual(self.check(JIRA_PT, idioma="pt-BR"), ([], []))
        self.assertEqual(al.canon(JIRA_PT, "jira"), JIRA_PT)

    def test_mixed_card_passes(self):
        mixed = (JIRA_EN.replace("## Metadata", "## Metadados").replace("| Key | NN-1234 |", "| Chave | NN-1234 |")
                 .replace("## Gaps and questions", "## Lacunas e dúvidas").replace("created_at:", "criado_em:")
                 .replace("| Source code | Analyzed |", "| Código-fonte | Analyzed |"))
        self.assertEqual(self.check(mixed), ([], []))

    def test_missing_section_row_or_value_fails_like_in_portuguese(self):
        cases = [
            ("## Gaps and questions", "## Open points", "required section missing: ## Gaps and questions / Lacunas e dúvidas"),
            ("## Code enrichment", "## Code", "required section missing: ## Code enrichment / Enriquecimento pelo código"),
            ("| Key | NN-1234 |\n", "", "Metadata / Metadados without the 'Key / Chave' row"),
            ("| Key | NN-1234 |", "| Key | NN-9 |", "Metadata / Metadados 'Key / Chave' = 'NN-9' differs from the file"),
            ("key: NN-1234", "key: NN-9", "header: 'key / chave' = 'NN-9' differs from the file name"),
            ("created_at: 2026-09-20\n", "", "'created_at / criado_em' missing or invalid"),
            ("updated_at: 2026-09-21", "updated_at: 2026-09-10", "'updated_at / atualizado_em' (2026-09-10) is earlier than 'created_at / criado_em'"),
            ("# NN-1234 - Export", "# Export", "title must start with the key 'NN-1234'"),
            ("The operator needs a CSV export of the approved orders of the month.", "", "empty section: ## Summary / Resumo"),
        ]
        for old, new, expected in cases:
            self.assertIn(old, JIRA_EN, old)
            errors, _ = self.check(JIRA_EN.replace(old, new))
            self.assertTrue(any(expected in e for e in errors), (expected, errors))

    def test_code_enrichment_in_english(self):
        start, end = JIRA_EN.index("### Related files"), JIRA_EN.index("## Dependencies and links")
        no_files = JIRA_EN[:start] + "- [pattern to follow, with a `path:line` reference]\n- `path/file.ext` - [why]\n\n" + JIRA_EN[end:]
        errors, _ = self.check(no_files)
        self.assertTrue(any("cites no file and does not declare" in e for e in errors), errors)
        self.assertTrue(any("'Source code / Código-fonte: Analyzed / Analisado' but no file" in e for e in errors), errors)
        no_access = JIRA_EN[:start] + "No access to the source code: the repository is not in the workspace.\n\n" + JIRA_EN[end:]
        errors, _ = self.check(no_access.replace("| Source code | Analyzed |", "| Source code | No access |"))
        self.assertEqual(errors, [])
        errors, _ = self.check(JIRA_EN.replace("| Source code | Analyzed |", "| Source code | No access |"))
        self.assertTrue(any("'Source code / Código-fonte: No access / Sem acesso' but the enrichment cites files" in e for e in errors), errors)
        for text in ("No access to the source code: x", "no access to the code", "Without access to the source code",
                     "Sem acesso ao código-fonte: x", "sem acesso ao codigo", "Sem acesso to the source code"):
            self.assertTrue(vj.NO_CODE_RE.search(text), text)

    def test_criteria_and_language_warnings(self):
        _, warnings = self.check(JIRA_EN.replace("- [ ] The file has one row per order item (Jira)", "The file has one row per item."))
        self.assertTrue(any("'Acceptance criteria / Critérios de aceite' lists no item" in w for w in warnings), warnings)
        _, warnings = self.check(JIRA_EN + "\n" + ENGLISH_PROSE + "\n", idioma="pt-BR")
        self.assertTrue(any("seems to be in English" in w for w in warnings), warnings)
        _, warnings = self.check(JIRA_PT + "\n" + PORTUGUESE_PROSE + "\n", idioma="en")
        self.assertTrue(any("seems to be in Portuguese" in w for w in warnings), warnings)
        self.assertEqual(self.check(JIRA_PT + "\n" + PORTUGUESE_PROSE + "\n", idioma="es"), ([], []))

    def test_gate_with_the_card(self):
        env = ConstitutionEnv("setUp")
        env.setUp()
        try:
            write(os.path.join(env.constitution, "jira", "nn-1234.md"), JIRA_EN)
            rc, out = env.run_main("--jira", "NN-1234")
            self.assertEqual(rc, 0, out)
            self.assertIn("[OK] jira/nn-1234.md", out)
            write(os.path.join(env.constitution, "jira", "nn-1234.md"), JIRA_EN.replace("## Summary", "## Overview"))
            rc, out = env.run_main("--jira", "NN-1234")
            self.assertEqual(rc, 1, out)
            self.assertIn("required section missing: ## Summary / Resumo", out)
        finally:
            env.tearDown()


if __name__ == "__main__":
    unittest.main()
