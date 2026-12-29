# Plan - templates

Templates of the artifacts written by the Plan phase. Mandatory reading when CREATING the artifact; when updating an existing artifact, read only the section that is going to change. English structure — used when the artifacts' language is not Portuguese (the default). Portuguese structure: [plan-template.pt-BR.md](plan-template.pt-BR.md). The gate (`validate_plan.py`) accepts both; do not rename headings, labels or statuses (the pairs are in `scripts/labels/`). The content follows the artifacts' language.

---

## Template: `<artefatos>/Plan/[ID_Task]/plan.md`

````markdown
# Plan for [Feature]

**Spec**: `<artefatos>/Plan/[ID_Task]/spec.md`
**Status**: Draft | Approved

---

## Architecture Overview

[Brief description of the architectural approach]

```mermaid
graph TD
    A[User Action] --> B[Component A]
    B --> C[Service Layer]
    C --> D[Data Storage]
    B --> E[Component B]
```

---

## Architectural Decisions

| Decision             | Choice                | Discarded alternatives   | Rationale           |
| -------------------- | --------------------- | ------------------------ | ------------------- |
| [What we decided]    | [What we chose]       | [What else was evaluated] | [Why - brief]      |

> **Project-level decisions:** If a decision here establishes a convention, pattern or constraint that future features must follow, record it with `state_memory.py decision add`, which appends the next `AD-NNN` to `<artefatos>/state.md` (see [memory.md](memory.md)). Decisions local to the feature stay only in this table.

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component               | Location            | How to Use                        |
| ----------------------- | ------------------- | --------------------------------- |
| [Existing Component]    | `src/path/to/file`  | [Extend/Import/Reference]         |
| [Existing Utility]      | `src/utils/file`    | [How it helps]                    |
| [Existing Pattern]      | `src/patterns/file` | [Apply the same pattern]          |

### Integration Points

| System             | Integration Method                              |
| ------------------ | ----------------------------------------------- |
| [Existing API]     | [How the new feature connects]                  |
| [Database]         | [How the data connects to the existing schemas] |

---

## Components

### [Component Name]

- **Purpose**: [What this component does - one sentence]
- **Location**: `src/path/to/component/`
- **Interfaces**:
  - `methodName(param: Type): ReturnType` - [description]
  - `methodName(param: Type): ReturnType` - [description]
- **Dependencies**: [What it needs in order to work]
- **Reuses**: [Existing code it builds on]

### [Component Name]

- **Purpose**: [What this component does]
- **Location**: `src/path/to/component/`
- **Interfaces**:
  - `methodName(param: Type): ReturnType`
- **Dependencies**: [Dependencies]
- **Reuses**: [Existing code]

---

## Requirements Coverage

| Requirement | Component(s) / Contract(s)           |
| ----------- | ------------------------------------ |
| [FEAT]-01   | [Component A, `POST /resource`]      |

---

## Data Models

<!-- No new or changed data: replace the content with "N/A because ..." -->

### [Model Name]

```typescript
interface ModelName {
  id: string
  field1: string
  field2: number
  createdAt: Date
}
```

**Constraints**: [required, unique, ranges]
**Relationships**: [How this model relates to other models]
**Schema impact**: [New migration / change / backfill / none]

---

## API Contracts

<!-- No new or changed boundary: replace the content with "N/A because ..." -->

| Operation               | Type           | Input                     | Output                   | Errors                         | Compatibility          |
| ----------------------- | -------------- | ------------------------- | ------------------------ | ------------------------------ | ---------------------- |
| [`POST /v1/resource`]   | [HTTP/event/gRPC/module] | [body/params, validations] | [status + body]   | [error codes and format]       | [New / compatible / breaking + migration] |

[Reference to the formal artifact (OpenAPI/AsyncAPI/proto), if any]

---

## Dependencies

<!-- No dependencies beyond those already in use: replace the content with "N/A because ..." -->

| Dependency       | Type                                   | New/Existing   | Allowed by the Constitution | Note                |
| ---------------- | -------------------------------------- | -------------- | --------------------------- | ------------------- |
| [name@version]   | [Library/Service/External API/Infra/Feature] | [New/Existing] | [Yes/Amendment approved] | [Usage, risk, fallback] |

---

## Error Handling Strategy

| Error Scenario  | Handling          | User Impact          |
| --------------- | ----------------- | -------------------- |
| [Scenario 1]    | [How it is handled] | [What the user sees] |
| [Scenario 2]    | [How it is handled] | [What the user sees] |

---

## Risks and Concerns

| Concern     | Location (file:line)    | Impact  | Mitigation |
| ----------- | ----------------------- | ------- | ---------- |
| [Fragile code / technical debt / security / performance / test gap] | `src/path/file.ts:42` | [What breaks or degrades] | [How the plan or a follow-up task deals with it] |

> "None found" is a valid entry.

---

## Architectural Review

**Soundness**
- [ ] Decisions within the Constitution and the active `AD-NNN`
- [ ] Every Requirement ID of the spec has a destination in Requirements Coverage
- [ ] API contracts and data models consistent with each other
- [ ] Components with a single responsibility, without overlap
- [ ] NFRs touched by the feature have an answer in the plan

**Risk prevention**
- [ ] Every concern has a mitigation
- [ ] Incompatible changes, migrations and single points of failure have a rollback/compatibility strategy
- [ ] Sensitive surfaces reviewed (`security-specialist` when applicable)
- [ ] No dependency outside the Constitution

**Review findings**: [What the reviewer raised and how it was handled - or "None"]

**Status**: Pending | Approved
**Reviewed by**: [name | automatic advance authorized by the user ("<literal excerpt of the prompt>")]
**Date**: [YYYY-MM-DD]
````
