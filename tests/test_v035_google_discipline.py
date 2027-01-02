"""v0.3.5 Google-18-repos engineering discipline checks."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugin" / "skill" / "SKILL.md"
REFS = SKILL.parent / "references"


class V035GoogleDisciplineTests(unittest.TestCase):
    def test_spec_first_and_constraints_once(self):
        skill = SKILL.read_text(encoding="utf-8")
        for token in ("L2/L3 spec-first and constraints once", "one-line spec",
                      "enforce them throughout", "router persona", "L0/L1 intentionally skip"):
            self.assertIn(token, skill, token)

    def test_reviewer_isolation_hard_rules(self):
        policy = (REFS / "delegation-policy.md").read_text(encoding="utf-8")
        corr = (REFS / "roles" / "reviewer-correctness.md").read_text(encoding="utf-8")
        handoff = (REFS / "handoff-format.md").read_text(encoding="utf-8")
        for token in ("Independent reviewer isolation", "never resume a reviewer",
                      "never** parent conversation history", "INCOMPLETE",
                      "do not simulate a reviewer", "isolation unverified"):
            self.assertIn(token, policy, token)
        self.assertIn("INCOMPLETE", corr)
        self.assertIn("Failure semantics (v0.3.5)", handoff)
        self.assertIn("never simulate a missing reviewer", handoff)

    def test_security_evidence_rule(self):
        skill = SKILL.read_text(encoding="utf-8")
        corr = (REFS / "roles" / "reviewer-correctness.md").read_text(encoding="utf-8")
        self.assertIn("Security findings are not auto-merge gates", skill)
        for token in ("Security evidence rule", "isolated reproduction path",
                      "failed reproduction", "human verification", "Do not install or run autonomous vulnerability harnesses"):
            self.assertIn(token, corr, token)

    def test_reference_over_value_and_self_healing(self):
        proof = (REFS / "verification-proof-bar.md").read_text(encoding="utf-8")
        handoff = (REFS / "handoff-format.md").read_text(encoding="utf-8")
        for token in ("Reference over value", "path or URI plus a one-line semantic summary",
                      "Self-healing errors", "fetch the live specification"):
            self.assertIn(token, proof, token)
        self.assertIn("Evidence format (v0.3.5)", handoff)
        self.assertIn("Reference over value", handoff)


if __name__ == "__main__":
    unittest.main()
