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

## Machine-generated `checks` receipts (Hermes v1.1.2)

When a child result includes `checks`, use them as evidence rather than trusting the prose summary or re-running everything blindly:

- Trust a check only when **`passed && current`** (a `&&`-joined foreground test/lint/type-check/build command, exit 0, run after the child's last edit). Pipelines, `|| true`, `;`, `--exit-zero`, background commands and unrecognised wrappers are `unverified` (`passed: null`).
- `current` is false when the check ran before a later edit, or when several children reported together from the same shared workspace (opt-in `delegation.worktree_isolation` exempts a child with its own worktree).
- If `checks` is missing, unverified, failed or stale, re-run the relevant check in the main agent before declaring done. A child's claim of "all tests pass" without a `passed && current` check is not verification evidence.

## Falsifiable claim protocol (v0.3.2)

For a bug fix or a behaviour/performance claim, `checks` alone is not enough: it proves a command ran after the last edit, not that the change produced the claimed difference. Require:

```text
Claim: <falsifiable condition, metric, threshold>
Baseline: <pre-change command + raw artifact/value>
Treatment: <same command, data, environment on changed state>
Delta: <baseline vs treatment>
Verdict: VERIFIED | NOT VERIFIED | INCONCLUSIVE
```

`INCONCLUSIVE` (no valid baseline, noisy signal, failed measurement, environment mismatch) is **not** a pass. Never soften a negative result; a clear `NOT VERIFIED` is useful evidence. Do not use this protocol for vague claims like "the code is cleaner" — ask for a measurable claim first.

## Review verdict and Lead Judgment (v0.3.3)

For independent review passes, require every reviewer to state the author's **intent** first, then return one verdict:

- `PASS` — no high-severity findings.
- `CONTESTED` — high-severity findings, but reviewers disagree on them.
- `REJECT` — high-severity findings with reviewer consensus (or a scope violation in the ordered quality gate).

Findings are numbered by severity (high → medium → low), each with `file:line`, reviewer lens (`Skeptic` / `Architect` / `Minimalist`), and a concrete recommendation. Ask for 1–3 `What Went Well` items so the verdict is calibrated, not purely negative.

**Lead Judgment** (main agent, after synthesis): accept or reject each finding with a one-line rationale, explicitly calling out false positives, overreach, and findings that mistake style for substance. Reviewers are adversarial by design; not every finding warrants action. Do not make changes while producing the review verdict unless the user asked for fixes.

**Failure semantics (v0.3.5)** — `INCOMPLETE` is a valid outcome when a reviewer cannot start, read required files, or finish; it is never a `PASS`. Wait for every reviewer to complete before synthesizing, and never simulate a missing reviewer's verdict in the parent. If isolation or host evidence could not be verified, state `isolation unverified` explicitly.

## Finding triage and count-first summary (v0.3.7)

Classify every finding as `Important | Nit | Pre-existing`, each with `file:line` or raw-artifact evidence (never a guess from a filename):

- `Important` — real defect, regression, or security issue introduced by this change; must be fixed or closed with an explicit reason.
- `Nit` — style, diagnostics, or cleanup only; does not reject and is dropped from Agent-authored flows to avoid extra fix/review rounds.
- `Pre-existing` — already present before this change; noted for context, not attributed to the author.

Lead the review summary with the finding count (`Important x / Nit y / Pre-existing z`), or say `Nothing to fix` plainly when there are no `Important` findings. Review is capped at 3 rounds; from round 2 review only the new diff, never repeat an already-posted finding, and fix a reported bug **class** across all instances at once.

## Evidence format (v0.3.5)

- **Reference over value**: heavy artifacts (screenshots, traces, recordings, long logs) are written to files; report the **path/URI plus a one-line semantic summary**, never a raw stream or large dump. Every claim carries a `file:line` or raw-artifact reference.
- **Self-healing errors**: on a failed check or tool call, include the exact failing point, context, and a concrete next action rather than a bare error string.
