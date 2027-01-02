"""v0.3.3 noodle-derived review contracts and activation-pointer checks."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugin" / "skill" / "SKILL.md"
REFS = SKILL.parent / "references"


class V033NoodleUpgradeTests(unittest.TestCase):
    def test_adversarial_review_contract(self):
        skill = SKILL.read_text(encoding="utf-8")
        corr = (REFS / "roles" / "reviewer-correctness.md").read_text(encoding="utf-8")
        handoff = (REFS / "handoff-format.md").read_text(encoding="utf-8")
        policy = (REFS / "delegation-policy.md").read_text(encoding="utf-8")
        for token in ("## Intent", "Skeptic", "Architect", "Minimalist", "CONTESTED",
                      "What Went Well", "Lead Judgment"):
            self.assertIn(token, corr, token)
        for token in ("CONTESTED", "What Went Well", "Lead Judgment", "Skeptic", "Architect", "Minimalist"):
            self.assertIn(token, handoff, token)
        for token in ("Reviewer sizing and lenses", "<50 lines", "200+ lines", "default cap"):
            self.assertIn(token, policy, token)
        self.assertIn("Review verdicts (v0.3.3)", skill)

    def test_ordered_quality_gate(self):
        q = (REFS / "roles" / "reviewer-quality.md").read_text(encoding="utf-8")
        for token in ("Assessment pipeline", "Scope check", "Code quality", "Principle compliance",
                      "Test evidence", "Runtime verification", "stop early", '"It compiles" is not verification',
                      "checks.files_changed"):
            self.assertIn(token, q, token)

    def test_c1_c2_d_e(self):
        gates = (REFS / "quality-gates.md").read_text(encoding="utf-8")
        skill = SKILL.read_text(encoding="utf-8")
        self.assertIn("Skill authoring self-check", gates)
        self.assertIn("one skill, one job", gates)
        self.assertIn("activation pointer", skill)
        self.assertIn("durability test", skill)
        self.assertIn("Do **not** mine conversation transcripts", skill)
        self.assertIn("Trust dial (v0.3.3, prompt-level only)", skill)
        self.assertIn("302 字符原文（渲染后 301 字符）", (ROOT / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
