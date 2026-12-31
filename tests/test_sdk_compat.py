"""Compatibility checks against the real hermes_sdk when it is importable.

Run with Hermes' Python (which provides the SDK), e.g.:
  PYTHONPATH=<hermes-agent> <venv-python> -m unittest discover -s tests -v
Skipped automatically when hermes_sdk is unavailable.
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "plugin"

try:
    import hermes_sdk
    from hermes_sdk.surface import PromptSession, SystemPromptSection
    from hermes_sdk.commands import Skill
except Exception as exc:  # pragma: no cover - environment dependent
    hermes_sdk = None
    _IMPORT_ERROR = exc


@unittest.skipIf(hermes_sdk is None, "hermes_sdk not importable in this interpreter")
class RealSdkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("hermes_code_agent_sdk_uut", ROOT / "__init__.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_exports_plugin_instance_without_legacy_register(self):
        self.assertIsInstance(self.mod.plugin, hermes_sdk.Plugin)
        self.assertFalse(hasattr(self.mod, "register"))

    def test_skill_declaration_resolves_inside_package(self):
        skills = [v for v in vars(self.mod.plugin)["_extensions"].values() if isinstance(v, Skill)]
        self.assertEqual([s.name for s in skills], ["workflow"])
        resolved = skills[0].resolve(ROOT)
        self.assertEqual(resolved.name, "SKILL.md")
        self.assertTrue(resolved.is_file())

    def test_system_prompt_section_declaration(self):
        sections = [s for s in self.mod.plugin.surfaces if isinstance(s, SystemPromptSection)]
        self.assertEqual(len(sections), 1)
        section = sections[0]
        self.assertEqual(section.id, "hermes-code-agent.workflow")
        self.assertEqual(section.max_chars, 1200)
        self.assertTrue(callable(section.content))
        self.assertTrue(hasattr(PromptSession, "__dataclass_fields__"))
        self.assertIn("cwd", PromptSession.__dataclass_fields__)

    def test_renderer_uses_session_cwd_without_services_context(self):
        # A PromptSession with a non-matching cwd must render empty even with no roots configured.
        session = PromptSession(cwd="/")
        services = type("S", (), {"settings": type("Settings", (), {"get": lambda self, k, d=None: d})()})()
        out = section_content(self.mod)(session, services)
        self.assertEqual(out, "")


def section_content(mod):
    for s in mod.plugin.surfaces:
        if isinstance(s, SystemPromptSection):
            return s.content
    raise AssertionError("no section")


if __name__ == "__main__":
    unittest.main()
