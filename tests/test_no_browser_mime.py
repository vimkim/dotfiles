#!/usr/bin/env python3
"""Verify no-browser desktop entry and chezmoi modify_ script for mimeapps.list."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODIFY_MIMEAPPS = ROOT / "private_dot_config/modify_mimeapps.list"
DESKTOP_TMPL = ROOT / "private_dot_local/private_share/applications/no-browser.desktop.tmpl"
NO_BROWSER_OPEN = ROOT / "private_dot_local/bin/executable_no-browser-open"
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
            f"Exec={self.destination}/.local/bin/no-browser-open %u", desktop_text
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
        no_browser_bin = self.destination / ".local/bin/no-browser-open"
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


class NoBrowserOpenGuardTest(unittest.TestCase):
    URL = "https://example.com/guard-test"

    def run_guard(
        self,
        environment: dict[str, str],
        stubs: tuple[str, ...] = ("no-browser", "firefox", "custom-browser", "wslview"),
        include_system_path: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory(prefix="no-browser-open-") as tmpdir:
            root = Path(tmpdir)
            local_bin = root / "local-bin"
            other_bin = root / "other-bin"
            local_bin.mkdir()
            other_bin.mkdir()

            guard_path = local_bin / "no-browser-open"
            shutil.copy2(NO_BROWSER_OPEN, guard_path)
            guard_path.chmod(0o755)

            for name in stubs:
                target_dir = local_bin if name == "no-browser" else other_bin
                stub = target_dir / name
                stub.write_text(
                    textwrap.dedent(
                        f"""\
                        #!/bin/sh
                        printf '{name} %s\\n' "$*"
                        """
                    ),
                    encoding="utf-8",
                )
                stub.chmod(0o755)

            path_parts = [str(local_bin), str(other_bin)]
            if include_system_path:
                path_parts.extend(["/usr/bin", "/bin"])
            env = {
                "PATH": ":".join(path_parts),
                "HOME": str(root),
                **environment,
            }
            return subprocess.run(
                [str(guard_path), self.URL],
                env=env,
                text=True,
                capture_output=True,
                timeout=5,
                check=False,
            )

    def test_blocks_over_ssh_even_with_local_display(self) -> None:
        res = self.run_guard(
            {"SSH_CONNECTION": "1.2.3.4 1 5.6.7.8 22", "DISPLAY": ":0"}
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, f"no-browser {self.URL}\n")

    def test_blocks_forwarded_display_without_ssh_vars(self) -> None:
        res = self.run_guard({"DISPLAY": "localhost:10.0"})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, f"no-browser {self.URL}\n")

    def test_blocks_headless_without_display_or_wayland(self) -> None:
        res = self.run_guard({})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, f"no-browser {self.URL}\n")

    def test_local_desktop_uses_custom_browser_from_env(self) -> None:
        res = self.run_guard({"DISPLAY": ":0", "BROWSER": "custom-browser"})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, f"custom-browser {self.URL}\n")

    def test_local_desktop_skips_guarded_browser_entries_and_launches_firefox(self) -> None:
        res = self.run_guard(
            {
                "DISPLAY": ":0",
                "BROWSER": "/tmp/no-browser:xdg-open:no-browser-open",
            }
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, f"firefox {self.URL}\n")

    def test_local_wayland_launches_firefox_without_browser_env(self) -> None:
        res = self.run_guard({"WAYLAND_DISPLAY": "wayland-0"})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, f"firefox {self.URL}\n")

    def test_local_desktop_falls_back_to_no_browser_when_no_browser_found(self) -> None:
        res = self.run_guard(
            {"DISPLAY": ":0"}, stubs=("no-browser",), include_system_path=False
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, f"no-browser {self.URL}\n")


if __name__ == "__main__":
    unittest.main()
