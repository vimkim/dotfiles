#!/usr/bin/env python3
"""Verify no-browser desktop entry and chezmoi modify_ script for mimeapps.list."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODIFY_MIMEAPPS = ROOT / "private_dot_config/modify_mimeapps.list"
DESKTOP_TMPL = ROOT / "private_dot_local/private_share/applications/no-browser.desktop.tmpl"
CHEZMOI = shutil.which("chezmoi")
XDG_MIME = shutil.which("xdg-mime")


def run_modify(stdin: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(MODIFY_MIMEAPPS)],
        input=stdin,
        text=True,
        capture_output=True,
        timeout=5,
        check=False,
    )


class ModifyMimeappsScriptTest(unittest.TestCase):
    def test_script_is_executable_without_tmpl_suffix(self) -> None:
        self.assertTrue(os.access(MODIFY_MIMEAPPS, os.X_OK))
        self.assertFalse(MODIFY_MIMEAPPS.name.endswith(".tmpl"))

    def test_empty_input_creates_default_applications(self) -> None:
        res = run_modify("")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "[Default Applications]\n"
            "x-scheme-handler/http=no-browser.desktop\n"
            "x-scheme-handler/https=no-browser.desktop\n"
            "text/html=no-browser.desktop\n",
        )

    def test_preserves_existing_claude_cli_handler(self) -> None:
        existing = (
            "\n"
            "[Default Applications]\n"
            "x-scheme-handler/claude-cli=claude-code-url-handler.desktop\n"
        )
        res = run_modify(existing)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "\n"
            "[Default Applications]\n"
            "x-scheme-handler/claude-cli=claude-code-url-handler.desktop\n"
            "x-scheme-handler/http=no-browser.desktop\n"
            "x-scheme-handler/https=no-browser.desktop\n"
            "text/html=no-browser.desktop\n",
        )

    def test_preserves_comments_and_other_sections_verbatim(self) -> None:
        existing = (
            "# Local MIME associations\n"
            "[Default Applications]\n"
            "# Keep custom handler\n"
            "x-scheme-handler/claude-cli=claude-code-url-handler.desktop\n"
            "\n"
            "[Added Associations]\n"
            "text/plain=nvim.desktop;\n"
        )
        res = run_modify(existing)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "# Local MIME associations\n"
            "[Default Applications]\n"
            "# Keep custom handler\n"
            "x-scheme-handler/claude-cli=claude-code-url-handler.desktop\n"
            "x-scheme-handler/http=no-browser.desktop\n"
            "x-scheme-handler/https=no-browser.desktop\n"
            "text/html=no-browser.desktop\n"
            "\n"
            "[Added Associations]\n"
            "text/plain=nvim.desktop;\n",
        )

    def test_replaces_existing_https_handler(self) -> None:
        existing = (
            "[Default Applications]\n"
            "x-scheme-handler/https=firefox.desktop\n"
            "x-scheme-handler/claude-cli=claude-code-url-handler.desktop\n"
        )
        res = run_modify(existing)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout,
            "[Default Applications]\n"
            "x-scheme-handler/https=no-browser.desktop\n"
            "x-scheme-handler/claude-cli=claude-code-url-handler.desktop\n"
            "x-scheme-handler/http=no-browser.desktop\n"
            "text/html=no-browser.desktop\n",
        )

    def test_matching_input_outputs_verbatim(self) -> None:
        existing = (
            "# Header comment\n"
            "[Default Applications]\n"
            "x-scheme-handler/claude-cli=claude-code-url-handler.desktop\n"
            "text/html=no-browser.desktop\n"
            "x-scheme-handler/https=no-browser.desktop\n"
            "x-scheme-handler/http=no-browser.desktop\n"
        )
        res = run_modify(existing)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, existing)


@unittest.skipUnless(CHEZMOI, "chezmoi required")
class ChezmoiNoBrowserMimeIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="chezmoi-no-browser-mime-")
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
            ),
            encoding="utf-8",
        )
        self.base = [CHEZMOI, "--source", str(self.source), "--config", str(self.config)]

        modify_dst = self.source / "private_dot_config/modify_mimeapps.list"
        modify_dst.parent.mkdir(parents=True)
        shutil.copy2(MODIFY_MIMEAPPS, modify_dst)

        desktop_dst = (
            self.source
            / "private_dot_local/private_share/applications/no-browser.desktop.tmpl"
        )
        desktop_dst.parent.mkdir(parents=True)
        shutil.copy2(DESKTOP_TMPL, desktop_dst)

        self.mimeapps_target = self.destination / ".config/mimeapps.list"
        self.desktop_target = (
            self.destination / ".local/share/applications/no-browser.desktop"
        )

    def run_chezmoi(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [*self.base, *args],
            env={**os.environ, "HOME": str(self.destination)},
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )

    def test_apply_renders_desktop_and_preserves_unmanaged_mime_entries(self) -> None:
        apply_res = self.run_chezmoi("apply", "--no-tty")
        self.assertEqual(apply_res.returncode, 0, apply_res.stderr)

        desktop_text = self.desktop_target.read_text(encoding="utf-8")
        self.assertIn(
            f"Exec={self.destination}/.local/bin/no-browser %u", desktop_text
        )
        self.assertIn(
            "x-scheme-handler/https=no-browser.desktop",
            self.mimeapps_target.read_text(encoding="utf-8"),
        )
        self.assertEqual(self.run_chezmoi("status").stdout, "")
        self.assertEqual(self.run_chezmoi("diff").stdout, "")

        # Simulate adding an unmanaged MIME handler on disk.
        self.mimeapps_target.write_text(
            self.mimeapps_target.read_text(encoding="utf-8")
            + "x-scheme-handler/foo=foo.desktop\n",
            encoding="utf-8",
        )
        self.assertEqual(self.run_chezmoi("status").stdout, "")
        self.assertEqual(self.run_chezmoi("diff").stdout, "")

    @unittest.skipUnless(XDG_MIME, "xdg-mime required")
    def test_xdg_mime_resolves_http_https_and_html_to_no_browser(self) -> None:
        no_browser_bin = self.destination / ".local/bin/no-browser"
        no_browser_bin.parent.mkdir(parents=True, exist_ok=True)
        no_browser_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        no_browser_bin.chmod(0o755)

        apply_res = self.run_chezmoi("apply", "--no-tty")
        self.assertEqual(apply_res.returncode, 0, apply_res.stderr)

        env = {
            **{
                k: v
                for k, v in os.environ.items()
                if k not in {"DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "XDG_CURRENT_DESKTOP"}
            },
            "HOME": str(self.destination),
            "XDG_CONFIG_HOME": str(self.destination / ".config"),
            "XDG_DATA_HOME": str(self.destination / ".local/share"),
        }
        for mime_type in ("x-scheme-handler/http", "x-scheme-handler/https", "text/html"):
            with self.subTest(mime_type=mime_type):
                res = subprocess.run(
                    [XDG_MIME, "query", "default", mime_type],
                    env=env,
                    text=True,
                    capture_output=True,
                    timeout=10,
                    check=True,
                )
                self.assertEqual(res.stdout.strip(), "no-browser.desktop")


if __name__ == "__main__":
    unittest.main()
