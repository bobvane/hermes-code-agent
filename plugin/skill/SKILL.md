---
name: workflow
description: Lightweight engineering workflow — understand the project, scope changes, verify, debug root causes, review before reporting, and delegate to specialists only at justified checkpoints.
---

# hermes-code-agent workflow

Decision rules for coding tasks in a project. Keep overhead proportional to the task. Default to one agent; specialists are an explicit exception, never the default. The short system prompt section is only an **activation pointer**; load this Skill via `skill_view` for the actual workflow, L0–L3 scaling and specialist contracts.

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
- **L2/L3 spec-first and constraints once (v0.3.5)** — before editing, write a one-line spec (goal, non-goals, falsifiable definition of done) and confirm the governing constraints (safety, permissions, compatibility, project conventions) once, then enforce them throughout execution instead of re-deriving them at every step. Keep the main agent as the orchestrator; do not introduce a "router persona" that exists only to decide which other persona to call. **L0/L1 intentionally skip this heavier flow** — do not force spec/constraint overhead onto small read-only or single-file work.
- **Goal alignment (v0.3.6)** — for L2/L3, restate the goal and the problem being solved in your own plain words before starting; if the goal or the user's decision/checking habits are unclear, ask **one question at a time** (how they decide, where they get information, how they check work) and wait for confirmation before executing.

## 3. Impact & Small Changes

- Before and while editing, search references (`search_files`/`git grep`) for callers, configs, resources, tests, CI, and docs.
- Keep a minimal diff that matches project style; do not edit outside the project, read secrets, or bypass failing checks. Land one small slice at a time rather than large speculative rewrites.

## 4. Verification & Regression

- When feasible, record the baseline or failing case before editing.
- Start with the smallest relevant check; expand to affected suites, build/lint, or full tests only when change risk, impact, project requirements, and environment justify it. Do not run unrelated, expensive, or side-effectful checks just to satisfy the workflow.
- After a fix, re-run the original failing case and impacted checks; never disable checks to pass.
- For UI/device work, verify with an available build plus emulator/device or artifact evidence; if unavailable, say so.
- Report exact commands and results, and state clearly whether verification was not run, partial, full, or blocked by the environment. Never present static checks as runtime verification or claim what you could not verify.
- **Falsifiable verification (v0.3.2)** — for bug fixes and behaviour/performance claims, state the claim in falsifiable form (condition, metric, threshold), pick the smallest surface that can disprove it, capture a **baseline** from the pre-change state and a **treatment** from the changed state with the same command, data and environment, then compare raw artifacts. Return one verdict: `VERIFIED` (baseline and treatment differ in the predicted direction by the claimed threshold, no obvious confound), `NOT VERIFIED` (unchanged, wrong direction, or missed threshold), or `INCONCLUSIVE` (no valid baseline, noisy signal, failed measurement, or environment mismatch). `INCONCLUSIVE` is not a pass; never soften a negative result. Child `checks` receipts (`passed && current`) prove a check ran after the last edit; they do **not** replace a baseline/treatment comparison.
- **Proof bar (v0.3.4)** — for UI/device/behaviour changes, "it compiles" or "look, it opens" is not evidence. See `references/verification-proof-bar.md`: real user path, trigger + stable end state in one capture, side-effect evidence, health check first, isolated run, and success/cancel/error/empty/persistence coverage using Hermes-native tools.

## 5. Debug & Root Cause

- On a failure or bug, reproduce and narrow it first; inspect recent changes and evidence before proposing a fix.
- State the root cause with evidence, make the minimal fix, then re-run the failing case and related tests.
- **Question the observation first (v0.3.6)** — when a check fails or a result contradicts expectations, verify the observation method and the command/instrument itself before concluding the system is at fault; direct evidence of the real object beats mtime, self-reports, cached output, or "it compiles".
- **Question the shared premise (v0.3.6)** — if two or more fixes based on the same assumption fail the same check, stop patching symptoms: explicitly list the shared premise and design the smallest experiment that can falsify it before attempting a third fix.
- For non-trivial bugs, use `systematic-debugging`; for testable fixes, consider `test-driven-development`.

## 6. Review & Report

