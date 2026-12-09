"""Verify chezmoi modify_ script for Antigravity CLI hooks."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
AGY_HOOKS_MODIFY = ROOT / "dot_gemini/config/modify_hooks.json"
CHEZMOI = shutil.which("chezmoi")


def run_script(stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(AGY_HOOKS_MODIFY)],
        input=stdin,
        text=True,
        capture_output=True,
        timeout=5,
        check=False,
    )


class AgyModifyHooksTest(unittest.TestCase):
    def test_script_is_executable_without_tmpl_suffix(self) -> None:
        self.assertTrue(os.access(AGY_HOOKS_MODIFY, os.X_OK))
        self.assertFalse(AGY_HOOKS_MODIFY.name.endswith(".tmpl"))

    def test_fresh_install_outputs_shared_hooks_only(self) -> None:
        res = run_script("")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(list(data.keys()), ["herdr-commander"])
        session_start = data["herdr-commander"]["SessionStart"]
        self.assertEqual(len(session_start), 1)
        self.assertIn("hcmd hook session-start --format agy", session_start[0]["command"])
        self.assertEqual(session_start[0]["timeout"], 5)
        self.assertEqual(session_start[0]["type"], "command")
        self.assertEqual(list(session_start[0].keys()), ["command", "timeout", "type"])
        self.assertNotIn("herdr", data)
        self.assertNotIn("/home/vimkim", res.stdout)

    def test_matching_shared_hooks_preserve_input_verbatim(self) -> None:
        existing = (
            "{\n"
            '  "herdr": {\n'
            '    "PreInvocation": [\n'
            "      {\n"
            '        "command": "bash \'/tmp/herdr-agent-state.sh\' session",\n'
            '        "timeout": 10,\n'
            '        "type": "command"\n'
            "      }\n"
            "    ]\n"
            "  },\n"
            '  "herdr-commander": {\n'
            '    "SessionStart": [\n'
            "      {\n"
            '        "command": "sh -c \'[ \\"${HERDR_ENV:-}\\" = \\"1\\" ] && command -v hcmd >/dev/null 2>&1 && exec hcmd hook session-start --format agy; printf \\"{}\\\\n\\"\'",\n'
            '        "timeout": 5,\n'
            '        "type": "command"\n'
            "      }\n"
            "    ]\n"
            "  }\n"
            "}\n"
        )
        res = run_script(existing)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, existing)

    def test_stale_or_missing_shared_hook_merges_and_keeps_local_keys(self) -> None:
        existing = json.dumps(
            {
                "herdr": {
                    "PreInvocation": [
                        {
                            "command": "bash '/tmp/herdr-agent-state.sh' session",
                            "timeout": 10,
                            "type": "command",
                        }
                    ]
                },
                "herdr-commander": {"SessionStart": [{"command": "old", "timeout": 1, "type": "command"}]},
            },
            indent=2,
        )
        res = run_script(existing)
        self.assertEqual(res.returncode, 0, res.stderr)
        merged = json.loads(res.stdout)
        self.assertEqual(
            merged["herdr"],
            {
                "PreInvocation": [
                    {
                        "command": "bash '/tmp/herdr-agent-state.sh' session",
                        "timeout": 10,
                        "type": "command",
                    }
                ]
            },
        )
        self.assertEqual(merged["herdr-commander"]["SessionStart"][0]["timeout"], 5)
        self.assertIn("hcmd hook session-start --format agy", merged["herdr-commander"]["SessionStart"][0]["command"])

    def test_invalid_or_non_object_json_fails(self) -> None:
        for bad in ("{broken json", "[]", '"scalar"'):
            with self.subTest(bad=bad):
                res = run_script(bad)
                self.assertNotEqual(res.returncode, 0)
                self.assertEqual(res.stdout, "")
                self.assertTrue(res.stderr.strip())


@unittest.skipUnless(CHEZMOI, "chezmoi required")
class ChezmoiModifyAgyHooksIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="chezmoi-modify-agy-hooks-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.destination = self.root / "destination"
        self.source.mkdir()
        self.destination.mkdir()
        self.config = self.root / "chezmoi.json"
        self.config.write_text(
            json.dumps(
                {
                    "destDir": str(self.destination),
                    "persistentState": str(self.root / "state.boltdb"),
                    "cacheDir": str(self.root / "cache"),
                }
            )
        )
        self.base = [CHEZMOI, "--source", str(self.source), "--config", str(self.config)]

        hooks_dst = self.source / "dot_gemini/config/modify_hooks.json"
        hooks_dst.parent.mkdir(parents=True)
        shutil.copy2(AGY_HOOKS_MODIFY, hooks_dst)

        self.hooks_src = hooks_dst
        self.hooks_target = self.destination / ".gemini/config/hooks.json"

    def run_chezmoi(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*self.base, *args],
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )

    def test_apply_local_herdr_key_stays_clean_and_shared_updates_merge(self) -> None:
        apply_res = self.run_chezmoi("apply", "--no-tty")
        self.assertEqual(apply_res.returncode, 0, apply_res.stderr)
        self.assertEqual(self.run_chezmoi("status").stdout, "")
        self.assertEqual(self.run_chezmoi("diff").stdout, "")

        # Simulate herdr writing its own hook namespace on disk.
        hooks_data = json.loads(self.hooks_target.read_text(encoding="utf-8"))
        hooks_data["herdr"] = {
            "PreInvocation": [
                {
                    "command": "bash '/tmp/herdr-agent-state.sh' session",
                    "timeout": 10,
                    "type": "command",
                }
            ]
        }
        self.hooks_target.write_text(json.dumps(hooks_data, indent=2) + "\n", encoding="utf-8")

        self.assertEqual(self.run_chezmoi("status").stdout, "")
        self.assertEqual(self.run_chezmoi("diff").stdout, "")

        # Update timeout in the modify_ script; local herdr namespace must survive diff & apply.
        self.hooks_src.write_text(
            self.hooks_src.read_text(encoding="utf-8").replace('"timeout": 5', '"timeout": 8'),
            encoding="utf-8",
        )

        diff_res = self.run_chezmoi("diff")
        self.assertEqual(diff_res.returncode, 0, diff_res.stderr)
        self.assertIn('"timeout": 8', diff_res.stdout)
        self.assertNotIn('"PreInvocation"', diff_res.stdout)

        reapply = self.run_chezmoi("apply", "--no-tty")
        self.assertEqual(reapply.returncode, 0, reapply.stderr)

        new_hooks = json.loads(self.hooks_target.read_text(encoding="utf-8"))
        self.assertEqual(new_hooks["herdr-commander"]["SessionStart"][0]["timeout"], 8)
        self.assertEqual(new_hooks["herdr"], hooks_data["herdr"])
        self.assertEqual(self.run_chezmoi("status").stdout, "")
        self.assertEqual(self.run_chezmoi("diff").stdout, "")

    def test_repo_scripts_classification_excludes_hooks_json(self) -> None:
        scripts = subprocess.run(
            [CHEZMOI, "--source", str(ROOT), "managed", "--include=scripts"],
            text=True,
            capture_output=True,
            check=True,
        ).stdout.splitlines()
        self.assertNotIn(".gemini/config/hooks.json", scripts)


if __name__ == "__main__":
    unittest.main()
