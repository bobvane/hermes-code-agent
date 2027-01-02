"""v0.3.6 poteto 41-prompts discipline checks."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugin" / "skill" / "SKILL.md"
REFS = SKILL.parent / "references"


class V036PotetoPromptsTests(unittest.TestCase):
    def test_goal_alignment_and_accountability(self):
        skill = SKILL.read_text(encoding="utf-8")
        for token in ("Goal alignment (v0.3.6)", "one question at a time",
                      "Goal and principle accountability (v0.3.6)",
                      "which choice it changed", "original goal"):
            self.assertIn(token, skill, token)

    def test_observation_and_shared_premise(self):
        skill = SKILL.read_text(encoding="utf-8")
        proof = (REFS / "verification-proof-bar.md").read_text(encoding="utf-8")
        for token in ("Question the observation first (v0.3.6)",
                      "Question the shared premise (v0.3.6)", "shared premise"):
            self.assertIn(token, skill, token)
        self.assertIn("Indirect evidence does not count (v0.3.6)", proof)
        for token in ("file modification times", "self-reports", "cached output",
                      "question the observation method first"):
            self.assertIn(token, proof, token)

    def test_agent_text_audit_and_optional_blind_eval(self):
        skill = SKILL.read_text(encoding="utf-8")
        gates = (REFS / "quality-gates.md").read_text(encoding="utf-8")
        self.assertIn("Agent-facing text audit (v0.3.6)", skill)
        for token in ("AGENTS.md", "executable checks", "real experiments",
                      "property or bounded destructive tests"):
            self.assertIn(token, skill, token)
        self.assertIn("Optional blind Skill evaluation (v0.3.6)", gates)
        self.assertIn("blind evaluation", gates)


if __name__ == "__main__":
    unittest.main()