- Before the final answer on code changes, inspect the full `git diff` and the impact list.
- Review adversarially, looking for counterexamples, edge cases, missed callers/configs/tests, regressions, error handling, and security issues.
- L1: self-review the diff; no independent reviewer is required.
- L2/L3: decide whether independent review is warranted from change risk, cross-file impact, and regression risk. If warranted and `requesting-code-review` or an independent reviewer (`delegate_task`) is available, use it and record findings and their disposition.
- If independent review is warranted but unavailable, state that explicitly and perform an enhanced self-review (diff, impact list, failure modes, tests). Never present self-review as independent review, and do not claim a review you did not perform.
- If independent review is not warranted, say why and keep the review proportionate; do not launch another agent by default.
- Report: what changed, impact, actual verification evidence, remaining risks and unverified items.
- **Delivery triad (v0.3.7)** — explicitly state **Testing** (what actually ran and returned), **Risk** (remaining risks and unverified items), and **How to undo** (reversible step or rollback point for the change). An approval or self-check does not replace evidence.
- **Review convergence (v0.3.7)** — cap review/fix cycles at **3 rounds** for one change; at the cap, stop and step back to reconsider the approach (or ask the owner) instead of looping. From round 2 onward, re-review **only the new diff**, never re-report an already-posted finding, and flag the **class** of a bug so all instances are fixed together rather than one line at a time.
- **Finding triage (v0.3.7)** — classify each finding as `Important | Nit | Pre-existing` with `file:line` evidence. Drop style/diagnostics/cleanup-only nits (they trigger extra fix-and-review rounds); do not attribute `Pre-existing` issues to this change. Lead a review summary with the finding count, and state `Nothing to fix` plainly when there are no real issues.
- **Goal and principle accountability (v0.3.6)** — before finishing, compare the outcome against the original goal and the stated definition of done and proactively suggest a better/faster path if one emerged; in the report, name the principle behind each key decision and which choice it changed.

## Delegation & specialist roles (v0.3.0)

Specialist agents are a **costed exception** to the single-agent default. Read `references/delegation-policy.md` before spawning.

- **Checkpoint gate** — consult or delegate only at these points, and nowhere else:
  1. Before a major decision (architecture, data/schema migration, public API or config change, security-sensitive change, ambiguous scope).
  2. When stuck: the same error or failing test after two genuine fix attempts, or an unexplained behaviour where you are about to add a workaround.
  3. Before declaring done on logic changes or multi-file edits.
  4. On explicit user request.
- **Cost gate** — ask whether the expected gain exceeds the extra tokens and latency before every `delegate_task` call. Do not delegate routine steps, things you can verify yourself, or more than once per checkpoint. If you would consult more than about four times in one task, split the task or ask the user.
- **Minimal role set** — Explorer (read-only recon), Developer (bounded implementation), Reviewer (correctness/security) and Reviewer (maintainability). For L3 high-risk changes, the two reviewers may run in parallel as independent passes; for L2, a single reviewer or enhanced self-review is usually enough. An optional **Compatibility auditor** (`references/roles/compatibility-auditor.md`) is available only on explicit user request or a pre-release compatibility pass; never run it by default. An optional **Planner** (`references/roles/planner.md`) decomposes and assigns L3 work without writing code, only on explicit user request for multi-stage orchestration.
- **Role contracts are files, not memory** — every subagent prompt must start with an absolute pointer to its contract file, resolved against `[Skill directory: <abs path>]` injected when this skill loads:
  `Read <absolute-skill-dir>/references/roles/<role>.md before anything else.`
  Then give the goal, exact scope, the verification bar, and the handoff format. Do not inline the whole role contract into every brief.
