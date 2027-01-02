"""v0.3.4 software-factory lessons: A structural routing, B proof bar, C explorer/crique, D planner."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugin" / "skill" / "SKILL.md"
REFS = SKILL.parent / "references"


class V034FactoryLessonsTests(unittest.TestCase):
    def test_structural_lesson_routing(self):
        skill = SKILL.read_text(encoding="utf-8")
        for token in ("Encode lessons in structure", "lint rule", "delete the repeated text",
                      "high-signal", "high-frequency", "high-impact"):
            self.assertIn(token, skill, token)

    def test_proof_bar_contract(self):
        skill = SKILL.read_text(encoding="utf-8")
        proof = (REFS / "verification-proof-bar.md").read_text(encoding="utf-8")
        for token in ("Proof bar (v0.3.4)", "references/verification-proof-bar.md"):
            self.assertIn(token, skill, token)
        for token in ("Three-layer evidence chain", "Real user path", "Trigger + stable end state",
                      "Health check first", "Isolate the run", "success", "cancel", "error", "empty",
                      "persistence", "Version-matched guidance", "browser_exec", "desktop_preview",
                      "user/project-owned", "never reads conversation transcripts or databases"):
            self.assertIn(token, proof, token)

    def test_explorer_angles_and_architecture_lenses(self):
        explorer = (REFS / "roles" / "explorer.md").read_text(encoding="utf-8")
        quality = (REFS / "roles" / "reviewer-quality.md").read_text(encoding="utf-8")
        for token in ("2–4 non-overlapping exploration angles", "without hand-waving", "surprising"):
            self.assertIn(token, explorer, token)
        for token in ("Architecture critique lenses", "Abstraction Fit", "Data Model",
                      "Boundary Discipline", "Evolution Readiness", "Complexity vs. Value", "Consistency"):
            self.assertIn(token, quality, token)

    def test_opt_in_planner(self):
        skill = SKILL.read_text(encoding="utf-8")
        policy = (REFS / "delegation-policy.md").read_text(encoding="utf-8")
        planner = (REFS / "roles" / "planner.md").read_text(encoding="utf-8")
        self.assertIn("references/roles/planner.md", skill)
        self.assertIn("Opt-in Planner (v0.3.4)", policy)
        for token in ("Do not write code", "opt-in only", "two independent reviewers",
                      "[Skill directory: <abs path>]"):
            self.assertIn(token, planner, token)


if __name__ == "__main__":
    unittest.main()
