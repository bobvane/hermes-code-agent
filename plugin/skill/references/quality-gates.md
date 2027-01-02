# Quality gates before publishing

Run before committing, tagging, or releasing a plugin version.

1. **Manifest**: `plugin.yaml` exists with a valid `name`, bumped `version`, coherent `description`, and accurate `requires_hermes`. Config schema matches what `__init__.py` reads.
2. **Paths**: all declared component paths are relative to `plugin/` and exist; no absolute paths, no `..` traversal, no symlinks outside the package. **No `__pycache__` or `*.pyc` inside `plugin/`** — Hermes' install security scan flags committed bytecode (`HIGH structural`) and blocks installation from a community source.
3. **Frontmatter**: `skill/SKILL.md` has valid `name` and `description`; every referenced file in `references/` exists.
4. **Scope and docs**: plugin scope stays focused; `README.md` states purpose, installation, configuration, behaviour boundaries, and honest limits; `docs/DESIGN.md` matches the shipped code.
5. **Tests**: run `python3 -m unittest discover -s tests -v`; if `hermes_sdk` is importable, also run the real-SDK compatibility checks.
6. **Isolated lifecycle**: install and enable in a temporary `HERMES_HOME` (never the production home); verify skill registration, prompt section rendering, `disable` and `remove`. **Compare the installed file list against the expected runtime file count** (v0.3.4: 13 files — `plugin.yaml`, `__init__.py`, `skill/SKILL.md`, 10 files under `skill/references/`); extra files mean the fixture or package leaked unintended content.
7. **Public hygiene**: no secrets, tokens, `.env`, production databases, backups, or local-only reports in the staged diff. `git status` and `git diff --cached --stat` reviewed before push.
8. **Release provenance**: tag points at the verified commit; release notes describe what changed and what remains unverified.
9. **Skill authoring self-check (v0.3.3)**: one skill, one job — if its trigger needs more than one "and", split it; keep "what I know" (Skill body) separate from "when it runs" (activation/section); specific about process, loose about implementation, and include the *reason* behind rules; keep `SKILL.md` under 500 lines with details in `references/`.
10. **Optional blind Skill evaluation (v0.3.6)**: for substantial changes to Skill or prompt text, when budget permits, run the same task against old and new versions under blind evaluation; do not make blind A/B mandatory for ordinary releases.
11. **Recurring review findings fixed at source (v0.3.7)**: when reviewers keep flagging the same class of issue, fix it in the Skill, a lint rule, or an executable check rather than repeating prose instructions in every review.
12. **Incident/revert eval set (v0.3.7, optional)**: collect real incidents and reverts into a regression check set; re-run it whenever review prompts, tools, or the underlying model change.

A pass/fail report per section plus a prioritized fix list keeps the release decision auditable.
