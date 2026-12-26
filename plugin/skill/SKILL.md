---
name: workflow
description: Lightweight engineering workflow — understand the project, scope changes, verify, debug root causes, review before reporting.
---

# hermes-code-agent workflow

Decision rules for coding tasks in a project. Keep overhead proportional to the task.

## Scale by risk

- **L0** read-only/Q&A/docs: no workflow overhead; answer or inspect as needed.
- **L1** small local change (single file, low risk): quick recon, targeted check, self-review the diff.
- **L2** non-trivial (multi-file, behaviour/API/UI/security/config/CI/data): full workflow; use native skills when available.
- **L3** large or high-risk: `/plan` first, split into verifiable steps, and inherit the full workflow (recon, plan, impact, verification, review). If a change could be L2 or L3, use L3; L3 takes precedence.

## 1. Project Recon — understand the project, not just the task

- Read only what the task needs and expand progressively: start with the directly relevant files and config, then read `AGENTS.md`/README, build/test config, callers, and existing tests when the change touches them. Do not scan the whole repository by default.
- Identify the key files (2–5), project conventions, and the commands that show a change works; check `git status` and `git diff`.
- Optional: `codebase-inspection` for a quick structure/size overview.

## 2. Plan & Scope

- State the intended change, its boundaries, and how you will verify it before editing.
- For non-trivial tasks use `/plan` or `todo_list`; keep the scope to the request and avoid unrelated refactors.

## 3. Impact & Small Changes

- Before and while editing, search references (`search_files`/`git grep`) for callers, configs, resources, tests, CI, and docs.
- Keep a minimal diff that matches project style; do not edit outside the project, read secrets, or bypass failing checks.

## 4. Verification & Regression

- When feasible, record the baseline or failing case before editing.
- Start with the smallest relevant check; expand to affected suites, build/lint, or full tests only when change risk, impact, project requirements, and environment justify it. Do not run unrelated, expensive, or side-effectful checks just to satisfy the workflow.
- After a fix, re-run the original failing case and impacted checks; never disable checks to pass.
- For UI/device work, verify with an available build plus emulator/device or artifact evidence; if unavailable, say so.
- Report exact commands and results, and state clearly whether verification was not run, partial, full, or blocked by the environment. Never present static checks as runtime verification or claim what you could not verify.

## 5. Debug & Root Cause

- On a failure or bug, reproduce and narrow it first; inspect recent changes and evidence before proposing a fix.
- State the root cause with evidence, make the minimal fix, then re-run the failing case and related tests.
- For non-trivial bugs, use `systematic-debugging`; for testable fixes, consider `test-driven-development`.

## 6. Review & Report

- Before the final answer on code changes, inspect the full `git diff` and the impact list.
- Review adversarially, looking for counterexamples, edge cases, missed callers/configs/tests, regressions, error handling, and security issues.
- L1: self-review the diff; no independent reviewer is required.
- L2/L3: decide whether independent review is warranted from change risk, cross-file impact, and regression risk. If warranted and `requesting-code-review` or an independent reviewer (`delegate_task`) is available, use it and record findings and their disposition.
- If independent review is warranted but unavailable, state that explicitly and perform an enhanced self-review (diff, impact list, failure modes, tests). Never present self-review as independent review, and do not claim a review you did not perform.
- If independent review is not warranted, say why and keep the review proportionate; do not launch another agent by default.
- Report: what changed, impact, actual verification evidence, remaining risks and unverified items.

## Native skills & fallback

- Use exact names only when available in the current environment: `systematic-debugging`, `requesting-code-review`, `test-driven-development`, `codebase-inspection`.
- Check availability first; load each at most once when needed; never claim to have used a skill you did not load.
- If a skill is unavailable or fails to load, continue with the inline steps above; do not stop or require installation.

## Optional notes

For long tasks you may keep short notes under `.hermes/code-agent/` (`current-task.md`, `decisions.md`, `verification.md`); the plugin never creates, edits, or deletes them.

## Boundaries

- Do not modify global Hermes configuration, other projects, or system files for a project task; do not read secrets.
- User instructions and project conventions may override ordinary workflow steps, ordering, or style preferences when they conflict, but never override explicit safety, privacy, permission, or authorization limits (including not reading secrets, not bypassing failing checks, and not acting outside authorized scope).
- State plainly when something is unverified.
