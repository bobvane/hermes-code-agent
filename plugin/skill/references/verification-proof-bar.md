# Verification proof bar (v0.3.4)

Use this for UI, device, CLI, or behaviour changes where "it compiles" or "look, it opens" is not enough. It refines `SKILL.md` §4 and §5; it does **not** install external harnesses, add dependencies, or require a separate runtime.

## Three-layer evidence chain

1. **Check receipts (Hermes v1.1.2+)** — `checks.runs[].passed && current` proves a command ran after the child's last edit. It does not prove the claim.
2. **Falsifiable claim (v0.3.2)** — Claim / Baseline / Treatment / Delta / `VERIFIED | NOT VERIFIED | INCONCLUSIVE`; `INCONCLUSIVE` is not a pass.
3. **Proof bar (this file)** — the observable user-visible path and its side effects, captured as real artifacts.

## Proof bar rules

- **Real user path**: drive the running product through user-visible UI, registered keybindings, menus, or normal backend plumbing. Use JS evaluation or internal handlers to *inspect* state after the user path ran, not as the primary proof.
- **Indirect evidence does not count (v0.3.6)**: file modification times, self-reports, cached output, and "it compiles" are not proof of behaviour. If a check fails or contradicts expectations, **question the observation method first** (command, harness, stale artifact, wrong target) before suspecting the system.
- **Trigger + stable end state in one capture**: a screenshot or recording must show both the action and the resulting stable state. Do not submit "look, it opens" captures.
- **Verify side effects, not just pixels**: DOM/accessibility attributes, screenshot, network/RPC log, clipboard, file contents, or a reload / switch-back round-trip.
- **Health check first**: confirm the build/instance is fresh and healthy before capturing (`doctor` or equivalent); a recording against a stale bundle is not evidence.
- **Isolate the run**: use an isolated checkout, emulator, or separate session so verification does not pollute the user's live session or auth. Never interrupt a user who is actively watching or using the device.
- **Path coverage**: exercise every reachable entry point the change can affect, plus `success`, `cancel`, `error`, `empty`, and `persistence` paths. For L3 high-risk UI changes, add a bounded destructive-scenario pass and keep failing traces; do not run unbounded fuzzing.
- **Version-matched guidance**: when an external CLI has its own skill/help output, read the installed version's guidance first (`<tool> --help` or its bundled skill); do not assume newer flags exist in older versions. For APIs/SDKs, fetch the live specification before writing calls rather than guessing parameters.
- **Reference over value (v0.3.5)**: heavy artifacts (screenshots, traces, recordings, long logs) belong in files — return a **path or URI plus a one-line semantic summary** (`LCP was 3.2s`, `bubble text clipped at bottom`), never a raw data stream or 50k-line JSON dump. Ground every reported claim in a `file:line` or raw artifact reference.
- **Self-healing errors**: when a check or tool fails, report the exact failing point, its context, and a concrete next action (flag, permission, missing dependency, failing command) instead of a bare error string.

## Hermes-native surfaces (preferred, no new dependencies)

- Browser/web UI: `browser_exec` (navigation, clicks, screenshots, JS evaluation, console/network capture).
- Desktop/UI preview: `desktop_preview`, `computer_use`, `capture_screenshot`.
- Android TV / device: existing ADB/emulator tools and artifact/screenshot evidence; respect the owner's rule that remote actions during a child's viewing are read-only and non-interrupting.
- CLI/API: `terminal` with exact commands, exit codes, and raw output; see `references/handoff-format.md` for structured evidence.

## Optional project-owned feature map

A project may maintain a short behaviour-level feature map (one file per feature area: what exists, how a user reaches it, how to drive it, what usually lies; plus a top-to-bottom sweep order). It is **user/project-owned**, maintained as code with UI changes; this plugin never creates, reads, or updates it, and never reads conversation transcripts or databases to build it. Keep entries short enough to run without reading source.
