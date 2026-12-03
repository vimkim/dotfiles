#!/usr/bin/env python3

import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest


WORKTREE_ROOT = Path(__file__).resolve().parents[1]
HELPER = WORKTREE_ROOT / "private_dot_local/bin/executable_herdr-sort-workspaces"


def load_module():
    loader = importlib.machinery.SourceFileLoader("herdr_sort_workspaces", str(HELPER))
    spec = importlib.util.spec_from_loader("herdr_sort_workspaces", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class MockHerdrServer:
    def __init__(self, socket_path: Path, workspaces: list[dict[str, str]]) -> None:
        self.socket_path = socket_path
        self.workspaces = [dict(ws) for ws in workspaces]
        self.calls: list[tuple[str, dict]] = []
        self.errors: list[Exception] = []
        self.stop = threading.Event()
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener.bind(str(socket_path))
        self.listener.settimeout(0.05)
        self.listener.listen()
        self.thread = threading.Thread(target=self.serve, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, _exc_type, _exc_value, _traceback) -> None:
        self.stop.set()
        self.thread.join(timeout=1)
        self.listener.close()
        if self.errors:
            raise self.errors[0]

    def serve(self) -> None:
        while not self.stop.is_set():
            try:
                connection, _ = self.listener.accept()
            except TimeoutError:
                continue

            try:
                with connection, connection.makefile("rwb") as stream:
                    line = stream.readline()
                    if not line:
                        continue
                    request = json.loads(line)
                    response = {
                        "id": request["id"],
                        "result": self.handle(request["method"], request["params"]),
                    }
                    stream.write(json.dumps(response).encode("utf-8") + b"\n")
                    stream.flush()
            except Exception as exc:
                self.errors.append(exc)
                return

    def handle(self, method: str, params: dict) -> dict:
        self.calls.append((method, params))
        if method == "session.snapshot":
            return {
                "type": "session_snapshot",
                "snapshot": {
                    "workspaces": [dict(ws) for ws in self.workspaces],
                },
            }

        if method == "workspace.move":
            wid = params["workspace_id"]
            source_index = next(
                idx for idx, ws in enumerate(self.workspaces) if ws["workspace_id"] == wid
            )
            insert_index = params["insert_index"]
            workspace = self.workspaces.pop(source_index)
            if insert_index > source_index:
                insert_index -= 1
            self.workspaces.insert(insert_index, workspace)
            return {"type": "workspace_list"}

        raise AssertionError(f"unexpected method: {method}")


class HerdrSortWorkspacesTest(unittest.TestCase):
    def run_cli(
        self,
        workspaces: list[dict[str, str]],
        args: list[str],
        *,
        use_socket_flag: bool = False,
    ) -> tuple[subprocess.CompletedProcess[str], MockHerdrServer]:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            socket_path = tmp / "herdr.sock"
            env = os.environ.copy()
            env.pop("HERDR_SOCKET_PATH", None)
            if not use_socket_flag:
                env["HERDR_SOCKET_PATH"] = str(socket_path)

            cli_args = [sys.executable, str(HELPER), *args]
            if use_socket_flag:
                cli_args.extend(["--socket", str(socket_path)])

            with MockHerdrServer(socket_path, workspaces) as server:
                proc = subprocess.run(
                    cli_args,
                    capture_output=True,
                    check=False,
                    env=env,
                    text=True,
                )
            return proc, server

    def test_bucket_ordering_and_numeric_cbrd_ascending(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28051"},
            {"workspace_id": "w2", "label": "my-cubrid-schedule"},
            {"workspace_id": "w3", "label": "Herdr Commander"},
            {"workspace_id": "w4", "label": "CBRD-9999"},
            {"workspace_id": "w5", "label": "develop"},
            {"workspace_id": "w6", "label": "herdr-commander"},
            {"workspace_id": "w7", "label": "CBRD-10000"},
        ]

        proc, server = self.run_cli(workspaces, [])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            [(ws["workspace_id"], ws["label"]) for ws in server.workspaces],
            [
                ("w3", "Herdr Commander"),
                ("w6", "herdr-commander"),
                ("w5", "develop"),
                ("w2", "my-cubrid-schedule"),
                ("w4", "CBRD-9999"),
                ("w7", "CBRD-10000"),
                ("w1", "CBRD-28051"),
            ],
        )

    def test_suffix_sorting_and_duplicate_stability(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28051-pr-8844"},
            {"workspace_id": "w2", "label": "CBRD-28277"},
            {"workspace_id": "w3", "label": "CBRD-28051-bench"},
            {"workspace_id": "w4", "label": "CBRD-28051"},
            {"workspace_id": "w5", "label": "CBRD-28277"},
        ]

        proc, server = self.run_cli(workspaces, [])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            [(ws["workspace_id"], ws["label"]) for ws in server.workspaces],
            [
                ("w4", "CBRD-28051"),
                ("w3", "CBRD-28051-bench"),
                ("w1", "CBRD-28051-pr-8844"),
                ("w2", "CBRD-28277"),
                ("w5", "CBRD-28277"),
            ],
        )

    def test_desc_keeps_bare_cbrd_above_suffixed(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28051-pr-8844"},
            {"workspace_id": "w2", "label": "CBRD-26659"},
            {"workspace_id": "w3", "label": "CBRD-28051"},
            {"workspace_id": "w4", "label": "herdr-commander"},
            {"workspace_id": "w5", "label": "chezmoi"},
        ]

        proc, server = self.run_cli(workspaces, ["--desc"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            [(ws["workspace_id"], ws["label"]) for ws in server.workspaces],
            [
                ("w4", "herdr-commander"),
                ("w5", "chezmoi"),
                ("w3", "CBRD-28051"),
                ("w1", "CBRD-28051-pr-8844"),
                ("w2", "CBRD-26659"),
            ],
        )

    def test_general_bucket_sorts_by_natural_name(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "review-pr-10000"},
            {"workspace_id": "w2", "label": "chezmoi"},
            {"workspace_id": "w3", "label": "CBRD-28051"},
            {"workspace_id": "w4", "label": "review-pr-9999"},
            {"workspace_id": "w5", "label": "Cubrid-tc-health"},
            {"workspace_id": "w6", "label": "chezmoi"},
            {"workspace_id": "w7", "label": "herdr-commander"},
            {"workspace_id": "w8", "label": "cubrid-dev2-pr-calendar"},
        ]
        expected_general = [
            ("w2", "chezmoi"),
            ("w6", "chezmoi"),
            ("w8", "cubrid-dev2-pr-calendar"),
            ("w5", "Cubrid-tc-health"),
            ("w4", "review-pr-9999"),
            ("w1", "review-pr-10000"),
        ]

        for args in ([], ["--desc"]):
            with self.subTest(args=args):
                proc, server = self.run_cli(workspaces, args)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(
                    [(ws["workspace_id"], ws["label"]) for ws in server.workspaces],
                    [("w7", "herdr-commander"), *expected_general, ("w3", "CBRD-28051")],
                )

    def test_pr_workspaces_are_not_renamed_and_sort_in_general_bucket(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28051"},
            {"workspace_id": "w2", "label": "PR-8844"},
            {"workspace_id": "w3", "label": "PR-8844-review"},
            {"workspace_id": "w4", "label": "herdr-commander"},
        ]

        proc, server = self.run_cli(workspaces, [])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertFalse(any(method == "workspace.rename" for method, _ in server.calls))
        self.assertEqual(
            [(ws["workspace_id"], ws["label"]) for ws in server.workspaces],
            [
                ("w4", "herdr-commander"),
                ("w2", "PR-8844"),
                ("w3", "PR-8844-review"),
                ("w1", "CBRD-28051"),
            ],
        )

    def test_dry_run_performs_zero_mutations_and_reports_plan(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "PR-8844"},
            {"workspace_id": "w2", "label": "herdr-commander"},
            {"workspace_id": "w3", "label": "CBRD-28051"},
        ]

        proc, server = self.run_cli(workspaces, ["--dry-run"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([method for method, _ in server.calls], ["session.snapshot"])
        self.assertEqual(
            [(ws["workspace_id"], ws["label"]) for ws in server.workspaces],
            [
                ("w1", "PR-8844"),
                ("w2", "herdr-commander"),
                ("w3", "CBRD-28051"),
            ],
        )
        self.assertIn("1. herdr-commander (w2)", proc.stdout)
        self.assertIn("2. PR-8844 (w1)", proc.stdout)
        self.assertIn("3. CBRD-28051 (w3)", proc.stdout)

    def test_already_sorted_is_idempotent(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "herdr-commander"},
            {"workspace_id": "w2", "label": "chezmoi"},
            {"workspace_id": "w3", "label": "CBRD-28051"},
            {"workspace_id": "w4", "label": "CBRD-28051-pr-8844"},
        ]

        proc, server = self.run_cli(workspaces, [])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([method for method, _ in server.calls], ["session.snapshot"])
        self.assertIn("Already sorted (4 workspaces)", proc.stdout)

    def test_json_quiet_and_socket_flag(self) -> None:
        workspaces = [
            {"workspace_id": "w1", "label": "CBRD-28051"},
            {"workspace_id": "w2", "label": "herdr-commander"},
        ]

        json_proc, _ = self.run_cli(workspaces, ["--json"], use_socket_flag=True)
        self.assertEqual(json_proc.returncode, 0, json_proc.stderr)
        payload = json.loads(json_proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["order"], "asc")
        self.assertEqual(
            [item["workspace_id"] for item in payload["final_order"]],
            ["w2", "w1"],
        )

        quiet_proc, quiet_server = self.run_cli(
            [
                {"workspace_id": "w1", "label": "PR-8844"},
                {"workspace_id": "w2", "label": "CBRD-28051"},
                {"workspace_id": "w3", "label": "herdr-commander"},
            ],
            ["--quiet"],
        )
        self.assertEqual(quiet_proc.returncode, 0, quiet_proc.stderr)
        self.assertEqual(quiet_proc.stdout, "")
        self.assertEqual(quiet_proc.stderr, "")
        self.assertEqual(
            [(ws["workspace_id"], ws["label"]) for ws in quiet_server.workspaces],
            [
                ("w3", "herdr-commander"),
                ("w1", "PR-8844"),
                ("w2", "CBRD-28051"),
            ],
        )

    def test_module_helper_sort_key_handles_none_like_empty(self) -> None:
        mod = load_module()
        self.assertEqual(
            mod.workspace_sort_key("", 3, descending=False),
            (1, 0, 0, ("",), 3),
        )
        self.assertEqual(
            mod.workspace_sort_key(" Review-PR-8844 ", 4, descending=True),
            (1, 0, 0, ("review-pr-", 8844, ""), 4),
        )
        self.assertEqual(
            mod.workspace_sort_key("CBRD-28051", 1, descending=False),
            (2, 28051, 0, "", 1),
        )
        self.assertEqual(
            mod.workspace_sort_key("CBRD-28051-PR-8844", 2, descending=False),
            (2, 28051, 1, "-pr-8844", 2),
        )


if __name__ == "__main__":
    unittest.main()
