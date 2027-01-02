"""Unit tests for hermes-code-agent (hermes_sdk stubbed; no Hermes runtime)."""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent / "plugin"
TESTS_DIR = Path(__file__).resolve().parent


class _FakePlugin:
    def __init__(self) -> None:
        self.skills: list[tuple[str, str, str]] = []
        self.sections: list[tuple[str, object, int | None]] = []

    def skill(self, name, path, description=""):
        self.skills.append((name, str(path), description))

    def system_prompt_section(self, section_id, content, *, max_chars=None):
        self.sections.append((section_id, content, max_chars))


def _load_plugin():
    """Load the plugin with a stub hermes_sdk; returns (module, previous_sdk_module)."""
    previous = sys.modules.get("hermes_sdk")
    fake = types.ModuleType("hermes_sdk")
    fake.Plugin = _FakePlugin
    sys.modules["hermes_sdk"] = fake
    spec = importlib.util.spec_from_file_location("hermes_code_agent_uut", ROOT / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, previous


def _restore_sdk(previous):
    if previous is None:
        sys.modules.pop("hermes_sdk", None)
    else:
        sys.modules["hermes_sdk"] = previous


class _Settings:
    def __init__(self, data):
        self._data = data

    def get(self, key, default=None):
        return self._data.get(key, default)


class _ExplodingSettings:
    def get(self, key, default=None):
        raise RuntimeError("boom")


def _services(settings):
    return SimpleNamespace(settings=settings)


def _session(cwd):
    return SimpleNamespace(cwd=cwd)


class PluginDeclarationTests(unittest.TestCase):
    def setUp(self):
        self.mod, self._prev_sdk = _load_plugin()

    def tearDown(self):
        _restore_sdk(self._prev_sdk)

    def test_declares_plugin_and_no_legacy_register(self):
        self.assertIsInstance(self.mod.plugin, _FakePlugin)
        self.assertFalse(hasattr(self.mod, "register"))

    def test_skill_declared_with_existing_relative_path(self):
        name, path, _desc = self.mod.plugin.skills[0]
        self.assertEqual(name, "workflow")
        self.assertEqual(path, "skill/SKILL.md")
        self.assertTrue((ROOT / path).is_file())
        self.assertIn("description:", (ROOT / path).read_text(encoding="utf-8")[:300])

    def test_section_declared(self):
        section_id, content, max_chars = self.mod.plugin.sections[0]
        self.assertEqual(section_id, "hermes-code-agent.workflow")
        self.assertTrue(callable(content))
        self.assertEqual(max_chars, 1200)

    def test_only_expected_declarations(self):
        self.assertEqual(len(self.mod.plugin.skills), 1)
        self.assertEqual(len(self.mod.plugin.sections), 1)


class RendererTests(unittest.TestCase):
    def setUp(self):
        self.mod, self._prev_sdk = _load_plugin()
        self.tmp = tempfile.TemporaryDirectory(dir=TESTS_DIR)
        base = Path(self.tmp.name)
        self.root = base / "app"
        self.sub = self.root / "pkg" / "sub"
        self.sub.mkdir(parents=True)
        self.other = base / "application"
        self.other.mkdir()
        self.other2 = base / "second"
        self.other2.mkdir()
        self.outside = base / "outside"
        self.outside.mkdir()

    def tearDown(self):
        self.tmp.cleanup()
        _restore_sdk(self._prev_sdk)

    def render(self, cwd, settings):
        return self.mod._render_workflow_section(_session(cwd), _services(settings))

    def test_enabled_and_cwd_equals_root(self):
        out = self.render(str(self.root), _Settings({"project_roots": [str(self.root)], "workflow_enabled": True}))
        self.assertTrue(out)
        self.assertIn("hermes-code-agent", out)
        self.assertIn("Project coding mode active", out)

    def test_cwd_in_subdirectory(self):
        out = self.render(str(self.sub), _Settings({"project_roots": [str(self.root)]}))
        self.assertTrue(out)

    def test_workflow_disabled_returns_empty(self):
        out = self.render(str(self.root), _Settings({"project_roots": [str(self.root)], "workflow_enabled": False}))
        self.assertEqual(out, "")

    def test_cwd_outside_returns_empty(self):
        out = self.render(str(self.outside), _Settings({"project_roots": [str(self.root)]}))
        self.assertEqual(out, "")

    def test_prefix_sibling_is_not_a_match(self):
        out = self.render(str(self.other), _Settings({"project_roots": [str(self.root)]}))
        self.assertEqual(out, "")

    def test_multiple_roots_match_any(self):
        settings = _Settings({"project_roots": [str(self.root), str(self.other2)]})
        self.assertTrue(self.render(str(self.other2 / "."), settings))
        self.assertTrue(self.render(str(self.other2), settings))
        self.assertEqual(self.render(str(self.other), settings), "")

    def test_empty_and_missing_config(self):
        self.assertEqual(self.render(str(self.root), _Settings({})), "")
        self.assertEqual(self.render(str(self.root), _Settings({"project_roots": []})), "")
        self.assertEqual(self.render(str(self.root), _Settings({"project_roots": None})), "")
        self.assertEqual(self.render(str(self.root), _Settings({"project_roots": "not-a-list"})), "")

    def test_default_enabled_when_key_missing(self):
        out = self.render(str(self.root), _Settings({"project_roots": [str(self.root)]}))
        self.assertTrue(out)

    def test_invalid_enabled_type_disables(self):
        for value in ("true", 1, None):
            if value is None:
                continue
            out = self.render(str(self.root), _Settings({"project_roots": [str(self.root)], "workflow_enabled": value}))
            self.assertEqual(out, "")

    def test_invalid_root_entries_ignored(self):
        settings = _Settings({"project_roots": [
            "", "relative/path", 123, None, str(self.root / "does-not-exist"), str(self.root)
        ]})
        self.assertTrue(self.render(str(self.sub), settings))
        settings_bad = _Settings({"project_roots": ["", "relative/path", 123, None, str(self.root / "missing")]})
        self.assertEqual(self.render(str(self.root), settings_bad), "")

    def test_relative_cwd_or_missing_cwd_returns_empty(self):
        settings = _Settings({"project_roots": [str(self.root)]})
        self.assertEqual(self.render("relative/cwd", settings), "")
        self.assertEqual(self.render("", settings), "")
        self.assertEqual(self.render(None, settings), "")
        self.assertEqual(self.render(str(self.root / "missing"), settings), "")

    def test_dotdot_and_trailing_slash_normalized(self):
        settings = _Settings({"project_roots": [str(self.root) + "/"]})
        self.assertTrue(self.render(str(self.sub / ".." / ".."), settings))
        self.assertTrue(self.render(str(self.sub) + "/", settings))

    def test_symlinked_cwd_matches_real_root(self):
        link = Path(self.tmp.name) / "link-to-sub"
        try:
            os.symlink(self.sub, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        out = self.render(str(link), _Settings({"project_roots": [str(self.root)]}))
        self.assertTrue(out)

    def test_settings_error_is_swallowed(self):
        out = self.mod._render_workflow_section(_session(str(self.root)), _services(_ExplodingSettings()))
        self.assertEqual(out, "")

    def test_too_broad_roots_are_ignored(self):
        # "/" and top-level dirs (/vol1, /tmp ...) and $HOME must never enable the reminder.
        broad = ["/", "/vol1", "/tmp", os.path.expanduser("~")]
        settings = _Settings({"project_roots": broad})
        for cwd in ("/", "/vol1", "/tmp", os.path.expanduser("~")):
            self.assertEqual(self.render(cwd, settings), "", cwd)
        # A valid specific root in the same list still works.
        settings_mixed = _Settings({"project_roots": [*broad, str(self.root)]})
        self.assertTrue(self.render(str(self.sub), settings_mixed))

    def test_broad_root_detection(self):
        for path in ("/", "/vol1", "/tmp", os.path.expanduser("~")):
            self.assertTrue(self.mod._is_too_broad(self.mod._real_dir(path)), path)
        self.assertFalse(self.mod._is_too_broad(self.mod._real_dir(str(self.root))))


if __name__ == "__main__":
    unittest.main()
