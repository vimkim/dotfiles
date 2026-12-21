"""Verify global Antigravity model policy rule."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULE_FILE = ROOT / "dot_gemini/config/rules/model-policy.md"


class AgyModelPolicyTest(unittest.TestCase):
    def test_always_on_frontmatter_and_policy_clauses(self) -> None:
        text = RULE_FILE.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertGreaterEqual(len(lines), 4)
        self.assertEqual(lines[0], "---")
        end_idx = lines.index("---", 1)

        frontmatter: dict[str, str] = {}
        for line in lines[1:end_idx]:
            key, sep, value = line.partition(":")
            self.assertTrue(sep, f"Invalid frontmatter line: {line!r}")
            frontmatter[key.strip()] = value.strip()

        self.assertEqual(frontmatter.get("trigger"), "always_on")
        description = frontmatter.get("description", "")
        self.assertIn("Carbon", description)
        self.assertIn("Helium", description)
        self.assertNotIn("Hydrogen", description)

        body = "\n".join(lines[end_idx + 1 :])
        self.assertIn("Gemini Carbon", body)
        self.assertIn("Gemini Helium", body)
        self.assertIn("gemini-helium-*", body)
        self.assertIn("Gemini Hydrogen", body)
        self.assertNotIn("gemini-4-hydrogen-*", body)
        self.assertIn("invoke_subagent", body)
        self.assertIn("swarm", body)


if __name__ == "__main__":
    unittest.main()
