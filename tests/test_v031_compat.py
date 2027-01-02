"""v0.3.1 Hermes v1.1.2 compatibility text checks."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin"
DOCS = ROOT / "docs"


class V031CompatTests(unittest.TestCase):
    def test_no_stale_dollar_cap_recommendation(self):
        files = [
            PLUGIN / "skill" / "SKILL.md",
            PLUGIN / "skill" / "references" / "delegation-policy.md",
            ROOT / "README.md",
            DOCS / "DESIGN-V0.3.0.md",
            DOCS / "DESIGN-V0.3.1.md",
        ]
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("Use `delegation.max_cost_usd_per_call`", text, path.name)
            self.assertNotIn("可在 Hermes 的 `delegation.max_cost_usd_per_call` 配置", text, path.name)
            if "max_cost_usd_per_call" in text:
                self.assertTrue(any(w in text for w in ("removed", "已移除")), path.name)

    def test_real_v112_cost_knobs_and_conditional_capabilities(self):
        skill = (PLUGIN / "skill" / "SKILL.md").read_text(encoding="utf-8")
        policy = (PLUGIN / "skill" / "references" / "delegation-policy.md").read_text(encoding="utf-8")
        handoff = (PLUGIN / "skill" / "references" / "handoff-format.md").read_text(encoding="utf-8")
        for knob in ("max_iterations", "oneshot_max_children", "max_concurrent_children",
                     "child_timeout_seconds", "max_summary_chars"):
            self.assertIn(knob, policy)
        self.assertIn("delegation.worktree_isolation", skill)
        self.assertIn("workspace isolation, **not** tool-level readonly", skill)
        self.assertIn("passed && current", skill)
        self.assertIn("passed && current", handoff)
        self.assertIn("session_estimated_cost_usd", policy)

    def test_readme_and_docs_match_version(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("| 当前版本 | `0.3.7` |", readme)
        self.assertIn("docs/DESIGN-V0.3.0.md", readme)
        self.assertIn("docs/DESIGN-V0.3.1.md", readme)
        self.assertIn("docs/DESIGN-V0.3.2.md", readme)
        self.assertIn("docs/DESIGN-V0.3.3.md", readme)
        self.assertIn("docs/DESIGN-V0.3.4.md", readme)
        self.assertIn("docs/DESIGN-V0.3.5.md", readme)
        self.assertIn("docs/DESIGN-V0.3.6.md", readme)
        self.assertIn("docs/DESIGN-V0.3.7.md", readme)
        self.assertTrue((DOCS / "DESIGN-V0.3.1.md").is_file())
        self.assertTrue((DOCS / "DESIGN-V0.3.3.md").is_file())
        self.assertTrue((DOCS / "DESIGN-V0.3.4.md").is_file())
        self.assertTrue((DOCS / "DESIGN-V0.3.5.md").is_file())
        self.assertTrue((DOCS / "DESIGN-V0.3.6.md").is_file())
        self.assertTrue((DOCS / "DESIGN-V0.3.7.md").is_file())


if __name__ == "__main__":
    unittest.main()
