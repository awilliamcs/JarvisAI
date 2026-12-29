# Constitution - Templates (Portuguese structure)

Portuguese structure — used when the artifacts' language is Portuguese (`pt`, `pt-BR`...). English structure (the default, for every other language): [constitution-templates.md](constitution-templates.md). The gate accepts both; do not rename headings, labels or front matter keys (the pairs are in `scripts/labels/guidelines.json`, `business.json` and `architecture.json`).

Templates of the three Constitution documents, written to `<artefatos>/Constitution/`. The titles of the `##` and `###` sections are checked by `validate_constitution.py`. Do not rename those titles. You may add text after the title (e.g. `## Regras de segurança (inegociáveis)`) and create extra subsections.

**Mandatory header in all the files** (YAML frontmatter on the first line):

- `criado_em`: date of the first generation. It never changes.
- `atualizado_em`: date of the last generation or update (> 45 days = stale; up to 4 days = grace period, changed sources do not call for an update).
- `fontes_hash`: hash of the source files **of this document** at the time of the last update, written by `validate_constitution.py --stamp <doc>.md` (which also records the hash of each file in `Constitution/.sources.json`). Sources changed since then and a document more than 4 days old = the plan says UPDATE, listing the files and the sections to review. Do not fill it in by hand: run `--stamp` when you finish each document.

**Filling rules:**

- Write in the company's language (`language` of the configuration file, English when none is set; or in the language the user asked for in the prompt; this file is the one for Portuguese), keeping the section titles of these templates, in a direct and decided voice: "O código deve..." (the code must...), never "seria interessante..." (it would be nice to...).
- Each statement comes from evidence (code, configuration, docs) or from a user decision. Nothing is invented.
- Not applicable? Write `N/A - <motivo>`. Never leave the section empty.
- Facts discovered in the code cite the origin in parentheses: `(package.json)`, `(.github/workflows/ci.yml:12)`.
- Be concise: tables and lists, ideally up to ~250 lines per document. The Constitution is read before every operation.

---

## guidelines.md

````markdown
---
documento: guidelines
projeto: [project name]
criado_em: [AAAA-MM-DD]
atualizado_em: [AAAA-MM-DD]
fontes_hash: [written by validate_constitution.py --stamp]
---

# Guidelines - [project name]

> Regras que todo código gerado (por humanos ou IA) deve seguir. Parte do Constitution: contexto imutável durante Specify, Plan, Tasks e Execute; só muda pela etapa Constitution.

## Princípios de engenharia

- [e.g.: Simplicity first (KISS/YAGNI) - the simplest solution that meets the spec]
- [e.g.: SOLID in the domain and application layers]
- [e.g.: Test-first - the failing test comes before the code]

## Padrões de código

| Aspecto | Regra | Ferramenta / origem |
| ------- | ----- | ------------------- |
| Nomenclatura | [e.g.: camelCase for variables, PascalCase for types, kebab-case files] | [e.g.: .eslintrc] |
| Formatação | [e.g.: Prettier, 2 spaces, 120 columns] | [e.g.: .prettierrc] |
| Linters | [e.g.: ESLint strict; zero warnings in CI] | [e.g.: package.json scripts.lint] |
| Idioma | [e.g.: code and identifiers in English; user-facing messages in Portuguese] | [user decision] |
| [e.g.: Design system] | [e.g.: only the components of the design system - one line; the detail stays in the instruction file] | [e.g.: CLAUDE.md › Design system] |

## Tratamento de erros e logs

- [e.g.: Domain errors as their own types; never swallow exceptions]
- [e.g.: API error envelope: `{ code, message, details }`]
- [e.g.: Structured JSON logs with a correlation id; levels ERROR/WARN/INFO/DEBUG]
- [e.g.: Never log secrets, tokens or personal data]

## Estratégia de testes

| Tipo | Escopo | Ferramenta | Obrigatório quando |
| ---- | ------ | ---------- | ------------------ |
| Unitário | [domain rules] | [e.g.: Vitest] | [always] |
| Integração | [repositories, APIs] | [e.g.: Testcontainers] | [access to a database or external service] |
| E2E | [critical flows] | [e.g.: Cypress] | [P1 journeys] |

