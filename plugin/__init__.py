"""hermes-code-agent — minimal Hermes SDK workflow plugin.

Declares only:
- bundled skill ``workflow`` (``skill/SKILL.md``)
- system prompt section ``hermes-code-agent.workflow`` rendered only when the
  session cwd is inside one of the configured ``project_roots``.
"""

from __future__ import annotations

import os

from hermes_sdk import Plugin

_SKILL_NAME = "workflow"
_SKILL_PATH = "skill/SKILL.md"
_SECTION_ID = "hermes-code-agent.workflow"
_SECTION_MAX_CHARS = 1200

_WORKFLOW_REMINDER = (
    "## hermes-code-agent\n\n"
    "Workflow reminder:\n"
    "- Understand first: read conventions, modules, callers, tests; plan before editing.\n"
    "- Scope changes: trace cross-file impact; keep edits minimal and consistent.\n"
    "- Verify for real: reproduce failures, fix root causes, run relevant tests/lint/build as risk warrants; report what ran.\n"
    "- Delegate deliberately: default single agent; consider specialists only at checkpoints (major decision, twice stuck, before done) when cost is justified.\n"
    "- Review before finishing: inspect the diff for edge cases, missed impact, regressions; report evidence and gaps.\n"
)


def _real_dir(raw: object) -> str | None:
    """Absolute, symlink- and '..'-normalised existing directory, else None."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    expanded = os.path.expanduser(text)
    if not os.path.isabs(expanded):
        return None
    path = os.path.realpath(os.path.abspath(expanded))
    if not os.path.isdir(path):
        return None
    return os.path.normcase(path)


def _is_too_broad(path: str) -> bool:
    """Reject filesystem root, top-level directories and the home directory tree.

    A guard against obvious misconfiguration (e.g. ``/``, ``/data``, ``/home``,
    ``~``); it is not a security boundary.
    """
    parent = os.path.dirname(path)
    if parent == path:  # filesystem root
        return True
    if os.path.dirname(parent) == parent:  # top-level directory: /data, /home, /tmp ...
        return True
    home = os.path.normcase(os.path.realpath(os.path.expanduser("~")))
    return path == home or home.startswith(path + os.sep)


def _normalized_roots(raw: object) -> tuple[str, ...]:
    """Valid project roots from the raw setting; invalid entries are ignored."""
    if not isinstance(raw, (list, tuple)):
        return ()
    roots: list[str] = []
    for item in raw:
        root = _real_dir(item)
        if root is not None and not _is_too_broad(root) and root not in roots:
            roots.append(root)
    return tuple(roots)


def _is_within_roots(cwd: object, roots: tuple[str, ...]) -> bool:
    """True only when *cwd* is a root itself or inside one (path-boundary safe)."""
    cwd_path = _real_dir(cwd)
    if cwd_path is None or not roots:
        return False
    for root in roots:
        try:
            if os.path.commonpath((cwd_path, root)) == root:
                return True
        except ValueError:  # different drives on Windows
            continue
    return False


def _read_setting(services: object, key: str, default: object) -> object:
    try:
        settings = getattr(services, "settings", None)
        if settings is None:
            return default
        value = settings.get(key, default)
    except Exception:
        return default
    return default if value is None else value


def _render_workflow_section(session, services) -> str:
    """Render the reminder for one session prompt; never raises."""
    try:
        enabled = _read_setting(services, "workflow_enabled", True)
        if enabled is not True:
            return ""
        roots = _normalized_roots(_read_setting(services, "project_roots", []))
        if not _is_within_roots(getattr(session, "cwd", ""), roots):
            return ""
        return _WORKFLOW_REMINDER
    except Exception:
        return ""


plugin = Plugin()
plugin.skill(_SKILL_NAME, _SKILL_PATH)
plugin.system_prompt_section(_SECTION_ID, _render_workflow_section, max_chars=_SECTION_MAX_CHARS)
