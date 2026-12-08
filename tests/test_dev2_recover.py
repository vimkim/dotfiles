"""Verify dev2-recover and its dev2-podman-recover alias wrapper."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "private_dot_local/bin/executable_dev2-recover"
SYMLINK_SRC = ROOT / "private_dot_local/bin/symlink_dev2-podman-recover"

STUB_SUDO = r'''#!/usr/bin/env python3
import json
import os
import sys

log_path = os.environ["DEV2_RECOVER_TEST_LOG"]
with open(log_path, "w", encoding="utf-8") as handle:
    json.dump({"argv": sys.argv[1:]}, handle)

stderr_text = os.environ.get("DEV2_RECOVER_TEST_STDERR", "")
if stderr_text:
    sys.stderr.write(stderr_text)

stdout_text = os.environ.get("DEV2_RECOVER_TEST_STDOUT", "")
if stdout_text:
    sys.stdout.write(stdout_text)

sys.exit(int(os.environ.get("DEV2_RECOVER_TEST_EXIT", "0")))
'''


class Dev2RecoverTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="dev2-recover-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.log = self.root / "sudo-call.json"
        self.helper = self.root / "dev2-sos-helper"
        self.helper.write_text("#!/bin/sh\n", encoding="utf-8")
        self.helper.chmod(0o755)
        self.sudo_stub = self.root / "sudo"
        self.sudo_stub.write_text(
            STUB_SUDO.replace("#!/usr/bin/env python3", f"#!{sys.executable}", 1),
            encoding="utf-8",
        )
        self.sudo_stub.chmod(0o755)
        self.env = {
            **os.environ,
            "DEV2_RECOVER_HELPER": str(self.helper),
            "DEV2_RECOVER_SUDO_BIN": str(self.sudo_stub),
            "DEV2_RECOVER_TEST_LOG": str(self.log),
        }

    def run_cmd(
        self,
        *args: str,
        exe: Path = SCRIPT,
        payload: dict | None = None,
        raw_stdout: str | None = None,
        raw_stderr: str = "",
        exit_code: int = 0,
        env_overrides: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.env)
        if payload is not None:
            env["DEV2_RECOVER_TEST_STDOUT"] = json.dumps(payload, ensure_ascii=False) + "\n"
        elif raw_stdout is not None:
            env["DEV2_RECOVER_TEST_STDOUT"] = raw_stdout
        if raw_stderr:
            env["DEV2_RECOVER_TEST_STDERR"] = raw_stderr
        env["DEV2_RECOVER_TEST_EXIT"] = str(exit_code)
        if env_overrides:
            env.update(env_overrides)
        return subprocess.run(
            [str(exe), *args],
            env=env,
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        )

    def test_script_permissions_and_symlink_target(self) -> None:
        mode = SCRIPT.stat().st_mode
        self.assertTrue(mode & stat.S_IXUSR)
        self.assertEqual(SYMLINK_SRC.read_text(encoding="utf-8").strip(), "dev2-recover")

    def test_default_invocation_runs_recover_without_double_dash(self) -> None:
        payload = {
            "ok": True,
            "action": "recover",
            "started": [],
            "skipped_running": ["vimkim1", "vimkim2"],
            "missing": [],
            "failed": [],
            "cooldown_consumed": False,
            "message": "중지된 컨테이너가 없습니다.",
        }
        proc = self.run_cmd(payload=payload)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertIn("중지된 컨테이너가 없습니다.", proc.stdout)
        self.assertIn("skipped running: 2", proc.stdout)
        recorded = json.loads(self.log.read_text(encoding="utf-8"))
        self.assertEqual(recorded["argv"], ["-n", str(self.helper), "recover"])

    def test_explicit_recover_reports_started_skipped_missing_and_failed(self) -> None:
        payload = {
            "ok": False,
            "action": "recover",
            "started": ["vimkim1"],
            "skipped_running": ["vimkim2"],
            "missing": ["youngjun5"],
            "failed": [{"name": "youngjun6", "error": "network error"}],
            "cooldown_consumed": True,
            "message": "1개 시작, 1개 실패했습니다.",
        }
        proc = self.run_cmd("recover", payload=payload, exit_code=1)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("started (1): vimkim1", proc.stdout)
        self.assertIn("skipped running: 1", proc.stdout)
        self.assertIn("missing (1): youngjun5", proc.stdout)
        self.assertIn("1개 시작, 1개 실패했습니다.", proc.stderr)
        self.assertIn("failed: youngjun6: network error", proc.stderr)

    def test_status_prints_summary_and_aligned_table(self) -> None:
        payload = {
            "ok": True,
            "action": "status",
            "cooldown_seconds": 3600,
            "recover_cooldown_remaining_seconds": 125,
            "summary": {"total": 2, "running": 1, "stopped": 1, "missing": 0},
            "containers": [
                {
                    "name": "vimkim1",
                    "ip": "192.168.4.151",
                    "state": "running",
                    "status_text": "Up 2 hours",
                    "cooldown_remaining_seconds": 0,
                },
                {
                    "name": "vimkim2",
                    "ip": "192.168.4.152",
                    "state": "exited",
                    "status_text": "Exited (0) 3 minutes ago",
                    "cooldown_remaining_seconds": 125,
                },
            ],
        }
        proc = self.run_cmd("status", payload=payload)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("dev2 Podman containers: 1/2 running, 1 stopped, 0 missing", proc.stdout)
        self.assertIn("recover cooldown remaining: 2m 5s", proc.stdout)
        self.assertIn("NAME", proc.stdout)
        self.assertIn("COOLDOWN", proc.stdout)
        self.assertIn("vimkim1", proc.stdout)
        self.assertIn("192.168.4.152", proc.stdout)
        self.assertIn("2m 5s", proc.stdout)

    def test_status_json_prints_raw_json_verbatim(self) -> None:
        raw = '{"ok": true, "summary": {"total": 29, "running": 29, "stopped": 0, "missing": 0}}\n'
        proc = self.run_cmd("status", "--json", raw_stdout=raw)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, raw)
        recorded = json.loads(self.log.read_text(encoding="utf-8"))
        self.assertEqual(recorded["argv"], ["-n", str(self.helper), "status"])

    def test_start_validates_name_and_invokes_helper(self) -> None:
        payload = {
            "ok": True,
            "action": "start",
            "started": ["vimkim1"],
            "skipped_running": [],
            "failed": [],
            "cooldown_consumed": True,
            "message": "vimkim1 컨테이너를 시작했습니다.",
        }
        proc = self.run_cmd("start", "vimkim1", payload=payload)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("vimkim1 컨테이너를 시작했습니다.", proc.stdout)
        self.assertIn("started (1): vimkim1", proc.stdout)
        recorded = json.loads(self.log.read_text(encoding="utf-8"))
        self.assertEqual(recorded["argv"], ["-n", str(self.helper), "start", "vimkim1"])

        self.log.unlink()
        for bad in ("--bad", "../escape", "bad name"):
            with self.subTest(bad=bad):
                bad_proc = self.run_cmd("start", bad)
                self.assertEqual(bad_proc.returncode, 2)
                self.assertFalse(self.log.exists())
                self.assertIn("invalid container name", bad_proc.stderr)

    def test_cooldown_and_busy_preserve_exit_codes(self) -> None:
        cooldown_payload = {
            "ok": False,
            "action": "recover",
            "error": "cooldown",
            "cooldown_remaining_seconds": 65,
            "message": "전체 복구는 65초 뒤에 다시 실행할 수 있습니다.",
        }
        proc = self.run_cmd("recover", payload=cooldown_payload, exit_code=3)
        self.assertEqual(proc.returncode, 3)
        self.assertIn("1m 5s", proc.stderr)
        self.assertIn("전체 복구는 65초 뒤에 다시 실행할 수 있습니다.", proc.stderr)

        busy_payload = {
            "ok": False,
            "action": "recover",
            "error": "busy",
            "message": "another recovery operation is in progress",
        }
        proc_busy = self.run_cmd(payload=busy_payload, exit_code=4)
        self.assertEqual(proc_busy.returncode, 4)
        self.assertIn("another recovery operation is in progress", proc_busy.stderr)

    def test_missing_helper_and_sudo_auth_failure(self) -> None:
        missing = self.run_cmd(
            "status",
            env_overrides={"DEV2_RECOVER_HELPER": str(self.root / "nonexistent")},
        )
        self.assertEqual(missing.returncode, 1)
        self.assertIn("install-root-helper.sh", missing.stderr)

        sudo_fail = self.run_cmd(
            "status",
            raw_stdout="",
            raw_stderr="sudo: a password is required",
            exit_code=1,
        )
        self.assertEqual(sudo_fail.returncode, 1)
        self.assertIn("install-root-helper.sh", sudo_fail.stderr)

    def test_symlink_alias_invocation_reflects_program_name(self) -> None:
        alias = self.root / "dev2-podman-recover"
        alias.symlink_to(SCRIPT)
        help_proc = self.run_cmd("--help", exe=alias)
        self.assertEqual(help_proc.returncode, 0, help_proc.stderr)
        self.assertIn("usage: dev2-podman-recover [recover|status|start <name>] [--json]", help_proc.stdout)

        status_proc = self.run_cmd(
            "status",
            "--json",
            exe=alias,
            raw_stdout='{"ok": true, "summary": {"total": 31, "running": 31, "stopped": 0, "missing": 0}}\n',
        )
        self.assertEqual(status_proc.returncode, 0, status_proc.stderr)
        recorded = json.loads(self.log.read_text(encoding="utf-8"))
        self.assertEqual(recorded["argv"], ["-n", str(self.helper), "status"])


if __name__ == "__main__":
    unittest.main()