- **Cobertura mínima:** [e.g.: 80% of lines in new code; 100% in the BR-* business rules]
- [e.g.: Tests derive from the spec's acceptance criteria; they never mirror the implementation]

## Regras de segurança

Inegociáveis: nenhuma tarefa é concluída violando uma delas.

### Autenticação e autorização
- [e.g.: Every route requires authentication, except those listed in architecture.md; authorization checked on the server by role]

### Validação de entrada
- [e.g.: Every external input is validated by schema at the edge (OWASP ASVS V5); queries always parameterized]

### Gestão de segredos
- [e.g.: Secrets only in environment variables / vault; never in the repository, in logs or in error messages]

### Proteção de dados sensíveis (LGPD)
- [e.g.: Personal data classified; masked in logs; encrypted at rest; retention as per business.md]

## Padrões de API

- [e.g.: REST, plural resources, versioning in the path `/v1`]
- [e.g.: Cursor pagination; dates in ISO-8601 UTC; idempotency key on payment POSTs]
- [e.g.: The OpenAPI contract is the source of truth]

## Versionamento

- **Branches:** [e.g.: trunk-based; `feat/<chave-jira>-<slug>`, `fix/...`]
- **Commits:** [e.g.: Conventional Commits, one atomic commit per task]
- **Pull Requests:** [e.g.: 1 approval, green CI, description with the Jira key]

## Definition of Done

- [ ] Critérios de aceite da spec atendidos e verificados pelo Verifier
- [ ] Testes passando e cobertura mínima atingida
- [ ] Lint e build sem erros
- [ ] Nenhuma regra de segurança violada; nenhum segredo no diff
- [ ] Nenhuma dependência fora da lista permitida em architecture.md
- [ ] [documentation / changelog updated, if applicable]

## Regras de operação da IA

1. **Sempre ler o Constitution antes de agir** (`guidelines.md`, `business.md`, `architecture.md`), em toda fase e em todo sub-agente.
2. **Não adicionar dependências fora das aprovadas** em `architecture.md` › Dependências permitidas e proibidas. Precisa de uma nova? Pare e pergunte.
3. **Perguntar em caso de dúvida.** Ambiguidade, conflito entre spec e Constitution ou falta de informação: pergunte ao usuário. Nunca presuma nem invente. A pergunta encerra o turno e o fluxo espera a resposta; nunca presuma que não há interlocutor - toda sessão do fluxo tem um usuário no chat.
4. O Constitution é imutável durante Specify, Plan, Tasks e Execute. Mudanças só pela etapa Constitution, com aprovação do usuário e registro em "Histórico de alterações".

## Histórico de alterações

- [AAAA-MM-DD] - criado
````

---

## business.md

````markdown
---
documento: business
projeto: [project name]
criado_em: [AAAA-MM-DD]
atualizado_em: [AAAA-MM-DD]
fontes_hash: [written by validate_constitution.py --stamp]
---

# Business - [project name]

> Contexto de negócio que guia as decisões técnicas. Parte do Constitution: contexto imutável durante Specify, Plan, Tasks e Execute; só muda pela etapa Constitution.

## Visão do produto

- **Problema:** [concrete pain the product solves]
- **Público:** [who feels the pain]
- **Proposta de valor:** [why this product solves it better]

## Objetivos e métricas de sucesso

| Objetivo | Métrica | Meta | Prazo |
| -------- | ------- | ---- | ----- |
| [e.g.: reduce the financial closing time] | [e.g.: hours per closing] | [e.g.: from 16h to 4h] | [e.g.: 2026-T4] |

## Perfis de usuários e permissões

| Perfil | Descrição | Pode | Não pode |
| ------ | --------- | ---- | -------- |
| [e.g.: Operator] | [who they are] | [allowed actions] | [forbidden actions] |

## Escopo

### Dentro do escopo
- [capability the product covers]

### Fora do escopo
- [capability explicitly excluded - and why]

## Regras de negócio

Numeradas, testáveis e estáveis: o ID nunca é reutilizado. Specs e testes referenciam o ID.

| ID | Regra | Origem |
| -- | ----- | ------ |
| BR-001 | [e.g.: An order can only be cancelled while its status is "Aguardando pagamento"] | [e.g.: PO / card NN-12] |

## Glossário do domínio

Termos que devem ser usados de forma idêntica no código, nas specs e nos testes.

| Termo | Definição | Nome no código |
| ----- | --------- | -------------- |
| [e.g.: Pedido] | [definition] | [e.g.: `Order`] |

## Restrições regulatórias e de compliance

- [e.g.: LGPD - legal basis, data subject rights, 5-year retention for tax data]
- [e.g.: PCI-DSS - card data never travels through our backend]

## Stakeholders

| Papel | Nome / time | Responsável por |
| ----- | ----------- | --------------- |
| [e.g.: Product Owner] | [name] | [priorities and business rules] |

## Histórico de alterações

- [AAAA-MM-DD] - criado
````

---

## architecture.md

````markdown
---
documento: architecture
projeto: [project name]
criado_em: [AAAA-MM-DD]
atualizado_em: [AAAA-MM-DD]
fontes_hash: [written by validate_constitution.py --stamp]
---

# Architecture - [project name]

> Como o sistema é construído. Parte do Constitution: contexto imutável durante Specify, Plan, Tasks e Execute; só muda pela etapa Constitution.

## Tech stack

| Camada | Tecnologia | Versão | Origem |
| ------ | ---------- | ------ | ------ |
| Linguagem | [e.g.: TypeScript] | [e.g.: 5.6] | [e.g.: package.json] |
| Framework | [e.g.: NestJS] | [e.g.: 10.4] | [...] |
| Banco de dados | [e.g.: PostgreSQL] | [e.g.: 16] | [e.g.: docker-compose.yml] |
| Mensageria | [e.g.: RabbitMQ or N/A - reason] | [...] | [...] |
| Infraestrutura | [e.g.: AWS ECS Fargate] | [N/A if managed] | [e.g.: infra/terraform] |

## Estilo arquitetural e padrões

| Decisão | Justificativa |
| ------- | ------------- |
| [e.g.: Modular monolith with Clean Architecture] | [e.g.: small team; module boundaries ready for future extraction] |
| [e.g.: Lightweight CQRS with MediatR] | [...] |

## Componentes e responsabilidades

<!-- Basis: `code_graph.py structure --md` (folders with code, dependencies between them, routes). Cite the folders by their real path, in backticks. -->

```mermaid
flowchart LR
  Web[Web App] --> API[API]
  API --> DB[(PostgreSQL)]
```

| Componente | Responsabilidade | Não faz |
| ---------- | ---------------- | ------- |
| [e.g.: API] | [e.g.: business rules and authentication] | [e.g.: rendering] |

## Estrutura de pastas e camadas

```
[summarized tree of the main folders]
```

- [dependency rule between layers, e.g.: domain does not import infrastructure]

**Fora do mapa** (pastas com código que não são componente): [e.g.: `scripts/` - build utilities; `docs/` - code generated from Swagger | N/A - every folder with code is in the components]

## Integrações externas e contratos

| Sistema | Direção | Protocolo / contrato | Autenticação | Falha tratada como |
| ------- | ------- | -------------------- | ------------ | ------------------ |
| [e.g.: Payment gateway] | [outbound] | [REST - openapi/pagamentos.yaml] | [OAuth2 client credentials] | [retry 3x + reprocessing queue] |

## Arquitetura de dados

- [e.g.: Database per service; versioned migrations with Flyway in db/migrations]
- [e.g.: Main entities and relationships; sensitive data flagged]
- [e.g.: Backup, retention and purge]

## Requisitos não funcionais

| Atributo | Meta | Como é medido |
| -------- | ---- | ------------- |
| Performance | [e.g.: p95 < 300 ms on the read routes] | [e.g.: APM] |
| Disponibilidade | [e.g.: 99.9% monthly] | [...] |
| Escalabilidade | [e.g.: 2k req/s with horizontal autoscaling] | [...] |
| Observabilidade | [e.g.: JSON logs, RED metrics, OpenTelemetry tracing] | [...] |

## Ambientes e CI/CD

| Ambiente | Propósito | Deploy |
| -------- | --------- | ------ |
| [e.g.: dev / hml / prod] | [...] | [e.g.: GitHub Actions on merge to main; prod with manual approval] |

- **Pipeline:** [mandatory steps: lint → tests → build → security scan → deploy]

### Execução local

> Como subir o sistema na máquina do desenvolvedor para testar à mão. É a referência para preencher o arquivo de testes de aceitação da empresa (comando de subida, porta e dependências de cada projeto). Só valores de teste - nunca segredos reais.

| Item | Como | Origem |
| ---- | ---- | ------ |
| Dependências (banco, fila, cache) | [e.g.: `docker compose up -d postgres rabbitmq`] | [e.g.: docker-compose.yml] |
| Aplicação | [e.g.: `npm run start:dev` or `dotnet run --project src/Api`] | [e.g.: package.json, launchSettings.json] |
| Porta / URL base | [e.g.: http://localhost:3000] | [...] |
| Variáveis obrigatórias | [e.g.: `DATABASE_URL=postgres://dev:dev@localhost:5432/app` (test value)] | [e.g.: .env.example] |
| Autenticação para testes | [e.g.: `POST /auth/login` with the seed user; header `Authorization: Bearer <token>`] | [...] |
| Migrações e massa de dados | [e.g.: `npm run migration:run && npm run seed`] | [...] |

## Decisões arquiteturais (ADRs)

| ADR | Título | Status | Data |
| --- | ------ | ------ | ---- |
| [e.g.: ADR-0001] | [e.g.: Adopt PostgreSQL] | [Accepted] | [AAAA-MM-DD] |

- ADRs completos em [e.g.: docs/adr/]. Decisões novas: skill `adr`.

## Dependências permitidas e proibidas

### Permitidas
| Dependência | Uso | Versão |
| ----------- | --- | ------ |
| [e.g.: zod] | [schema validation] | [^3] |

### Proibidas
| Dependência | Motivo | Alternativa |
| ----------- | ------ | ----------- |
| [e.g.: moment] | [maintenance ended; large bundle] | [date-fns] |

Dependência nova, fora das duas listas: exige aprovação do usuário e entra aqui pela etapa Constitution antes de ser usada.

## Histórico de alterações

- [AAAA-MM-DD] - criado
````
