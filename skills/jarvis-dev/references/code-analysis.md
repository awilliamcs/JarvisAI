# Code Analysis Tools

Locate before you read. Navigating the code (a whole file read to find one function, blind `cat`/`sed`, the same file reread by several agents) was 38% of the content that entered the context of the features. The order below exists to cut that.

## Tool Priority

1. **Code graph** (`code_graph.py`) - index of the repository: symbols with signature and lines, imports, tests, routes
2. **ast-grep** (`sg`) - structural search by pattern
3. **ripgrep** (`rg`) - fast text search
4. **grep** - standard text search (always available)

## Code graph

`python3 <jarvis-root>/scripts/code_graph.py <consulta> --root <repositório> --company <id>` - stdlib only, no installation. The index updates itself on every query (only the files that changed) and is kept in `<artefatos>/Constitution/.code-graph.json`. Languages with symbols and imports: Go, TypeScript/JavaScript (ts, tsx, js, jsx, vue) and Python; C#, Java and Kotlin with approximate symbols. Other extensions: use tools 2-4.

| Instead of | Use | Returns |
| --------- | --- | ------- |
| Reading the whole file to see what it has | `outline <arquivo>...` | Symbols with signature and `Lini-fim`, what it imports, who uses it, the tests |
| Blind `cat` / `sed -n` to find a function | `symbol <Nome>` (accepts `Tipo.metodo`, `--file <f>`) | Where it is defined and only its body, with line numbers |
| `grep -rn Nome` to find who calls it | `usages <Nome>` | `arquivo:linha` of the uses, within the reach of the imports |
| Sweeping to know what breaks | `impact <arquivo>...` or `impact --range A..B` | Dependents by import (up to 3 levels) and the tests |
| Guessing which tests to run | `tests-for <arquivo>...` | Tests that reach the files |
| Sweeping the repository for the terms of a card | `search <termo>...` | Files and symbols whose name matches |
| Rediscovering the context of a task | `slice --where "<arquivos>"` or `slice <feature> --task T3` | Outline of the files in `Where`, who uses them, neighboring tests; new file = neighbors to follow the pattern |
| Looking for a broken contract after a diff | `callers --range A..B` | Changed exported symbols and who uses them outside the diff; symbol removed and still used |
| Asking who touched it before | `features <arquivo>...` | Previous features (`Refs:` and `**Hash**`) that touched the files, with the path of the spec |
| Listing folders to understand the project | `structure` (`--md` = block for `architecture.md`) | Folders with code, dependencies between them, most used files, routes |

The older Portuguese names (`simbolo`, `usos`, `impacto`, `testes-de`, `buscar`, `recorte`, `chamadores`, `estrutura`, `conferir`; `--arquivo`, `--corpo`, `--sem-corpo`, `--linhas`, `--nivel`) are still accepted as aliases.

The output is short on purpose, because it also enters the context: lists cut at 20 lines (`--max N`), body of `symbol` at 60 (`--lines N`), one-line footer. **One query per question**: do not run `outline` on a file that you are going to read in full anyway, nor `symbol` on an excerpt that is already in the context. After locating, read **only the excerpt** (`Read` with `offset`/`limit`, or the body that `symbol` already returned).

## Doubt rule: trust the graph or consult the code

Every answer ends with a line that carries the **validity** (`current` or `stale`) and the **confidence** (`exact` or `by name`).

- **`exact`**: definitions, line ranges and imports - they come from the file itself.
- **`by name`**: `usages`, `callers` and `search` match by name; there may be extras (homonym) or misses (reflection, dynamic call, string).

**You can trust it without rereading:** locating where something is, listing what exists, estimating the blast radius, choosing the tests.

**Reread the real code, always:**

1. before **editing** an excerpt;
2. before citing **`arquivo:linha` as evidence** (Verifier, Validation, PR) - the graph locates, it never proves;
3. when the answer is **`by name`** and you are going to assert something based on it ("nobody else calls it");
4. when the answer says **`stale`**;
5. when the query comes back **empty** - absence in the graph does not prove absence in the code: confirm with `rg`/`grep`;
6. when the graph and the **Constitution** contradict each other - follow the code, and record the divergence ([knowledge-chain.md](knowledge-chain.md)).

When in doubt between the information you have and a new query: if the next step is to **decide where to look**, use what you have; if it is to **write code or assert a fact**, consult the code.

## ast-grep, ripgrep and grep

For what the graph does not cover - content (messages, strings, SQL, configuration), structural patterns and languages outside the index. Graceful degradation:

```bash
if command -v sg >/dev/null 2>&1; then    # structural search
  sg -p 'function $NAME($$$) { $$$ }'
elif command -v rg >/dev/null 2>&1; then  # fast text
  rg '^function\s+\w+\(' -t ts
else
  grep -rn '^function ' --include="*.ts" src
fi
```

- Limit it to the project's code extensions and folders; exclude `node_modules`, `vendor`, `dist`, `build`, `.git`.
- Prefer specific patterns; ask only for the file names (`-l`) when the question is "where".
- Without ast-grep, warn once per session: `⚠️ ast-grep not detected (https://ast-grep.github.io/guide/quick-start.html)`.
