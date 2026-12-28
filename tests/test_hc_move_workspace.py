"""Tests for hc-move-workspace."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
HC_MOVE = REPO / "private_dot_local/bin/executable_hc-move-workspace"


class FakeHcMoveTestBase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.state = self.root / "state"
        self.state.mkdir()

    def install_fake_hc(self, fixture: dict) -> None:
        (self.state / "fixture.json").write_text(json.dumps(fixture), encoding="utf-8")
        hc = self.bin / "hc"
        hc.write_text(
            """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

state_dir = Path(os.environ["FAKE_STATE_DIR"])
fixture = json.loads((state_dir / "fixture.json").read_text())
with (state_dir / "hc.log").open("a") as log:
    log.write(json.dumps({"argv": sys.argv[1:], "hc_socket": os.environ.get("HC_SOCKET", "")}) + "\\n")

if sys.argv[1:] != ["connect"]:
    sys.exit(2)

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    rid = req["id"]
    method = req["method"]
    params = req.get("params", {})
    if method == "terminal.list":
        resp = {"jsonrpc": "2.0", "id": rid, "result": {"terminals": fixture["terminals"]}}
    elif method == "doc.get":
        name = params["name"]
        on = params.get("on", "")
        key = f"{on}:{name}" if on else name
        doc = fixture.get("docs", {}).get(key) or fixture.get("docs", {}).get(name, {"value": None, "version": 0})
        fixture.setdefault("doc_gets", []).append({"name": name, "on": on})
        (state_dir / "fixture.json").write_text(json.dumps(fixture))
        resp = {"jsonrpc": "2.0", "id": rid, "result": doc}
    elif method == "doc.set":
        name = params["name"]
        on = params.get("on", "")
        key = f"{on}:{name}" if on and f"{on}:{name}" in fixture.get("docs", {}) else name
        docs = fixture.setdefault("docs", {})
        cur = docs.get(key, {"value": None, "version": 0})
        conflicts = fixture.get("conflicts_left", {}).get(name, 0)
        if conflicts > 0:
            fixture["conflicts_left"][name] = conflicts - 1
            (state_dir / "fixture.json").write_text(json.dumps(fixture))
            resp = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32000, "message": "conflict", "data": {"kind": "conflict"}}}
        elif params["version"] != cur["version"]:
            resp = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32000, "message": "conflict", "data": {"kind": "conflict"}}}
        else:
            new_ver = cur["version"] + 1
            docs[key] = {"value": params["value"], "version": new_ver}
            fixture.setdefault("doc_sets", []).append({"name": name, "on": on, "version": new_ver})
            (state_dir / "fixture.json").write_text(json.dumps(fixture))
            resp = {"jsonrpc": "2.0", "id": rid, "result": {"version": new_ver}}
    else:
        resp = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "unknown"}}
    print(json.dumps(resp), flush=True)
