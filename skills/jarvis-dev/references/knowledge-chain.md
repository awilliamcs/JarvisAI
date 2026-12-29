# Knowledge verification chain

When researching, designing or making any technical decision, follow this chain in strict order. Never skip steps.

```
Step 1: Already loaded    → digest of the phase's Constitution (stack, components, folders, integrations, data, CI,
                            local execution, patterns, BR rules), brief of the Jira card (validate_jira.py <CHAVE>
                            --brief; a section in full with --section), <artefatos>/state.md (Decisions), the feature's artifacts
Step 2: Codebase          → only what Step 1 does not answer: the files the feature touches, neighboring tests,
                            signatures and local patterns. Locate through the code graph (code_graph.py: outline,
                            symbol, usages, impact, search) and read only the excerpt; what the graph does not cover, rg/grep
                            (code-analysis.md)
Step 3: Project docs      → README, docs/, inline comments - only for what Steps 1-2 do not cover
Step 4: Context7 MCP      → (if available) resolve the library ID and consult the current API/patterns
Step 5: Web search        → official docs, reliable sources, community patterns
Step 6: Mark as uncertain → "I am not sure about X - this is my reasoning, but verify it"
```

**Rules:**

- **The Constitution is reused, not redone.** It exists (and is the first stage) so that the phases do not sweep the code for the same information. A fact that is in the digest is not looked up again in the code: stack and versions, where the components and the layers are, integrations, how to bring the system up, test and CI commands, code patterns. Open the code for what is specific to the feature. The dashboard counts what escapes this rule: the reads of a source file of the Constitution (manifest, CI, lint, README, instruction file) made **after** the digest was loaded, per stage and per agent ("Constitution sources re-read", in Code reading) - a number to look at before deciding that the rule holds.
- **A divergence is not fixed in silence.** If the code contradicts the Constitution (version, folder, command), follow the evidence in the current task and record the divergence: an amendment proposal when it changes a rule or dependency; a note for the next update of the Constitution in the other cases. Never edit the Constitution outside the Constitution stage.
- **The graph locates; the code proves.** The answer from `code_graph.py` serves to decide where to look. Before editing an excerpt, citing `arquivo:linha` as evidence or asserting a fact from an answer that is `by name`, `stale` or empty, read the real code ([code-analysis.md › Doubt rule](code-analysis.md#doubt-rule-trust-the-graph-or-consult-the-code)). Graph and Constitution in conflict = the code prevails, and the divergence is recorded as above.
- Never jump to Step 6 if Steps 1-5 are available.
- Step 6 is ALWAYS marked as uncertain - never presented as fact.
- **NEVER presume or invent.** If you do not find an answer, say "I don't know" or "I did not find documentation about this". Inventing APIs, patterns or behaviors causes cascading failures along plan → tasks → implementation. Uncertainty is always preferable to invention.
- **Facts you research; decisions you ask.** Everything that can be discovered by reading the environment (Constitution, code, configuration, docs, conventions) you resolve by yourself through the chain. Reserve questions to the user for genuine decisions: scope, priorities, product behavior, trade-offs.

**Search tools:** the code graph (`code_graph.py`) first; then `ast-grep`, `ripgrep` or `grep`, in that order, with graceful degradation - see [code-analysis.md](code-analysis.md).
