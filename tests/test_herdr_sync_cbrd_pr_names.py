#!/usr/bin/env python3

from __future__ import annotations

import importlib.machinery
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "private_dot_local/bin/executable_herdr-sync-cbrd-pr-names"
)


def load_module() -> Any:
    loader = importlib.machinery.SourceFileLoader("herdr_sync_cbrd_pr_names", str(SCRIPT_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


MOD = load_module()


def make_xref_payload(bundles: list[dict[str, Any]], standalone_tc: list[dict[str, Any]] | None = None) -> str:
    return json.dumps(
        {
            "ok": True,
            "schema_version": 1,
            "data": {
                "bundles": bundles,
                "standalone_tc_private": standalone_tc or [],
                "standalone_tc_public": [],
            },
        }
    )


class HerdrSyncCbrdPrNamesTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache_dir = self.root / "cache"
        self.commands: list[list[str]] = []

    def _run_main(self, argv: list[str], runner: Any) -> tuple[int, str, str]:
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
            code = MOD.main(argv, cache_dir=self.cache_dir, runner=runner)
        return code, stdout_buf.getvalue(), stderr_buf.getvalue()

    def test_renames_open_or_draft_and_ignores_suffixed_or_closed(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28277"},
            {"workspace_id": "w2", "label": "CBRD-28536"},
            {"workspace_id": "w3", "label": "CBRD-28429-review"},
            {"workspace_id": "w4", "label": "CBRD-28277-pr-8843"},
            {"workspace_id": "w5", "label": "PR-8889"},
            {"workspace_id": "w6", "label": "chezmoi"},
        ]

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            self.commands.append(list(cmd))
            if cmd == ["herdr", "workspace", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0, json.dumps({"result": {"workspaces": workspaces}}), ""
                )
            if cmd[:3] == ["cubrid-xref", "--json", "--no-jira"]:
                ticket = cmd[-1]
                if ticket == "CBRD-28277":
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        make_xref_payload(
                            [
                                {
                                    "engine": {
                                        "number": 8843,
                                        "state": "open",
                                        "is_draft": True,
                                        "url": "https://github.com/CUBRID/cubrid/pull/8843",
                                        "head_ref": "CBRD-28277",
                                    }
                                }
                            ]
                        ),
                        "",
                    )
                if ticket == "CBRD-28536":
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        make_xref_payload(
                            [
                                {
                                    "engine": {
                                        "number": 8800,
                                        "state": "closed",
                                        "is_draft": False,
                                        "url": "https://github.com/CUBRID/cubrid/pull/8800",
                                        "head_ref": "CBRD-28536",
                                    }
                                }
                            ],
                            standalone_tc=[{"number": 5000, "state": "open"}],
                        ),
                        "",
                    )
            if cmd[:3] == ["herdr", "workspace", "rename"]:
                return subprocess.CompletedProcess(cmd, 0, "{}", "")
            raise AssertionError(f"Unexpected command: {cmd}")

        code, out, err = self._run_main(["--json"], fake_run)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["scanned"], 2)
        self.assertEqual(
            payload["renamed"],
            [
                {
                    "workspace_id": "w1",
                    "old_label": "CBRD-28277",
                    "new_label": "CBRD-28277-pr-8843",
                    "pr_number": 8843,
                    "pr_url": "https://github.com/CUBRID/cubrid/pull/8843",
                }
            ],
        )
        self.assertEqual(
            payload["skipped"],
            [
                {
                    "workspace_id": "w2",
                    "label": "CBRD-28536",
                    "ticket": "CBRD-28536",
                    "reason": "no_open_engine_pr",
                }
            ],
        )
        self.assertIn(["herdr", "workspace", "rename", "w1", "CBRD-28277-pr-8843"], self.commands)
        self.assertEqual(
            sum(1 for cmd in self.commands if cmd[:3] == ["herdr", "workspace", "rename"]),
            1,
        )

    def test_deduplicates_xref_lookup_across_duplicate_spaces(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28277"},
            {"workspace_id": "w2", "label": "cbrd-28277"},
        ]

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            self.commands.append(list(cmd))
            if cmd == ["herdr", "workspace", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0, json.dumps({"result": {"workspaces": workspaces}}), ""
                )
            if cmd[:3] == ["cubrid-xref", "--json", "--no-jira"]:
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    make_xref_payload(
                        [
                            {
                                "engine": {
                                    "number": 8843,
                                    "state": "open",
                                    "url": "https://github.com/CUBRID/cubrid/pull/8843",
                                }
                            }
                        ]
                    ),
                    "",
                )
            if cmd[:3] == ["herdr", "workspace", "rename"]:
                return subprocess.CompletedProcess(cmd, 0, "{}", "")
            raise AssertionError(f"Unexpected command: {cmd}")

        code, out, _ = self._run_main(["--json"], fake_run)
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(len(payload["renamed"]), 2)
        xref_calls = [cmd for cmd in self.commands if cmd[0] == "cubrid-xref"]
        self.assertEqual(len(xref_calls), 1)
        self.assertEqual(xref_calls[0][-1], "CBRD-28277")

    def test_disambiguates_multiple_open_prs_via_pane_git_and_skips_ambiguous(self) -> None:
        wt_one = self.root / "wt1"
        wt_two = self.root / "wt2"
        wt_one.mkdir()
        wt_two.mkdir()

        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28277"},
            {"workspace_id": "w2", "label": "CBRD-28277"},
        ]
        bundles = [
            {
                "engine": {
                    "number": 8843,
                    "state": "open",
                    "url": "https://github.com/CUBRID/cubrid/pull/8843",
                    "head_ref": "CBRD-28277",
                }
            },
            {
                "engine": {
                    "number": 8850,
                    "state": "open",
                    "url": "https://github.com/CUBRID/cubrid/pull/8850",
                    "head_ref": "CBRD-28277-11.5",
                }
            },
        ]

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            self.commands.append(list(cmd))
            if cmd == ["herdr", "workspace", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0, json.dumps({"result": {"workspaces": workspaces}}), ""
                )
            if cmd[:3] == ["cubrid-xref", "--json", "--no-jira"]:
                return subprocess.CompletedProcess(cmd, 0, make_xref_payload(bundles), "")
            if cmd == ["herdr", "pane", "list", "--workspace", "w1"]:
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    json.dumps({"result": {"panes": [{"pane_id": "w1:p1", "cwd": str(wt_one)}]}}),
                    "",
                )
            if cmd == ["herdr", "pane", "list", "--workspace", "w2"]:
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    json.dumps({"result": {"panes": [{"pane_id": "w2:p1", "cwd": str(wt_two)}]}}),
                    "",
                )
            if cmd == ["git", "-C", str(wt_one.resolve()), "rev-parse", "--abbrev-ref", "HEAD"]:
                return subprocess.CompletedProcess(cmd, 0, "CBRD-28277-review\n", "")
            if cmd == ["git", "-C", str(wt_one.resolve()), "config", "--get", "branch.CBRD-28277-review.pr-url"]:
                return subprocess.CompletedProcess(
                    cmd, 0, "https://github.com/CUBRID/cubrid/pull/8850\n", ""
                )
            if cmd == ["git", "-C", str(wt_two.resolve()), "rev-parse", "--abbrev-ref", "HEAD"]:
                return subprocess.CompletedProcess(cmd, 0, "other-branch\n", "")
            if cmd == ["git", "-C", str(wt_two.resolve()), "config", "--get", "branch.other-branch.pr-url"]:
                return subprocess.CompletedProcess(cmd, 1, "", "")
            if cmd[:3] == ["herdr", "workspace", "rename"]:
                return subprocess.CompletedProcess(cmd, 0, "{}", "")
            raise AssertionError(f"Unexpected command: {cmd}")

        code, out, _ = self._run_main(["--json"], fake_run)
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(len(payload["renamed"]), 1)
        self.assertEqual(payload["renamed"][0]["workspace_id"], "w1")
        self.assertEqual(payload["renamed"][0]["new_label"], "CBRD-28277-pr-8850")
        self.assertEqual(
            payload["skipped"],
            [
                {
                    "workspace_id": "w2",
                    "label": "CBRD-28277",
                    "ticket": "CBRD-28277",
                    "reason": "multiple_open_engine_prs",
                    "candidate_prs": [8843, 8850],
                }
            ],
        )

    def test_dry_run_and_refresh_forwarding(self) -> None:
        workspaces = [{"workspace_id": "w1", "label": "CBRD-28277"}]

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            self.commands.append(list(cmd))
            if cmd == ["herdr", "workspace", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0, json.dumps({"result": {"workspaces": workspaces}}), ""
                )
            if cmd[:3] == ["cubrid-xref", "--json", "--no-jira"]:
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    make_xref_payload(
                        [{"engine": {"number": 8843, "state": "open", "url": "https://github.com/CUBRID/cubrid/pull/8843"}}]
                    ),
                    "",
                )
            raise AssertionError(f"Unexpected command: {cmd}")

        code, out, _ = self._run_main(["--dry-run", "--refresh", "--json"], fake_run)
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["dry_run"])
        self.assertEqual(len(payload["renamed"]), 1)
        self.assertIn(["cubrid-xref", "--json", "--no-jira", "--refresh", "CBRD-28277"], self.commands)
        self.assertFalse(any(cmd[:3] == ["herdr", "workspace", "rename"] for cmd in self.commands))

    def test_ignore_no_session_vs_strict_failure(self) -> None:
        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 1, "", "no running herdr server")

        code_strict, out_strict, err_strict = self._run_main([], fake_run)
        self.assertEqual(code_strict, 1)
        self.assertEqual(out_strict, "")
        self.assertIn("herdr workspace list failed", err_strict)

        code_ignored, out_ignored, err_ignored = self._run_main(
            ["--ignore-no-session", "--json"], fake_run
        )
        self.assertEqual(code_ignored, 0)
        self.assertEqual(err_ignored, "")
        payload = json.loads(out_ignored)
        self.assertTrue(payload["ok"])
        self.assertFalse(payload["herdr_available"])

    def test_xref_exit_1_is_skip_while_exit_75_is_error(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28536"},
            {"workspace_id": "w2", "label": "CBRD-28277"},
        ]

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if cmd == ["herdr", "workspace", "list"]:
                return subprocess.CompletedProcess(
                    cmd, 0, json.dumps({"result": {"workspaces": workspaces}}), ""
                )
            if cmd[:3] == ["cubrid-xref", "--json", "--no-jira"]:
                if cmd[-1] == "CBRD-28536":
                    return subprocess.CompletedProcess(cmd, 1, "", "not found")
                return subprocess.CompletedProcess(cmd, 75, "", "GitHub rate limit")
            raise AssertionError(f"Unexpected command: {cmd}")

        code, out, _ = self._run_main(["--json"], fake_run)
        self.assertEqual(code, 1)
        payload = json.loads(out)
        self.assertFalse(payload["ok"])
        self.assertEqual(
            payload["skipped"],
            [
                {
                    "workspace_id": "w1",
                    "label": "CBRD-28536",
                    "ticket": "CBRD-28536",
                    "reason": "no_open_engine_pr",
                }
            ],
        )
        self.assertEqual(len(payload["errors"]), 1)
        self.assertIn("75", payload["errors"][0])


if __name__ == "__main__":
    unittest.main()