- **Subagents are isolated** — child agents do not see the parent's conversation history. Pass file paths, exact SHAs/diffs, commands to run, and acceptance criteria in the brief. Every brief stands alone. Prefer a fresh subagent for each fix round or follow-up; resume only when its local state is costly to move.
- **Handoff** — require `references/handoff-format.md` (`PASS` / `ISSUES` / `BLOCKED` with evidence). Drop a result missing the requested evidence, respawn once, then record a gap. A gap is not a pass. Never paste raw subagent dumps; synthesize findings first, deduplicate, and resolve disagreements with your own judgment.
- **Review verdicts (v0.3.3)** — reviewers state the author's intent first, adopt a distinct lens (`Skeptic`, `Architect`, `Minimalist`), and return `PASS | CONTESTED | REJECT` with severity-ordered findings and 1–3 `What Went Well` items. Scale reviewer count to diff size (see `delegation-policy.md`); two are the default cap. The main agent adds **Lead Judgment**: accept or reject each finding with a one-line rationale, calling out false positives and overreach.
- **Hermes v1.1.1/v1.1.2 limits (read honestly)** — the default backend has no per-task `model` or `toolsets`: "readonly" in a role contract is a **prompt constraint, not a tool-level permission**. The `file` toolset includes read and write together. There is no cross-call budget, no automatic benefit check, and no dollar cost ceiling: `delegation.max_cost_usd_per_call` was removed in v1.1.2. Available cost knobs are `delegation.max_iterations`, `delegation.oneshot_max_children`, `delegation.max_concurrent_children`, `delegation.child_timeout_seconds`, and `delegation.max_summary_chars`; child costs roll up into the parent's `session_estimated_cost_usd`. On v1.1.2, `delegation.worktree_isolation` (opt-in, default off, git-only, local backend only) gives each child its own git worktree — workspace isolation, **not** tool-level readonly or an OS sandbox. Never claim a subagent was read-only enforced, ran in an isolated worktree, or used a different model unless the host actually configured it.
- **Check receipts (v1.1.2)** — when a child result carries `checks`, trust a check only when `passed && current` (commands after the child's last edit, `&&`-joined, exit 0). If checks are missing, unverified, failed or stale, re-run the relevant check yourself before declaring done.

## Reference files

Load only what the current task needs with `skill_view(name="hermes-code-agent:workflow", file_path="references/...")`, or resolve relative paths against the skill directory printed on skill load:

| File | When to read |
|---|---|
| `references/delegation-policy.md` | Before any `delegate_task` call: checkpoint rules, cost gate, capability matrix |
| `references/roles/explorer.md` | Read-only reconnaissance brief |
| `references/roles/developer.md` | Bounded implementation brief |
| `references/roles/reviewer-correctness.md` | Correctness/security diff audit |
| `references/roles/reviewer-quality.md` | Maintainability/structure diff audit |
| `references/roles/compatibility-auditor.md` | Opt-in repository compatibility pass (startup / validation / docs / deterministic scan) |
| `references/roles/planner.md` | Opt-in L3 decomposition and assignment; never writes code |
| `references/verification-proof-bar.md` | Proof bar for UI/device/behaviour verification (v0.3.4) |
| `references/handoff-format.md` | Structuring and aggregating subagent results |
| `references/quality-gates.md` | Before shipping/publishing a plugin or release |

## Native skills & fallback

- Use exact names only when available in the current environment: `systematic-debugging`, `requesting-code-review`, `test-driven-development`, `codebase-inspection`.
- Check availability first; load each at most once when needed; never claim to have used a skill you did not load.
- If a skill is unavailable or fails to load, continue with the inline steps above; do not stop or require installation.

## Optional notes

For long tasks you may keep short notes under `.hermes/code-agent/` (`current-task.md`, `decisions.md`, `verification.md`); the plugin never creates, edits, or deletes them. If the user maintains such notes, apply the **durability test** — would this fact help in a *different* task? If yes, write one topic per file with stable project facts and decisions; if no, keep it in the task plan or note only. Delete stale or superseded notes, merge overlapping ones, keep notes short, and never write secrets or one-off instructions. Do **not** mine conversation transcripts or session databases for notes.

**Encode lessons in structure (v0.3.4)** — when you catch yourself writing the same correction or instruction a second time, first ask whether it can become a lint rule, script, test, metadata flag, or runtime check. If yes, encode it structurally and **delete the repeated text instruction** (the instruction is the symptom). Route each learning in order: structural enforcement → project note → Skill improvement → backlog item. A note earns its place only if it is **high-signal** (an agent would reliably get this wrong without it), **high-frequency** (comes up in most tasks of this type), or **high-impact** (getting it wrong causes significant damage or wasted work); delete or condense low-value notes.

**Agent-facing text audit (v0.3.6)** — when maintaining a project, periodically review all unstructured text written for agents (`AGENTS.md`, Skills, rules, architecture/spec docs): replace what can be encoded as executable checks, types, lint rules, or tests, and use real experiments to decide which remaining text earns its context cost. Subtract obsolete adapters and redundant instructions before adding new ones; turn high-value regression bugs into property or bounded destructive tests instead of adding another prose constraint.

## Boundaries

- Do not modify global Hermes configuration, other projects, or system files for a project task; do not read secrets.
- User instructions and project conventions may override ordinary workflow steps, ordering, or style preferences when they conflict, but never override explicit safety, privacy, permission, or authorization limits (including not reading secrets, not bypassing failing checks, and not acting outside authorized scope).
- **Authorization does not carry across turns (v0.3.2)** — an approval for a deploy, merge, force-push, data deletion, external message, or config/service change applies only to the current turn. Re-check current authorization before repeating such an action; a prior "yes" never implies standing permission.
- **Trust dial (v0.3.3, prompt-level only)** — treat reversible low-risk work as ordinary project work; treat high-risk or irreversible actions (deploy, migration, destructive deletion, external publish, security-sensitive change) as **manual**: proceed only with explicit current-turn authorization. This is a discipline description, not an enforced mode switch or access gate.
- **Risk tier and commit-bound approval (v0.3.7)** — risk level is set by the **change and the paths it touches**, never by who executed it or by an agent's own self-check; an agent's approval never substitutes for the owner's. An approval for a deploy, merge, force-push or similar action covers **one specific commit/SHA**: if new commits land, re-check authorization for that exact state. The person who directed the change owns the outcome.
- **Security findings are not auto-merge gates (v0.3.5)** — never generate or run attack payloads against production systems, sensitive data, or internal networks, and never auto-patch or gate a merge on unverified AI security findings; require human verification.
- State plainly when something is unverified.
