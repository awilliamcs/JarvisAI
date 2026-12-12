## This stage: record the approval in the checkpoints

The planning of this card was approved by a person. Your only work is to record that approval in the checkpoints of the artifacts, exactly as given here - nothing else changes in the documents.

| | |
| --- | --- |
| Approved by | {{approver}} |
| Reference of the OK | {{reference}} |
| Date | {{approved_at}} |
| Value of the approval fields | `{{approval_mark}}` |

1. In `clarify.md`, mark the developer checkpoint as `Approved`, with the verifier field = `{{approval_mark}}` and the date above (`{{dev_references}}/specify.md` says where the checkpoint is).
2. If the feature has a `plan.md`, mark its Architectural Review as `Approved`, with the reviewer field = `{{approval_mark}}` and the same date (`{{dev_references}}/plan.md`).
3. Record the transition: `decisions_log.py add {{key}} --stage Specify --kind flow --context "Planning approved in the thread" --question "Approve the card for development?" --decision "Approved by {{approver}} ({{reference}})" --by user`.

Copy the value of the approval fields character by character. Do not approve on any other basis; if the table above has an empty approver or reference, stop with `failed`.

**Exit gate:** `python3 {{jarvis_root}}/scripts/validate_spec.py {{key}} --checkpoint --company {{company}} --root {{root}}` exits with 0; with a `plan.md`, also `validate_plan.py {{key}} --checkpoint`.
