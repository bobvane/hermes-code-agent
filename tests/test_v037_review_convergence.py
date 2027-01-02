"""v0.3.7 Anthropic code-review convergence and approval-granularity checks."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugin" / "skill" / "SKILL.md"
REFS = SKILL.parent / "references"


class V037ReviewConvergenceTests(unittest.TestCase):
    def test_convergence_and_triage(self):
        skill = SKILL.read_text(encoding="utf-8")
        policy = (REFS / "delegation-policy.md").read_text(encoding="utf-8")
        handoff = (REFS / "handoff-format.md").read_text(encoding="utf-8")
        corr = (REFS / "roles" / "reviewer-correctness.md").read_text(encoding="utf-8")
        for token in ("Review convergence (v0.3.7)", "3 rounds", "only the new diff",
                      "Finding triage (v0.3.7)", "Important | Nit | Pre-existing", "Nothing to fix"):
            self.assertIn(token, skill, token)
        self.assertIn("Review convergence and finding triage (v0.3.7)", policy)
        self.assertIn("3-round cap", policy)
        self.assertIn("Fix the class", policy)
        self.assertIn("Finding triage and count-first summary (v0.3.7)", handoff)
        self.assertIn("Pre-existing", corr)

    def test_risk_tier_and_commit_bound_approval(self):
        skill = SKILL.read_text(encoding="utf-8")
        policy = (REFS / "delegation-policy.md").read_text(encoding="utf-8")
        self.assertIn("Risk tier and commit-bound approval (v0.3.7)", skill)
        for token in ("one specific commit/SHA", "never by who executed it", "owns the outcome"):
            self.assertIn(token, skill, token)
        self.assertIn("one specific commit/SHA", policy)

    def test_delivery_triad_and_eval_set(self):
        skill = SKILL.read_text(encoding="utf-8")
        gates = (REFS / "quality-gates.md").read_text(encoding="utf-8")
        self.assertIn("Delivery triad (v0.3.7)", skill)
        for token in ("Testing", "Risk", "How to undo"):
            self.assertIn(token, skill, token)
        self.assertIn("Recurring review findings fixed at source (v0.3.7)", gates)
        self.assertIn("Incident/revert eval set (v0.3.7, optional)", gates)


if __name__ == "__main__":
    unittest.main()
