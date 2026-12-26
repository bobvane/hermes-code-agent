---
name: workflow
description: Lightweight software-engineering workflow — plan, small scoped changes, real verification, honest reporting.
---

# hermes-code-agent workflow

Use this workflow when implementing or fixing code in a project.

## When to use

- Any non-trivial coding task in a project whose directory is in `project_roots` (the plugin adds a short reminder for those sessions).
- Also load it manually with `skill_view("hermes-code-agent:workflow")` when working elsewhere.

## Procedure

1. **Understand first.** Read the relevant files, `AGENTS.md` (project conventions), and existing tests/build scripts. Check `git status` / `git diff` before editing so you do not overwrite unrelated work.
2. **Plan briefly.** State the intended change and the files involved before editing. For multi-step work, keep a short checklist; do not invent scope beyond the request.
3. **Make small, focused changes.** Prefer minimal diffs that follow the project's style. Do not refactor or reformat unrelated code. Ask before destructive operations (history rewrites, deleting data).
4. **Verify with the project's own commands.** Use the repository's existing tests, lint, type-check, and build commands (look in `AGENTS.md`, `README`, `Makefile`, `pyproject.toml`, `package.json`). Run the narrowest useful check first, then broader ones when appropriate.
5. **Fix real failures.** When a check fails, read the output, identify the cause, fix it, and re-run. Do not disable or skip failing checks to make them pass.
6. **Report honestly.** Summarize what changed and show actual command results. Clearly separate what you verified by running commands from what you did not or could not verify. Mention remaining problems and follow-ups.

## Optional task notes

For long tasks you may keep short notes in the project under `.hermes/code-agent/` (`current-task.md`, `decisions.md`, `verification.md`). The plugin does not create, update, or delete these files; only write them when they help.

## Boundaries

- Do not modify global Hermes configuration, other projects, or system files for a project task.
- Do not claim a task is verified without a real command result (or say plainly that it was not verified).
- Follow the user's instructions and project conventions over this workflow when they conflict.
