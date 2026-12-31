# Handoff format & aggregation

Subagents do not see parent history. Every brief must stand alone and name the exact output contract.

## Required final message

```text
Status: PASS | ISSUES | BLOCKED
Goal: <one line from the brief>
Scope / SHAs: <exact files, diff range, or commit SHAs checked>
Method: <commands run, sample count and order when measuring>
What I did / found: <facts with file:line evidence>
Notes / deviations / risks: <concise bullets>
Suggested follow-ups: <only if needed>
```

- `PASS`: the stated bar is met with evidence.
- `ISSUES`: at least one provable defect; list every issue you can prove, not only the first.
- `BLOCKED`: cannot proceed; give the exact failing point and the input needed to unblock.

## Aggregation rules

1. **Drop evidence-less results**: discard any result that lacks the SHAs, commands, or measurement method its brief named; respawn that worker once. After a second miss, record a gap. A gap does not count as a pass.
2. **Coverage before conclusion**: for a coverage fan-out, every required slice needs a result; for a race, apply the selection rule declared before spawning (`first pass`, `rank all`, or `best-of`).
3. **Fresh eyes first**: independent reviewers finish their audit before seeing PR discussion or each other's output.
4. **Synthesize, don't dump**: deduplicate overlapping findings, weight agreement across independent reviewers, resolve disagreements with your own judgment, and report the unified verdict plus highest-signal findings and remaining uncertainty.
5. **Relay upstream context**: if a downstream task depends on an upstream handoff, paste the upstream result into its brief; siblings do not share state.
6. **Own the outcome**: the main agent reviews actual changes and writes the final summary. Never attribute self-review to an independent reviewer.
