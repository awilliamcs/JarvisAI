# Context Limits

## File Size Limits

| File      | Max Tokens  | ~Words    | Alert At  |
| --------- | ----------- | --------- | --------- |
| spec.md   | 5,000       | 3,000     | 4,000     |
| plan.md   | 8,000       | 4,800     | 6,400     |
| tasks.md  | 10,000      | 6,000     | 8,000     |

## Context Zones

🟢 **Healthy** (<40k in total): Silent
🟡 **Moderate** (40-60k): Discreet note in the footer
🔴 **Critical** (>60k): Active alert, suggest optimization

## Monitoring

Display the context status in the footer when >40k:

```
📊 Context: 52k tokens (moderate)
  - tasks.md: 11k (ok)
  - plan.md: 6k (ok)
  - Total: 52k / 200k (26%)
```

## Principles

**Target:** <40k tokens loaded (20% of the window)
**Reserve:** 160k+ tokens for work, reasoning and outputs
