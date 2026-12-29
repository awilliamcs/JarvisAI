# Plan - templates

Templates of the artifacts written by the Plan phase. Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. Portuguese structure — used when the artifacts' language is Portuguese (`pt`, `pt-BR`...). English structure (the default, for every other language): [plan-template.md](plan-template.md). The gate (`validate_plan.py`) accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`). The content follows the artifacts' language.

---

## Template: `<artefatos>/Plan/[ID_Task]/plan.md`

````markdown
# Plan de [Feature]

**Spec**: `<artefatos>/Plan/[ID_Task]/spec.md`
**Status**: Rascunho | Aprovado

---

## Visão Geral da Arquitetura

[Brief description of the architectural approach]

```mermaid
graph TD
    A[Ação do Usuário] --> B[Componente A]
    B --> C[Camada de Serviço]
    C --> D[Armazenamento de Dados]
    B --> E[Componente B]
```

---

## Decisões Arquiteturais

| Decisão              | Escolha               | Alternativas descartadas | Justificativa       |
| -------------------- | --------------------- | ------------------------ | ------------------- |
| [What we decided]    | [What we chose]       | [What else was evaluated] | [Why - brief]      |

> **Project-level decisions:** If a decision here establishes a convention, pattern or constraint that future features must follow, record it with `state_memory.py decision add`, which appends the next `AD-NNN` to `<artefatos>/state.md` (see [memory.md](memory.md)). Decisions local to the feature stay only in this table.

---

## Análise de Reúso de Código

### Componentes Existentes a Aproveitar

| Componente              | Localização         | Como Usar                         |
| ----------------------- | ------------------- | --------------------------------- |
| [Existing Component]    | `src/path/to/file`  | [Extend/Import/Reference]         |
| [Existing Utility]      | `src/utils/file`    | [How it helps]                    |
| [Existing Pattern]      | `src/patterns/file` | [Apply the same pattern]          |

### Pontos de Integração

| Sistema            | Método de Integração                            |
| ------------------ | ----------------------------------------------- |
| [Existing API]     | [How the new feature connects]                  |
| [Database]         | [How the data connects to the existing schemas] |

---

## Componentes

### [Component Name]

- **Propósito**: [What this component does - one sentence]
- **Localização**: `src/path/to/component/`
- **Interfaces**:
  - `methodName(param: Type): ReturnType` - [description]
  - `methodName(param: Type): ReturnType` - [description]
- **Dependências**: [What it needs in order to work]
- **Reutiliza**: [Existing code it builds on]

### [Component Name]

- **Propósito**: [What this component does]
- **Localização**: `src/path/to/component/`
- **Interfaces**:
  - `methodName(param: Type): ReturnType`
- **Dependências**: [Dependencies]
- **Reutiliza**: [Existing code]

---

## Cobertura de Requisitos

| Requisito   | Componente(s) / Contrato(s)          |
| ----------- | ------------------------------------ |
| [FEAT]-01   | [Component A, `POST /recurso`]       |

---

## Modelos de Dados

<!-- No new or changed data: replace the content with "N/A porque ..." -->

### [Model Name]

```typescript
interface ModelName {
  id: string
  field1: string
  field2: number
  createdAt: Date
}
```

**Restrições**: [required, unique, ranges]
**Relacionamentos**: [How this model relates to other models]
**Impacto no schema**: [New migration / change / backfill / none]

---

## Contratos de API

<!-- No new or changed boundary: replace the content with "N/A porque ..." -->

| Operação                | Tipo           | Entrada                   | Saída                    | Erros                          | Compatibilidade        |
| ----------------------- | -------------- | ------------------------- | ------------------------ | ------------------------------ | ---------------------- |
| [`POST /v1/recurso`]    | [HTTP/event/gRPC/module] | [body/params, validations] | [status + body]   | [error codes and format]       | [New / compatible / breaking + migration] |

[Reference to the formal artifact (OpenAPI/AsyncAPI/proto), if any]

---

## Dependências

<!-- No dependencies beyond those already in use: replace the content with "N/A porque ..." -->

| Dependência      | Tipo                                   | Nova/Existente | Permitida no Constitution | Observação            |
| ---------------- | -------------------------------------- | -------------- | ------------------------- | --------------------- |
| [name@version]   | [Library/Service/External API/Infra/Feature] | [Nova/Existente] | [Sim/Emenda aprovada] | [Usage, risk, fallback] |

---

## Estratégia de Tratamento de Erros

| Cenário de Erro | Tratamento        | Impacto no Usuário   |
| --------------- | ----------------- | -------------------- |
| [Scenario 1]    | [How it is handled] | [What the user sees] |
| [Scenario 2]    | [How it is handled] | [What the user sees] |

---

## Riscos e Preocupações

| Preocupação | Localização (file:line) | Impacto | Mitigação |
| ----------- | ----------------------- | ------- | --------- |
| [Fragile code / technical debt / security / performance / test gap] | `src/path/file.ts:42` | [What breaks or degrades] | [How the plan or a follow-up task deals with it] |

> "Nenhuma encontrada" (none found) is a valid entry.

---

## Revisão Arquitetural

**Solidez**
- [ ] Decisões dentro do Constitution e das `AD-NNN` ativas
- [ ] Todo Requirement ID da spec tem destino em Cobertura de Requisitos
- [ ] Contratos de API e modelos de dados consistentes entre si
- [ ] Componentes com responsabilidade única, sem sobreposição
- [ ] NFRs tocados pela feature têm resposta no plano

**Prevenção de riscos**
- [ ] Toda preocupação tem mitigação
- [ ] Mudanças incompatíveis, migrações e pontos únicos de falha têm estratégia de rollback/compatibilidade
- [ ] Superfícies sensíveis revisadas (`security-specialist` quando aplicável)
- [ ] Nenhuma dependência fora do Constitution

**Achados da revisão**: [What the reviewer raised and how it was handled - or "Nenhum"]

**Status**: Pendente | Aprovado
**Revisado por**: [name | avanço automático autorizado pelo usuário ("<trecho literal do prompt>")]
**Data**: [AAAA-MM-DD]
````
