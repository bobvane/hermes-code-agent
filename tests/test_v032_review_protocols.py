"""v0.3.2 review protocol and compatibility-auditor checks."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugin" / "skill" / "SKILL.md"
REFS = SKILL.parent / "references"


class V032ReviewProtocolTests(unittest.TestCase):
    def test_falsifiable_verification_protocol(self):
        skill = SKILL.read_text(encoding="utf-8")
        handoff = (REFS / "handoff-format.md").read_text(encoding="utf-8")
        for token in ("Falsifiable verification", "VERIFIED", "NOT VERIFIED", "INCONCLUSIVE",
                      "**baseline**", "**treatment**", "`INCONCLUSIVE` is not a pass"):
            self.assertIn(token, skill, token)
        for token in ("Falsifiable claim protocol", "Claim:", "Baseline:", "Treatment:", "Delta:", "Verdict:"):
            self.assertIn(token, handoff, token)

    def test_algorithm_and_authorization_boundary(self):
        skill = SKILL.read_text(encoding="utf-8")
        developer = (REFS / "roles" / "developer.md").read_text(encoding="utf-8")
        self.assertIn("Authorization does not carry across turns", skill)
        self.assertIn("**The Algorithm**", developer)
        self.assertIn("Inspect the artifact, never a self-report", developer)

    def test_compatibility_auditor_contract(self):
        auditor = (REFS / "roles" / "compatibility-auditor.md").read_text(encoding="utf-8")
        skill = SKILL.read_text(encoding="utf-8")
        policy = (REFS / "delegation-policy.md").read_text(encoding="utf-8")
        for token in ("opt-in only", "one subagent per task", "Do not collapse these checks into one agent prompt",
                      "deterministic_score * 0.7", "Agent Compatibility Score", "Top fixes",
                      "treat it as a repo defect", "prompt-only read-only"):
            self.assertIn(token, auditor, token)
        self.assertIn("references/roles/compatibility-auditor.md", skill)
        self.assertIn("Opt-in compatibility pass", policy)

    def test_quality_gates_hardening(self):
        gates = (REFS / "quality-gates.md").read_text(encoding="utf-8")
        self.assertIn("No `__pycache__` or `*.pyc`", gates)
        self.assertIn("13 files", gates)
        self.assertIn("10 files under `skill/references/`", gates)

    def test_runtime_file_count(self):
        plugin = ROOT / "plugin"
        files = sorted(p.relative_to(plugin).as_posix() for p in plugin.rglob("*") if p.is_file())
        self.assertEqual(len(files), 13, files)
        self.assertFalse(any(f.endswith(".pyc") or "__pycache__" in f for f in files))


if __name__ == "__main__":
    unittest.main()
