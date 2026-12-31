"""Tests for private_dot_local/bin/executable_apply-kde-shortcuts."""

from __future__ import annotations

from collections.abc import Sequence
from importlib.machinery import SourceFileLoader
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "private_dot_local/bin/executable_apply-kde-shortcuts"
METADATA_PATH = ROOT / "private_dot_local/private_share/kwin/scripts/win-down-restore-minimize/metadata.json"

_loader = SourceFileLoader("apply_kde_shortcuts", str(SCRIPT_PATH))
_spec = importlib.util.spec_from_loader("apply_kde_shortcuts", _loader)
assert _spec is not None
apply_kde = importlib.util.module_from_spec(_spec)
_loader.exec_module(apply_kde)


class ApplyKdeShortcutsTests(unittest.TestCase):
    def test_script_executable_and_metadata_valid(self) -> None:
        self.assertTrue(os.access(SCRIPT_PATH, os.X_OK))
        metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(metadata["KPlugin"]["Id"], "win-down-restore-minimize")

    def test_merge_rule_ids_preserves_order_and_deduplicates(self) -> None:
        self.assertEqual(
            apply_kde.merge_rule_ids("", ["wezterm-maximize", "ghostty-maximize"]),
            "wezterm-maximize,ghostty-maximize",
        )
        self.assertEqual(
            apply_kde.merge_rule_ids("existing-1, existing-2", ["wezterm-maximize", "ghostty-maximize"]),
            "existing-1,existing-2,wezterm-maximize,ghostty-maximize",
        )
        self.assertEqual(
            apply_kde.merge_rule_ids(
                "existing-1,wezterm-maximize,existing-2",
                ["wezterm-maximize", "ghostty-maximize"],
            ),
            "existing-1,wezterm-maximize,existing-2,ghostty-maximize",
        )

    def _run_apply_with_loaded_state(
        self,
        is_loaded: str,
        existing_order: str = "custom-order",
        existing_legacy: str = "",
    ) -> list[list[str]]:
        calls: list[list[str]] = []

        def fake_runner(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
            cmd_list = list(cmd)
            calls.append(cmd_list)
            stdout = ""
            if cmd_list == ["kreadconfig6", "--file", "kwinrulesrc", "--group", "General", "--key", "Order"]:
                stdout = f"{existing_order}\n" if existing_order else ""
            elif cmd_list == ["kreadconfig6", "--file", "kwinrulesrc", "--group", "General", "--key", "rules"]:
                stdout = f"{existing_legacy}\n" if existing_legacy else ""
            elif "org.kde.kwin.Scripting.isScriptLoaded" in cmd_list:
                stdout = f"{is_loaded}\n"
            return subprocess.CompletedProcess(cmd_list, 0, stdout=stdout, stderr="")

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            script = home / apply_kde.KWIN_SCRIPT_REL
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text("// stub\n", encoding="utf-8")

            apply_kde.apply_all(
                run_cmd=fake_runner,
                home=home,
                which=lambda name: f"/usr/bin/{name}",
            )
        return calls

    def test_apply_all_loads_script_when_not_loaded(self) -> None:
        calls = self._run_apply_with_loaded_state("false", existing_order="custom-order", existing_legacy="")
        self.assertIn(
            [
                "busctl",
                "--user",
                "call",
                "org.kde.kglobalaccel",
                "/kglobalaccel",
                "org.kde.KGlobalAccel",
                "setForeignShortcutKeys",
                "asa(ai)",
                "4",
                "kwin",
                "Window Quick Tile Top",
                "KWin",
                "Quick Tile Window to the Top",
                "0",
            ],
            calls,
        )
        self.assertIn(
            [
                "busctl",
                "--user",
                "call",
                "org.kde.kglobalaccel",
                "/kglobalaccel",
                "org.kde.KGlobalAccel",
                "setForeignShortcutKeys",
                "asa(ai)",
                "4",
                "kwin",
                "Window Maximize",
                "KWin",
                "Maximize Window",
                "2",
                "4",
                apply_kde.META_UP,
                "0",
                "0",
                "0",
                "4",
                apply_kde.META_PGUP,
                "0",
                "0",
                "0",
            ],
            calls,
        )
        self.assertIn(
            [
                "kwriteconfig6",
                "--file",
                "kwinrulesrc",
                "--group",
                "General",
                "--key",
                "Order",
                "custom-order,wezterm-maximize,ghostty-maximize",
            ],
            calls,
        )
        self.assertNotIn(
            [
                "kwriteconfig6",
                "--file",
                "kwinrulesrc",
                "--group",
                "General",
                "--key",
                "rules",
                "--delete",
            ],
            calls,
        )
        self.assertIn(["qdbus-qt6", "org.kde.KWin", "/KWin", "reconfigure"], calls)
        self.assertTrue(
            any("org.kde.kwin.Scripting.loadScript" in cmd for cmd in calls),
            "Expected loadScript when isScriptLoaded returns false",
        )
        self.assertIn(["qdbus-qt6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.start"], calls)
        self.assertEqual(
            calls[-1],
            [
                "busctl",
                "--user",
                "call",
                "org.kde.kglobalaccel",
                "/kglobalaccel",
                "org.kde.KGlobalAccel",
                "setForeignShortcutKeys",
                "asa(ai)",
                "4",
                "kwin",
                "Window Restore or Minimize",
                "KWin",
                "Restore or Minimize Window (Windows-like)",
                "1",
                "4",
                apply_kde.META_DOWN,
                "0",
                "0",
                "0",
            ],
        )

    def test_apply_all_merges_legacy_rules_into_order_and_deletes_rules(self) -> None:
        calls = self._run_apply_with_loaded_state(
            "true",
            existing_order="custom-order",
            existing_legacy="legacy-rule,wezterm-maximize",
        )
        self.assertIn(
            [
                "kwriteconfig6",
                "--file",
                "kwinrulesrc",
                "--group",
                "General",
                "--key",
                "Order",
                "custom-order,legacy-rule,wezterm-maximize,ghostty-maximize",
            ],
            calls,
        )
        self.assertIn(
            [
                "kwriteconfig6",
                "--file",
                "kwinrulesrc",
                "--group",
                "General",
                "--key",
                "rules",
                "--delete",
            ],
            calls,
        )

    def test_apply_all_skips_load_when_already_loaded(self) -> None:
        calls = self._run_apply_with_loaded_state("true")
        self.assertFalse(any("org.kde.kwin.Scripting.loadScript" in cmd for cmd in calls))
        self.assertFalse(any("org.kde.kwin.Scripting.start" in cmd for cmd in calls))


if __name__ == "__main__":
    unittest.main()
