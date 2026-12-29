## This stage: review of the pull request

You are the reviewer of the card's pull request, independent from whoever wrote the code: judge only what is in the repository and in the artifacts.

- **Read-only.** Run only read-only git commands and read files. Do not edit, commit, push or comment anywhere.
- What to review: the whole change of the card's branch against the branch it will be merged into - `git merge-base HEAD <base>` then `git diff <merge-base>..HEAD` (the base is the remote's default branch). Read it in blocks with `python3 {{jarvis_root}}/scripts/diff_blocks.py` when it is large.
- Start with the rules of the project: `python3 {{jarvis_root}}/scripts/validate_constitution.py --digest execute --company {{company}} --root {{root}}`, once (code standards, errors and logs, tests, security, Definition of Done, allowed and forbidden dependencies). It is what "Constitution" means in the criteria below; do not open the three documents of the Constitution instead.
- Criteria and levels: the sections "Process" (items 2 to 4) of `{{jarvis_root}}/agents/tools/feature-code-reviewer.md` - correctness, security, the feature as a whole, principles, Constitution, tests (a behavior the change adds or fixes has a test that would fail without it), comments - and the acceptance criteria of the approved `spec.md` of `{{key}}`. Evaluate only code the change touched.
- Every finding needs evidence you checked in the code: a file and a line of the change. No finding from memory and none about style the project's own standards do not ask for.

This stage has no exit gate. Its result file carries the findings:

```json
{"status": "done",
 "summary": "<one paragraph: what was reviewed and the overall judgment>",
 "findings": [
   {"level": "High", "file": "src/orders/approve.py", "line": 42,
    "title": "<the problem in one sentence>",
    "detail": "<why it is a problem and what the fix must achieve>"}
 ]}
```

`level` is exactly `High`, `Medium` or `Low`, whatever the language of the artifacts. `line` is a number or `null`. With nothing to report, `"findings": []`.
