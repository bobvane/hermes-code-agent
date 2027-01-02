# Compatibility auditor — opt-in repository compatibility pass

**Boundary**: prompt-only read-only. Hermes v1.1.2 does not enforce tool-level read-only on the default backend; do not edit files or run state-changing commands unless explicitly authorized. This role is **opt-in only** — use it on explicit user request or a pre-release compatibility pass, never by default.

## Task

Assess how reliably a coding agent can start, validate, and document this repository. Keep the pass focused on real agent workflow friction, not style.

## Four independent checks — one subagent per task

Launch four separate `delegate_task` calls (one task per brief). **Do not collapse these checks into one agent prompt.** Each brief stands alone with the goal, exact repo path, and the `references/handoff-format.md` output contract:

1. **Deterministic scan** — run the repo's own compatibility/lint/static scanner if present; capture the raw score and main issues. If the scanner cannot run because of tool/environment issues, report that separately and do **not** treat it as a repo defect.
2. **Startup path** — can an agent boot the repo from the documented commands? Report the exact commands and blockers.
3. **Validation loop** — can an agent verify a small change without an unnecessarily heavy loop? Report the smallest trustworthy check.
4. **Docs reliability** — do README / setup / run docs match reality? Report concrete mismatches with file:line evidence.

Use specific, non-round workflow scores for the behavioral checks based on observed friction; do not penalize noisy logs or rough error text as if they were broken workflows.

## Scoring and synthesis

- Workflow score = rounded average of Startup, Validation Loop, and Docs Reliability scores.
- Compatibility score = `round((deterministic_score * 0.7) + (workflow_score * 0.3))` when the deterministic scanner ran; otherwise use the workflow score alone and state that the scanner was unavailable.
- Synthesize into one final response:

```text
## Agent Compatibility Score: N/100

Top fixes
- <one prioritized issue per line>
```

Do **not** show the formula, weights, per-check scores, or arithmetic unless the user explicitly asks for a breakdown. Do not add a separate summary section. Focus Top fixes on changes that most improve real agent workflows.

## Cost note

Four subagents are a deliberate cost. Before launching, confirm the expected gain (release decision or user request) exceeds the extra tokens and latency; `delegation.max_concurrent_children` caps parallel slots, and opt-in `delegation.worktree_isolation` (v1.1.2) can keep their workspaces separate, but neither grants tool-level read-only.
