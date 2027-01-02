# Delegation policy (Hermes v1.1.1)

Use this before any `delegate_task` call. The main agent owns the work and the final call; subagents supply bounded results.

## 1. Default: single agent

Do not spawn subagents for L0/L1 work, routine reads, checks you can run yourself, or to avoid reading a file. Every `delegate_task` call costs a separate context and extra tokens.

## 2. Checkpoint gate

Delegate or consult only at:

| Checkpoint | Trigger | Typical role |
|---|---|---|
| Before a major decision | Architecture, schema/data migration, public API or config change, security-sensitive change, ambiguous scope that would materially change the work | Explorer, correctness Reviewer |
| When stuck | Same error or failing test after two genuine fix attempts; unexplained behaviour before reaching for a workaround | Explorer, correctness Reviewer |
| Before declaring done | Logic changed or more than a couple of files touched; include what was verified and how | Correctness Reviewer + quality Reviewer (L3 only) |
| On request | User explicitly asks for a second opinion or parallel work | As requested |

State the checkpoint in one line when delegating. Do not consult more than once per checkpoint; if more than about four consults seem needed in one task, split the task or ask the user.

## 3. Cost gate

Before spawning, write down the expected gain and the cost:

- What uncertainty does this remove, or what independent check does it provide that self-review cannot?
- Is the scope small enough for one focused brief with a verifiable bar?
- Which cost knobs does the host configure? Hermes v1.1.2 exposes `delegation.max_iterations`, `delegation.oneshot_max_children`, `delegation.max_concurrent_children`, `delegation.child_timeout_seconds`, and `delegation.max_summary_chars`, plus per-child token/cost reporting rolled up into the parent's `session_estimated_cost_usd`. `delegation.max_cost_usd_per_call` and `delegation.max_tasks_per_call` were removed in v1.1.2. There is **no dollar cost ceiling, no cross-call budget and no automatic benefit check** — the decision rule here is the budget.

If the answer is not concrete, do the work in the main agent.

## 4. Risk-to-delegation matrix

| Level | Recon | Implementation | Review |
|---|---|---|---|
| L0 | none | none | none |
| L1 | inline | main agent | self-review diff |
| L2 | inline or Explorer if repo is large | main agent | self-review or one Reviewer if risk warrants |
| L3 | Explorer for broad recon | main agent, or Developer for an isolated slice with a clear bar | two independent Reviewers in parallel (correctness/security + maintainability), then synthesize |

**Opt-in compatibility pass**: on explicit user request or before a release, `references/roles/compatibility-auditor.md` defines four independent checks (deterministic scan / startup / validation loop / docs reliability), one subagent per task. Do not collapse them into one prompt and do not run this pass by default.

**Opt-in Planner (v0.3.4)**: on explicit user request for multi-stage L3 orchestration, `references/roles/planner.md` defines a "decompose, assign, synthesize, do not write code" role. It remains bound by the checkpoint gate and cost gate, including the two-reviewer default cap and roughly four consults per task.

### Reviewer sizing and lenses (v0.3.3)

Scale independent review to diff size rather than spawning two reviewers by default:

| Diff size | Reviewers | Lenses |
|---|---|---|
| Small (<50 lines, 1–2 files) | 0 or 1 | self-review, or Skeptic if risk warrants |
| Medium (50–200 lines, 3–5 files) | 1–2 | Skeptic + Architect |
| Large (200+ lines or 5+ files, L3) | 2 (default cap in this plugin) | Skeptic + Architect (correctness/security + maintainability); Minimalist lens folded into quality review |

Every reviewer states the author's intent first and returns `PASS | CONTESTED | REJECT` with severity-ordered findings; the main agent adds Lead Judgment. Do not exceed two reviewers without explicit user authorization.

### Review convergence and finding triage (v0.3.7)

- **3-round cap**: stop review/fix cycles after three rounds on the same change; step back and reconsider the approach or ask the owner instead of looping.
- **Diff-only re-review**: from round 2 onward, review only the diff relative to the previous round; never repeat an already-posted finding.
- **Fix the class**: when reporting a bug class, require all instances to be fixed together rather than one line at a time.
- **Noise control**: classify findings `Important | Nit | Pre-existing` with `file:line` evidence; drop style/diagnostics/cleanup-only nits (they cause extra fix/review rounds) and do not attribute `Pre-existing` issues to this change. Lead the summary with the count, or say `Nothing to fix`.
- **Risk tier and approval**: risk level follows the change and touched paths, not the executor; an agent's approval never replaces the owner's, and an approval covers one specific commit/SHA — re-verify authorization if new commits land.

## 5. Launch rules

- Start every brief with the absolute role-contract pointer built from `[Skill directory: <abs path>]`:
  `Read <absolute-skill-dir>/references/roles/<role>.md before anything else.`
- Then give: goal, exact scope (files, SHAs, diff), verification commands/bar, and the `references/handoff-format.md` output format. Every brief stands alone — child agents do not see parent history.
- Prefer a fresh subagent for each fix round, retry, or next queue item; resume only when its local state (checkout, uncommitted changes, running process) is costly to move.
- For parallel reviewers, give both the same scoped diff/file context and ask for independent findings before synthesis. Do not let siblings coordinate with each other.
- **Independent reviewer isolation (v0.3.5)** — pass only the draft/scope/SHAs plus explicitly declared reviewer context: **never** parent conversation history, deliberation, or earlier findings. Start a **new task for every independent reviewer; never resume a reviewer**. Wait for every reviewer to finish before advancing to synthesis, and write the stage report before dispatching the next stage. If a reviewer cannot start, read required files, or finish, stop the stage and report an `INCOMPLETE` review — do not simulate a reviewer in the parent, and mark isolation unverified when host evidence is missing.
- Do not spawn nested subagents unless explicitly required.

## 6. Hermes v1.1.2 capability matrix (verified against source)

| Capability | Status |
|---|---|
| Independent child context, parallel fan-out, structured result | Native via `delegate_task` |
| Per-child token/cost reporting (rolled up into parent `session_estimated_cost_usd`), concurrency/depth limits | Native (`delegation.*`) |
| Cost knobs: `max_iterations`, `oneshot_max_children`, `child_timeout_seconds`, `max_summary_chars` | Native (`delegation.*`, default off/unlimited) |
| Dollar cost ceiling (`max_cost_usd_per_call`), task queue cap (`max_tasks_per_call`) | **Removed in v1.1.2** |
| Per-task `model` / `toolsets` on the default backend | **Not available** |
| Tool-level read-only for a Reviewer | **Not available** — `file` toolset bundles read/write/patch; role text is a prompt constraint only |
| Git worktree isolation | **Native opt-in in v1.1.2** (`delegation.worktree_isolation`, default false; git-only, local backend only; silent fallback otherwise) |
| OS-level sandbox | **Not available** — worktree isolation is git-level, not an OS permission boundary |
| Machine-checkable verification evidence | **Native in v1.1.2** (`checks` receipts: `runs[].passed && current`, `files_changed`) |
| Cross-call budget or automatic delegate/no-delegate decision | **Not available** — enforced by this policy |

Never describe a prompt-only readonly role as a tool-enforced sandbox, and never claim a different model, isolated worktree, or dollar cap unless the host actually configured it.
