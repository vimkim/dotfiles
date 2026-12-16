import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUSLINE = ROOT / "dot_claude/executable_statusline.sh"
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


class ClaudeStatuslineTest(unittest.TestCase):
    def render(self, context_window: dict) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                ["bash", str(STATUSLINE)],
                input=json.dumps(
                    {
                        "workspace": {"current_dir": tmp},
                        "model": {"display_name": "Opus 5.5"},
                        "context_window": context_window,
                    }
                ),
                text=True,
                capture_output=True,
                cwd=tmp,
                env={**os.environ, "HOME": tmp, "XDG_CACHE_HOME": tmp},
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        return ANSI_RE.sub("", result.stdout)

    def test_omits_raw_capacity_that_contradicts_the_percentage(self):
        # used_percentage is relative to the auto-compact window, not context_window_size.
        plain = self.render(
            {"total_input_tokens": 43751, "context_window_size": 1000000, "used_percentage": 11}
        )
        self.assertTrue(plain.endswith("ctx █░░░░░░░░░ 11% 43k"), plain)

    def test_hides_context_before_the_first_response(self):
        plain = self.render(
            {"total_input_tokens": 0, "context_window_size": 1000000, "used_percentage": None}
        )
        self.assertNotIn("ctx", plain)


if __name__ == "__main__":
    unittest.main()
