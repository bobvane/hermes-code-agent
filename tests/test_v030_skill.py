"""v0.3.0 Skill-layer contract and reminder checks (no Hermes runtime)."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "plugin"
SKILL = ROOT / "skill" / "SKILL.md"
REFS = SKILL.parent / "references"

EXPECTED_REFS = (
    "delegation-policy.md",
    "handoff-format.md",
    "quality-gates.md",
    "roles/explorer.md",
    "roles/developer.md",
    "roles/reviewer-correctness.md",
    "roles/reviewer-quality.md",
    "roles/compatibility-auditor.md",
    "roles/planner.md",
    "verification-proof-bar.md",
)


def _load_module():
    from test_plugin import _FakePlugin, _load_plugin, _restore_sdk

    module, previous = _load_plugin()
    _restore_sdk(previous)
    return module


class V030SkillTests(unittest.TestCase):
    def test_manifest_version_and_unchanged_config_schema(self):
        text = (ROOT / "plugin.yaml").read_text(encoding="utf-8")
        self.assertIn("version: 0.3.4", text)
        self.assertIn("project_roots:", text)
        self.assertIn("workflow_enabled:", text)

    def test_skill_frontmatter_and_sections(self):
        text = SKILL.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: workflow\n"))
        self.assertIn("## Delegation & specialist roles", text)
        self.assertIn("## Reference files", text)
        for heading in ("## 1. Project Recon", "## 2. Plan & Scope", "## 3. Impact & Small Changes",
                        "## 4. Verification & Regression", "## 5. Debug & Root Cause",
                        "## 6. Review & Report", "## Scale by risk"):
            self.assertIn(heading, text)
        for phrase in ("prompt constraint, not a tool-level permission",
                       "no per-task `model` or `toolsets`",
                       "max_cost_usd_per_call",
                       "Checkpoint gate", "Cost gate",
                       "[Skill directory: <abs path>]"):
            self.assertIn(phrase, text)

    def test_all_reference_files_exist_and_are_nonempty(self):
        for rel in EXPECTED_REFS:
            path = REFS / rel
            self.assertTrue(path.is_file(), f"missing reference: {rel}")
            self.assertGreater(len(path.read_text(encoding="utf-8").strip()), 200, rel)
        text = SKILL.read_text(encoding="utf-8")
        for rel in EXPECTED_REFS:
            self.assertIn("references/" + rel, text)

    def test_role_contracts_state_prompt_only_boundary(self):
        for rel in ("roles/explorer.md", "roles/reviewer-correctness.md", "roles/reviewer-quality.md"):
            text = (REFS / rel).read_text(encoding="utf-8")
            self.assertIn("prompt-only read-only", text)

    def test_reminder_stays_within_section_budget_and_mentions_checkpoints(self):
        mod = _load_module()
        reminder = mod._WORKFLOW_REMINDER
        self.assertLessEqual(len(reminder), 400)
        self.assertIn("Project coding mode active", reminder)
        self.assertIn("hermes-code-agent:workflow", reminder)
        self.assertEqual(mod._SECTION_ID, "hermes-code-agent.workflow")
        self.assertEqual(mod._SKILL_PATH, "skill/SKILL.md")

    def test_reference_files_have_no_absolute_host_paths_or_secret_markers(self):
        for path in (SKILL, *[REFS / rel for rel in EXPECTED_REFS]):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("/vol1/hermes", text)
            for marker in ("GITHUB_TOKEN", "-----BEGIN", "projects.db", "state.db"):
                self.assertNotIn(marker, text)


if __name__ == "__main__":
    unittest.main()