""",
            encoding="utf-8",
        )
        hc.chmod(0o755)

    def env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in {"HC_SOCKET", "HC_TERMINAL_SOCKET", "HC_FOCUSED_TERMINAL", "HC_TERMINAL_ID"}
        }
        env["PATH"] = f"{self.bin}:{env['PATH']}"
        env["FAKE_STATE_DIR"] = str(self.state)
        if extra:
            env.update(extra)
        return env


class HcMoveWorkspaceTests(FakeHcMoveTestBase):
    def base_fixture(self) -> dict:
        return {
            "terminals": [
                {"address": "t1", "created_ms": 10, "cwd": "/repo/w1", "state": "live", "labels": {}},
                {"address": "t2", "created_ms": 20, "cwd": "/repo/w2", "state": "live", "labels": {}},
                {"address": "t3", "created_ms": 30, "cwd": "/repo/w3", "state": "live", "labels": {}},
            ],
            "docs": {
                "herdr-app": {
                    "version": 4,
                    "value": {
                        "extra_root": "preserve",
                        "spaces": [
                            {"id": "w1", "name": "", "folder": "/repo/w1", "keep": 1, "tabs": [{"id": "a", "name": "", "root": {"type": "block", "content": {"terminal": "t1"}}}]},
                            {"id": "w2", "name": "two", "folder": "/repo/w2", "keep": 2, "tabs": [{"id": "b", "name": "", "root": {"type": "block", "content": {"terminal": "t2"}}}]},
                            {"id": "w3", "name": "", "folder": "/repo/w3", "keep": 3, "tabs": [{"id": "c", "name": "", "root": {"type": "block", "content": {"terminal": "t3"}}}]},
                        ],
                    },
                },
                "hc-tui-focus": {
                    "version": 1,
                    "value": {"schema": 1, "id": "orig", "target": {"terminal": "t2"}},
                },
            },
        }

    def test_move_up_preserves_metadata_retries_cas_and_propagates_socket(self) -> None:
        fixture = self.base_fixture()
        fixture["conflicts_left"] = {"herdr-app": 1}
        self.install_fake_hc(fixture)

        res = subprocess.run(
            [str(HC_MOVE), "up", "--json"],
            capture_output=True,
            text=True,
            env=self.env({"HC_TERMINAL_SOCKET": "/tmp/move.sock", "HC_FOCUSED_TERMINAL": "t2"}),
            timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["moved"])
        self.assertEqual(payload["from_index"], 1)
        self.assertEqual(payload["to_index"], 0)
        self.assertEqual([w["workspace_id"] for w in payload["final_order"]], ["w2", "w1", "w3"])

        after = json.loads((self.state / "fixture.json").read_text())
        app_val = after["docs"]["herdr-app"]["value"]
        self.assertEqual(app_val["extra_root"], "preserve")
        self.assertEqual([s["id"] for s in app_val["spaces"]], ["w2", "w1", "w3"])
        self.assertEqual(app_val["spaces"][0]["keep"], 2)
        self.assertEqual(after["docs"]["hc-tui-focus"]["value"]["id"], "orig")

        logs = [json.loads(line) for line in (self.state / "hc.log").read_text().splitlines()]
        self.assertTrue(all(line["hc_socket"] == "/tmp/move.sock" for line in logs))

    def test_move_down_one_position(self) -> None:
        self.install_fake_hc(self.base_fixture())
        res = subprocess.run(
            [str(HC_MOVE), "down", "--terminal", "t2", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["moved"])
        self.assertEqual(payload["from_index"], 1)
        self.assertEqual(payload["to_index"], 2)
        self.assertEqual([w["workspace_id"] for w in payload["final_order"]], ["w1", "w3", "w2"])

        after = json.loads((self.state / "fixture.json").read_text())
        self.assertEqual([s["id"] for s in after["docs"]["herdr-app"]["value"]["spaces"]], ["w1", "w3", "w2"])

    def test_boundary_noops_do_not_call_doc_set(self) -> None:
        self.install_fake_hc(self.base_fixture())
        up_res = subprocess.run(
            [str(HC_MOVE), "up", "--terminal", "t1", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        down_res = subprocess.run(
            [str(HC_MOVE), "down", "--terminal", "t3", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(up_res.returncode, 0, up_res.stderr)
        self.assertEqual(down_res.returncode, 0, down_res.stderr)
        self.assertFalse(json.loads(up_res.stdout)["moved"])
        self.assertFalse(json.loads(down_res.stdout)["moved"])

        after = json.loads((self.state / "fixture.json").read_text())
        self.assertEqual(after.get("doc_sets", []), [])
        self.assertEqual([s["id"] for s in after["docs"]["herdr-app"]["value"]["spaces"]], ["w1", "w2", "w3"])

    def test_skips_stale_invisible_spaces_in_both_directions(self) -> None:
        fixture = {
            "terminals": [
                {"address": "t1", "created_ms": 10, "cwd": "/repo/w1", "state": "live", "labels": {}},
                {"address": "t_finished", "created_ms": 15, "cwd": "/repo/dead1", "state": "finished", "labels": {}},
                {"address": "t_closed", "created_ms": 16, "cwd": "/repo/dead2", "state": "live", "labels": {}},
                {"address": "t2", "created_ms": 20, "cwd": "/repo/w2", "state": "live", "labels": {}},
            ],
            "docs": {
                "hc-tui": {
                    "version": 1,
                    "value": {"closed": {"t_closed": {"created_ms": 16}}},
                },
                "herdr-app": {
                    "version": 1,
                    "value": {
                        "spaces": [
                            {"id": "w1", "name": "", "folder": "/repo/w1", "tabs": [{"id": "a", "name": "", "root": {"type": "block", "content": {"terminal": "t1"}}}]},
                            {"id": "stale1", "name": "", "folder": "/repo/dead1", "tabs": [{"id": "d1", "name": "", "root": {"type": "block", "content": {"terminal": "t_finished"}}}]},
                            {"id": "stale2", "name": "", "folder": "/repo/dead2", "tabs": [{"id": "d2", "name": "", "root": {"type": "block", "content": {"terminal": "t_closed"}}}]},
                            {"id": "w2", "name": "", "folder": "/repo/w2", "tabs": [{"id": "b", "name": "", "root": {"type": "block", "content": {"terminal": "t2"}}}]},
                        ]
                    },
                },
            },
        }
        self.install_fake_hc(fixture)

        up_res = subprocess.run(
            [str(HC_MOVE), "up", "--terminal", "t2", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(up_res.returncode, 0, up_res.stderr)
        after_up = json.loads((self.state / "fixture.json").read_text())
        self.assertEqual(
            [s["id"] for s in after_up["docs"]["herdr-app"]["value"]["spaces"]],
            ["w2", "w1", "stale1", "stale2"],
        )

        # Move w1 (now at visible index 1) up past w2 (visible index 0), and then move w1 down past w2 again
        # First re-seed with stale entries in between and move w1 down past stale1, stale2, and w2 in one step.
        self.install_fake_hc(fixture)
        down_res = subprocess.run(
            [str(HC_MOVE), "down", "--terminal", "t1", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(down_res.returncode, 0, down_res.stderr)
        after_down = json.loads((self.state / "fixture.json").read_text())
        self.assertEqual(
            [s["id"] for s in after_down["docs"]["herdr-app"]["value"]["spaces"]],
            ["stale1", "stale2", "w2", "w1"],
        )

    def test_materializes_fallback_spaces_and_moves(self) -> None:
        fixture = {
            "terminals": [
                {"address": "t1", "created_ms": 10, "cwd": "/repo/app1", "state": "live", "labels": {}},
                {"address": "t2", "created_ms": 20, "cwd": "/repo/fb-cwd", "state": "live", "labels": {}},
                {"address": "t3", "created_ms": 30, "cwd": "/repo/fb-labeled", "state": "live", "labels": {"herdr.space": "custom-fb", "herdr.tab": "main"}},
            ],
            "docs": {
                "herdr-app": {
                    "version": 1,
                    "value": {
                        "spaces": [
                            {"id": "app1", "name": "", "folder": "/repo/app1", "tabs": [{"id": "t", "name": "", "root": {"type": "block", "content": {"terminal": "t1"}}}]},
                        ]
                    },
                }
            },
        }
        self.install_fake_hc(fixture)

        res = subprocess.run(
            [str(HC_MOVE), "up", "--terminal", "t3", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["moved"])
        self.assertEqual([w["label"] for w in payload["final_order"]], ["app1", "custom-fb", "fb-cwd"])

        after = json.loads((self.state / "fixture.json").read_text())
        spaces = after["docs"]["herdr-app"]["value"]["spaces"]
        self.assertEqual(len(spaces), 3)
        self.assertEqual(spaces[0]["id"], "app1")
        self.assertEqual(spaces[1]["id"], "custom-fb")
        self.assertEqual(spaces[2]["folder"], "/repo/fb-cwd")

    def test_remote_terminal_targets_remote_herdr_app_and_local_hc_tui(self) -> None:
        fixture = {
            "terminals": [
                {"address": "box/t1", "created_ms": 10, "cwd": "/srv/a", "state": "live", "labels": {}},
                {"address": "box/t2", "created_ms": 20, "cwd": "/srv/b", "state": "live", "labels": {}},
            ],
            "docs": {
                "box:herdr-app": {
                    "version": 2,
                    "value": {
                        "spaces": [
                            {"id": "sa", "name": "", "folder": "/srv/a", "tabs": [{"id": "t", "name": "", "root": {"type": "block", "content": {"terminal": "t1"}}}]},
                            {"id": "sb", "name": "", "folder": "/srv/b", "tabs": [{"id": "t", "name": "", "root": {"type": "block", "content": {"terminal": "t2"}}}]},
                        ]
                    },
                },
                "hc-tui": {"version": 1, "value": {}},
            },
        }
        self.install_fake_hc(fixture)

        res = subprocess.run(
            [str(HC_MOVE), "up", "--terminal", "box/t2", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        after = json.loads((self.state / "fixture.json").read_text())
        self.assertEqual(after["doc_sets"], [{"name": "herdr-app", "on": "box", "version": 3}])
        self.assertEqual(
            [s["id"] for s in after["docs"]["box:herdr-app"]["value"]["spaces"]],
            ["sb", "sa"],
        )
        self.assertIn({"name": "hc-tui", "on": ""}, after["doc_gets"])
        self.assertIn({"name": "herdr-app", "on": "box"}, after["doc_gets"])

    def test_dry_run_and_error_cases(self) -> None:
        self.install_fake_hc(self.base_fixture())
        dry = subprocess.run(
            [str(HC_MOVE), "up", "--terminal", "t2", "--dry-run", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        dry_data = json.loads(dry.stdout)
        self.assertTrue(dry_data["dry_run"])
        self.assertTrue(dry_data["moved"])
        self.assertEqual([w["workspace_id"] for w in dry_data["final_order"]], ["w2", "w1", "w3"])
        after_dry = json.loads((self.state / "fixture.json").read_text())
        self.assertEqual(after_dry.get("doc_sets", []), [])

        missing_env = subprocess.run(
            [str(HC_MOVE), "up"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(missing_env.returncode, 1)
        self.assertIn("no target terminal", missing_env.stderr)

        not_found = subprocess.run(
            [str(HC_MOVE), "up", "--terminal", "t999", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(not_found.returncode, 1)
        err_json = json.loads(not_found.stdout)
        self.assertFalse(err_json["ok"])
        self.assertIn("t999", err_json["error"])


if __name__ == "__main__":
    unittest.main()
