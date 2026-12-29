# Interactive UAT and fix plans (orchestrator)

Complement to the Execute for user-facing features with complex behavior (UI flows, interaction, visual). It is run by the **orchestrator**, after the Verifier, and only when SKILL.md indicates UAT for the scope. Backend-only or infrastructure-only work does not need this. Explicit triggers: "UAT", "test with me", "me guie por isso" ("walk me through this").

---

## 1. Interactive UAT

For each testable deliverable, present one test at a time:

```
Test [N]: [Test name]

Expected: [What should happen - specific and observable]

→ Does this work? Describe what you see.
```

Wait for the user's answer:

| User says                      | Interpret as            |
| ------------------------------ | ----------------------- |
| "sim", "passou", "funciona", "próximo" / "yes", "pass", "works", "next" | ✅ Pass                 |
| "pular", "não consigo testar", "n/a" / "skip", "can't test" | ⏭️ Skip                 |
| Anything else                  | ❌ Issue - record it verbatim |

**Severity inference (never ask the user for the severity):**

| User's description contains             | Inferred severity |
| --------------------------------------- | ----------------- |
| crash, erro, exceção, falha, quebrado / crash, error, exception, failure, broken | Blocker           |
| não funciona, errado, faltando, não consigo / doesn't work, wrong, missing, can't | Major             |
| lento, estranho, fora, pequeno, leve / slow, weird, off, small, slight | Minor             |
| cor, fonte, espaçamento, alinhamento, visual / color, font, spacing, alignment, visual | Cosmetic          |
| (it is not clear)                       | Major (default)   |

## 2. Fix plans (UAT or Verifier)

For each issue found in the UAT or gap ranked by the Verifier:

1. **Diagnose** - Analyze the code to find the root cause
2. **Create a fix task** - Write a task definition with:
   - What: The specific fix
   - Where: File paths
   - Verify: How to prove that the fix works
   - Done when: Acceptance criteria of the fix
3. **Follow the transition rule of SKILL.md** - in confirmed mode, show the fix tasks to the user for approval before executing them; in automatic mode, announce them in one line and proceed with the fix→re-verify loop (max. 3 iterations)

Fix tasks follow the same format as normal tasks and are executed through the cycle of the implementation phase, test first: a fix that changes behavior starts with the test that reproduces the issue, seen failing (`run_gate.py --level red`); a fix that only adds a missing test for behavior that already exists has no red and gives the reason to its gate (`--no-red "<reason>"`).

**Guard:** At most 3 diagnosis iterations per issue. If the root cause is not found after 3 attempts, flag it for human investigation. The same 3-iteration limit applies to the Verifier's fix→re-verify cycle: if the gaps persist after 3 rounds, escalate to the user instead of continuing in a loop. <!-- stop:diagnosis-limit -->
