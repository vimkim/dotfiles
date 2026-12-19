"""Unit tests for the WSL-only fcvpn wrapper and retirement of my-wsl-fortivpn-launcher.sh."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "private_dot_local/bin/executable_fcvpn"
OLD_LAUNCHER = ROOT / "private_dot_local/bin/executable_my-wsl-fortivpn-launcher.sh"
CHEZMOIIGNORE = ROOT / ".chezmoiignore"
CHEZMOIREMOVE = ROOT / ".chezmoiremove"


def make_executable(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


class TestFcvpnWrapper(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.log_file = self.root / "argv.json"
        self.proc_version = self.root / "proc_version"
        self.proc_version.write_text("Linux version 6.12.0-arch1-1\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _base_env(self, *, path_prefix: Path | None = None, wsl: bool = True) -> dict[str, str]:
        env = {
            "HOME": str(self.root / "home"),
            "USER": "no_such_wsl_test_user",
            "PATH": str(path_prefix) if path_prefix is not None else f"{self.bin_dir}:/usr/bin:/bin",
            "FCVPN_PROC_VERSION": str(self.proc_version),
        }
        if wsl:
            env["WSL_DISTRO_NAME"] = "Ubuntu"
        return env

    def _write_fcvpn_stub(self, target: Path, exit_code: int = 0) -> Path:
        return make_executable(
            target,
            f"""#!/usr/bin/env python3
import json, sys
with open({str(self.log_file)!r}, "w", encoding="utf-8") as fh:
    json.dump({{"exe": {str(target)!r}, "argv": sys.argv[1:]}}, fh)
sys.exit({exit_code})
""",
        )

    def test_forwards_args_and_exit_code_via_path_fcvpn_exe(self) -> None:
        stub = self._write_fcvpn_stub(self.bin_dir / "fcvpn.exe", exit_code=42)
        env = self._base_env(wsl=True)
        res = subprocess.run(
            ["bash", str(WRAPPER), "status", "--tunnel", "cub_ipsec"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 42, res.stderr)
        recorded = json.loads(self.log_file.read_text(encoding="utf-8"))
        self.assertEqual(recorded["exe"], str(stub))
        self.assertEqual(recorded["argv"], ["status", "--tunnel", "cub_ipsec"])

    def test_falls_back_to_windows_home_local_bin(self) -> None:
        win_home = self.root / "winhome"
        stub = self._write_fcvpn_stub(win_home / ".local/bin/fcvpn.exe", exit_code=0)
        env = self._base_env(wsl=True)
        env["FCVPN_WINDOWS_HOME"] = str(win_home)
        res = subprocess.run(
            ["bash", str(WRAPPER), "list"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        recorded = json.loads(self.log_file.read_text(encoding="utf-8"))
        self.assertEqual(recorded["exe"], str(stub))
        self.assertEqual(recorded["argv"], ["list"])

    def test_falls_back_via_cmd_exe_and_wslpath(self) -> None:
        win_home = self.root / "winhome"
        stub = self._write_fcvpn_stub(win_home / ".local/bin/fcvpn.exe", exit_code=0)
        make_executable(
            self.bin_dir / "cmd.exe",
            "#!/bin/sh\nprintf 'C:\\\\Users\\\\tester\\r\\n'\n",
        )
        make_executable(
            self.bin_dir / "wslpath",
            f"#!/bin/sh\nprintf '%s\\n' {str(win_home)!r}\n",
        )
        env = self._base_env(wsl=True)
        res = subprocess.run(
            ["bash", str(WRAPPER), "--help"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        recorded = json.loads(self.log_file.read_text(encoding="utf-8"))
        self.assertEqual(recorded["exe"], str(stub))
        self.assertEqual(recorded["argv"], ["--help"])

    def test_missing_fcvpn_exe_exits_127_with_install_hint(self) -> None:
        env = self._base_env(wsl=True)
        env["FCVPN_WINDOWS_HOME"] = str(self.root / "nonexistent-winhome")
        res = subprocess.run(
            ["bash", str(WRAPPER), "status"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 127)
        self.assertIn("fcvpn.exe", res.stderr)
        self.assertIn("cubvpn-ipsec-windows", res.stderr)

    def test_non_wsl_exits_nonzero(self) -> None:
        self._write_fcvpn_stub(self.bin_dir / "fcvpn.exe", exit_code=0)
        env = self._base_env(wsl=False)
        res = subprocess.run(
            ["bash", str(WRAPPER), "status"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("WSL only", res.stderr)
        self.assertFalse(self.log_file.exists())

    def test_chezmoiignore_template_wsl_vs_non_wsl(self) -> None:
        template = CHEZMOIIGNORE.read_text(encoding="utf-8")

        def render(override: dict[str, object]) -> str:
            res = subprocess.run(
                [
                    "chezmoi",
                    "--source",
                    str(ROOT),
                    "execute-template",
                    "--override-data",
                    json.dumps(override),
                ],
                input=template,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            return res.stdout

        wsl_out = render(
            {
                "chezmoi": {
                    "os": "linux",
                    "kernel": {"osrelease": "6.18.33.2-microsoft-standard-WSL2"},
                }
            }
        )
        self.assertNotIn(".local/bin/fcvpn", wsl_out.splitlines())

        linux_out = render(
            {
                "chezmoi": {
                    "os": "linux",
                    "kernel": {"osrelease": "6.12.0-arch1-1"},
                }
            }
        )
        self.assertIn(".local/bin/fcvpn", linux_out.splitlines())

        macos_out = render({"chezmoi": {"os": "darwin", "kernel": None}})
        self.assertIn(".local/bin/fcvpn", macos_out.splitlines())

    def test_old_wsl_fortivpn_launcher_retired(self) -> None:
        self.assertFalse(OLD_LAUNCHER.exists())
        remove_lines = [
            line.strip()
            for line in CHEZMOIREMOVE.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        self.assertIn(".local/bin/my-wsl-fortivpn-launcher.sh", remove_lines)


if __name__ == "__main__":
    unittest.main()
