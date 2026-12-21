"""Tests for hc-next-to-current and hc-sort-workspaces."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
HC_NEXT = REPO / "private_dot_local/bin/executable_hc-next-to-current"
HC_SORT = REPO / "private_dot_local/bin/executable_hc-sort-workspaces"


class FakeHcTestBase(unittest.TestCase):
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
    elif method == "terminal.run":
        seq = fixture.get("next_seq", 100)
        fixture["next_seq"] = seq + 1
        on = params.get("on")
        addr = f"{on}/t{seq}" if on else f"t{seq}"
        term = {
            "address": addr,
            "created_ms": 9000 + seq,
            "cwd": params.get("cwd", "/tmp"),
            "state": "live",
            "turn": 0,
            "parent": None,
            "labels": params.get("labels", {}),
        }
        fixture["terminals"].append(term)
        fixture.setdefault("run_calls", []).append(params)
        (state_dir / "fixture.json").write_text(json.dumps(fixture))
        resp = {"jsonrpc": "2.0", "id": rid, "result": term}
    elif method == "terminal.label":
        target = params["terminal"]
        for term in fixture["terminals"]:
            if term["address"] == target:
                term.setdefault("labels", {}).update(params["labels"])
                break
        fixture.setdefault("label_calls", []).append(params)
        (state_dir / "fixture.json").write_text(json.dumps(fixture))
        resp = {"jsonrpc": "2.0", "id": rid, "result": {"address": target}}
    elif method == "doc.get":
        key = f"{params.get('on', '')}:{params['name']}"
        doc = fixture.get("docs", {}).get(key) or fixture.get("docs", {}).get(params["name"], {"value": None, "version": 0})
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
        env = {k: v for k, v in os.environ.items() if k not in {"HC_SOCKET", "HC_TERMINAL_SOCKET", "HC_FOCUSED_TERMINAL", "HC_TERMINAL_ID"}}
        env["PATH"] = f"{self.bin}:{env['PATH']}"
        env["FAKE_STATE_DIR"] = str(self.state)
        if extra:
            env.update(extra)
        return env


class HcNextToCurrentTests(FakeHcTestBase):
    def test_tab_inserts_after_current_in_app_and_hc_tui_and_retries_cas(self) -> None:
        fixture = {
            "terminals": [
                {"address": "t1", "created_ms": 10, "cwd": "/repo/app", "state": "live", "labels": {}},
                {"address": "t2", "created_ms": 20, "cwd": "/repo/app", "foreground": {"cwd": "/repo/app/sub"}, "state": "live", "labels": {}},
                {"address": "t3", "created_ms": 30, "cwd": "/repo/app", "state": "live", "labels": {}},
            ],
            "docs": {
                "herdr-app": {
                    "version": 5,
                    "value": {
                        "extra_top": "keep",
                        "spaces": [
                            {
                                "id": "app-space",
                                "name": "",
                                "folder": "/repo/app",
                                "custom_meta": 42,
                                "tabs": [
                                    {"id": "tabA", "name": "A", "root": {"type": "block", "content": {"terminal": "t1"}}},
                                    {"id": "tabB", "name": "B", "root": {"type": "block", "content": {"terminal": "t2"}}},
                                    {"id": "tabC", "name": "C", "root": {"type": "block", "content": {"terminal": "t3"}}},
                                ],
                            }
                        ],
                    },
                },
                "hc-tui": {
                    "version": 2,
                    "value": {
                        "schema": 1,
                        "extra_tui": True,
                        "focus": "t2",
                        "order": {"0:/space:9:app-space": ["space:9:app-space/tab:4:tabA", "space:9:app-space/tab:4:tabB", "space:9:app-space/tab:4:tabC"]},
                        "tabs": {},
                        "active": {},
                    },
                },
            },
            "conflicts_left": {"herdr-app": 1, "hc-tui": 1},
        }
        self.install_fake_hc(fixture)
        res = subprocess.run(
            [str(HC_NEXT), "tab", "--terminal", "t2", "--json"],
            capture_output=True,
            text=True,
            env=self.env({"HC_TERMINAL_SOCKET": "/tmp/s.sock"}),
            timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["ok"])
        new_addr = payload["new_terminal"]
        new_tab_id = payload["new_tab_id"]

        after = json.loads((self.state / "fixture.json").read_text())
        app_doc = after["docs"]["herdr-app"]["value"]
        self.assertEqual(app_doc["extra_top"], "keep")
        sp = app_doc["spaces"][0]
        self.assertEqual(sp["custom_meta"], 42)
        self.assertEqual([tb["id"] for tb in sp["tabs"][:2]], ["tabA", "tabB"])
        self.assertEqual(sp["tabs"][3]["id"], "tabC")
        self.assertEqual(sp["tabs"][2]["root"]["children"][0]["content"]["terminal"], new_addr)

        tui_doc = after["docs"]["hc-tui"]["value"]
        self.assertTrue(tui_doc["extra_tui"])
        self.assertEqual(tui_doc["focus"], new_addr)
        self.assertEqual(tui_doc["active"]["0:/space:9:app-space"], f"0:/{new_tab_id}")
        order = tui_doc["order"]["0:/space:9:app-space"]
        self.assertEqual(
            order,
            [
                "space:9:app-space/tab:4:tabA",
                "space:9:app-space/tab:4:tabB",
                new_tab_id,
                "space:9:app-space/tab:4:tabC",
            ],
        )
        self.assertEqual(after["docs"]["hc-tui-focus"]["value"]["target"], {"terminal": new_addr})
        self.assertEqual(after["run_calls"][0]["cwd"], "/repo/app/sub")
        logs = [json.loads(line) for line in (self.state / "hc.log").read_text().splitlines()]
        self.assertTrue(all(line["hc_socket"] == "/tmp/s.sock" for line in logs))

    def test_tab_promotes_unlabeled_cwd_space_and_respects_no_focus(self) -> None:
        fixture = {
            "terminals": [
                {"address": "t1", "created_ms": 10, "cwd": "/tmp/plain", "state": "live", "labels": {}},
            ],
            "docs": {},
        }
        self.install_fake_hc(fixture)
        res = subprocess.run(
            [str(HC_NEXT), "tab", "--terminal", "t1", "--no-focus", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        after = json.loads((self.state / "fixture.json").read_text())
        self.assertEqual(len(after["label_calls"]), 1)
        self.assertIn("herdr.space", after["label_calls"][0]["labels"])
        self.assertIn("herdr.tab", after["label_calls"][0]["labels"])
        self.assertNotIn("hc-tui-focus", after["docs"])
        self.assertNotIn("focus", after["docs"]["hc-tui"]["value"])
        self.assertEqual(after["docs"]["hc-tui"]["value"]["active"], {})

    def test_tab_no_focus_preserves_existing_hc_tui_focus_and_active(self) -> None:
        fixture = {
            "terminals": [
                {"address": "t1", "created_ms": 10, "cwd": "/repo/app", "state": "live", "labels": {}},
            ],
            "docs": {
                "herdr-app": {
                    "version": 1,
                    "value": {
                        "spaces": [
                            {
                                "id": "app-space",
                                "name": "",
                                "folder": "/repo/app",
                                "tabs": [
                                    {"id": "tabA", "name": "A", "root": {"type": "block", "content": {"terminal": "t1"}}},
                                ],
                            }
                        ],
                    },
                },
                "hc-tui": {
                    "version": 2,
                    "value": {
                        "schema": 1,
                        "focus": "t1",
                        "order": {"0:/space:9:app-space": ["space:9:app-space/tab:4:tabA"]},
                        "tabs": {},
                        "active": {"0:/space:9:app-space": "0:/space:9:app-space/tab:4:tabA"},
                    },
                },
            },
        }
        self.install_fake_hc(fixture)
        res = subprocess.run(
            [str(HC_NEXT), "tab", "--terminal", "t1", "--no-focus", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        new_tab_id = payload["new_tab_id"]
        after = json.loads((self.state / "fixture.json").read_text())
        self.assertNotIn("hc-tui-focus", after["docs"])
        tui_doc = after["docs"]["hc-tui"]["value"]
        self.assertEqual(tui_doc["focus"], "t1")
        self.assertEqual(tui_doc["active"]["0:/space:9:app-space"], "0:/space:9:app-space/tab:4:tabA")
        self.assertEqual(
            tui_doc["order"]["0:/space:9:app-space"],
            ["space:9:app-space/tab:4:tabA", new_tab_id],
        )
        self.assertIn(f"0:/{new_tab_id}", tui_doc["tabs"])

    def test_workspace_inserts_below_current_including_fallback_materialization(self) -> None:
        fixture = {
            "terminals": [
                {"address": "t1", "created_ms": 10, "cwd": "/repo/s1", "state": "live", "labels": {}},
                {"address": "t2", "created_ms": 20, "cwd": "/repo/s2", "state": "live", "labels": {"herdr.space": "s2", "herdr.tab": "main"}},
                {"address": "t3", "created_ms": 30, "cwd": "/repo/s3", "state": "live", "labels": {}},
            ],
            "docs": {
                "herdr-app": {
                    "version": 1,
                    "value": {
                        "spaces": [
                            {"id": "s1", "name": "", "folder": "/repo/s1", "tabs": [{"id": "t", "name": "", "root": {"type": "block", "content": {"terminal": "t1"}}}]},
                        ]
                    },
                }
            },
            "conflicts_left": {"herdr-app": 1},
        }
        self.install_fake_hc(fixture)
        res = subprocess.run(
            [str(HC_NEXT), "workspace", "--terminal", "t2", "--label", "new-ws", "--json"],
            capture_output=True,
            text=True,
            env=self.env(),
            timeout=5,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        after = json.loads((self.state / "fixture.json").read_text())
        ids = [sp["id"] for sp in after["docs"]["herdr-app"]["value"]["spaces"]]
        self.assertEqual(ids, ["s1", "s2", "new-ws"])
        self.assertEqual(after["docs"]["hc-tui-focus"]["value"]["target"], {"terminal": json.loads(res.stdout)["new_terminal"]})


class HcSortWorkspacesTests(FakeHcTestBase):
    def test_sort_order_materialization_dry_run_and_desc(self) -> None:
        fixture = {
            "terminals": [
                {"address": "t1", "created_ms": 10, "cwd": "/w/cbrd200", "state": "live", "labels": {}},
                {"address": "t2", "created_ms": 20, "cwd": "/w/app-10", "state": "live", "labels": {}},
                {"address": "t3", "created_ms": 30, "cwd": "/w/hc-commander", "state": "live", "labels": {}},
                {"address": "t4", "created_ms": 40, "cwd": "/w/cbrd100fix", "state": "live", "labels": {}},
                {"address": "t5", "created_ms": 50, "cwd": "/w/app-2", "state": "live", "labels": {"herdr.space": "app-2", "herdr.tab": "main"}},
                {"address": "t6", "created_ms": 60, "cwd": "/w/cbrd100", "state": "live", "labels": {"herdr.space": "CBRD-100", "herdr.tab": "main"}},
            ],
            "docs": {
                "herdr-app": {
                    "version": 3,
                    "value": {
                        "extra_root": "preserve",
                        "spaces": [
                            {"id": "CBRD-200", "name": "", "folder": "/w/CBRD-200", "keep_field": 1, "tabs": [{"id": "lead", "name": "", "root": {"type": "block", "content": {"terminal": "t1"}}}]},
                            {"id": "app-10", "name": "", "folder": "/w/app-10", "tabs": [{"id": "lead", "name": "", "root": {"type": "block", "content": {"terminal": "t2"}}}]},
                            {"id": "hc-commander", "name": "", "folder": "/w/hc-commander", "tabs": [{"id": "lead", "name": "", "root": {"type": "block", "content": {"terminal": "t3"}}}]},
                            {"id": "CBRD-100-fix", "name": "", "folder": "/w/CBRD-100-fix", "tabs": [{"id": "lead", "name": "", "root": {"type": "block", "content": {"terminal": "t4"}}}]},
                        ],
                    },
                }
            },
            "conflicts_left": {"herdr-app": 1},
        }
        self.install_fake_hc(fixture)

        # Dry run must not mutate herdr-app
        dry = subprocess.run([str(HC_SORT), "--dry-run", "--json"], capture_output=True, text=True, env=self.env(), timeout=5)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        dry_data = json.loads(dry.stdout)
        self.assertEqual(
            [w["label"] for w in dry_data["final_order"]],
            ["hc-commander", "app-2", "app-10", "CBRD-100", "CBRD-100-fix", "CBRD-200"],
        )
        after_dry = json.loads((self.state / "fixture.json").read_text())
        self.assertEqual(after_dry.get("doc_sets", []), [])

        # Real sort with CAS retry
        real = subprocess.run([str(HC_SORT), "--json"], capture_output=True, text=True, env=self.env(), timeout=5)
        self.assertEqual(real.returncode, 0, real.stderr)
        after_real = json.loads((self.state / "fixture.json").read_text())
        app_val = after_real["docs"]["herdr-app"]["value"]
        self.assertEqual(app_val["extra_root"], "preserve")
        self.assertEqual([s["id"] for s in app_val["spaces"]], ["hc-commander", "app-2", "app-10", "CBRD-100", "CBRD-100-fix", "CBRD-200"])
        self.assertEqual(app_val["spaces"][-1]["keep_field"], 1)

        # Second run is a no-op (no doc.set)
        set_count = len(after_real["doc_sets"])
        noop = subprocess.run([str(HC_SORT), "--json"], capture_output=True, text=True, env=self.env(), timeout=5)
        self.assertEqual(noop.returncode, 0, noop.stderr)
        self.assertEqual(json.loads(noop.stdout)["moves"], [])
        self.assertEqual(len(json.loads((self.state / "fixture.json").read_text())["doc_sets"]), set_count)

        # --desc reverses CBRD numbers only
        desc = subprocess.run([str(HC_SORT), "--desc", "--json"], capture_output=True, text=True, env=self.env(), timeout=5)
        self.assertEqual(desc.returncode, 0, desc.stderr)
        self.assertEqual(
            [w["label"] for w in json.loads(desc.stdout)["final_order"]],
            ["hc-commander", "app-2", "app-10", "CBRD-200", "CBRD-100", "CBRD-100-fix"],
        )

    def test_sort_prefers_live_where_and_foreground_cwd_over_stale_metadata(self) -> None:
        fixture = {
            "terminals": [
                {
                    "address": "t1",
                    "created_ms": 10,
                    "cwd": "/w/CBRD-27791-pr-8848",
                    "foreground": {"cwd": "/home/u/.local/share/chezmoi"},
                    "state": "live",
                    "labels": {"where": "chezmoi / 1"},
                },
                {
                    "address": "t2",
                    "created_ms": 20,
                    "cwd": "/w/chezmoi",
                    "foreground": {"cwd": "/w/omp-start"},
                    "state": "live",
                    "labels": {"where": "omp-start / 1"},
                },
                {
                    "address": "t3",
                    "created_ms": 25,
                    "cwd": "/w/omp-start",
                    "foreground": {"cwd": "/w/ay-speedup"},
                    "state": "live",
                    "labels": {"where": "omp-start / 2"},
                },
                {
                    "address": "t4",
                    "created_ms": 30,
                    "cwd": "/w/omp-start",
                    "foreground": {"cwd": "/w/hcc-mobile"},
                    "state": "live",
                    "labels": {"where": "hcc-mobile / 1"},
                },
                {
                    "address": "t5",
                    "created_ms": 40,
                    "cwd": "/w/CBRD-100",
                    "foreground": {"cwd": "/w/CBRD-100"},
                    "state": "live",
                    "labels": {"hcc.managed": "1", "where": "CBRD-100 / 1"},
                },
            ],
            "docs": {
                "herdr-app": {
                    "version": 1,
                    "value": {
                        "spaces": [
                            {
                                "id": "CBRD-100",
                                "name": "",
                                "folder": "/w/CBRD-100",
                                "tabs": [{"id": "lead", "name": "", "root": {"type": "block", "content": {"terminal": "t5"}}}],
                            },
                            {
                                "id": "3030b2c5dd62c0cbdc806c61c52e83a9",
                                "name": "",
                                "folder": "/w/CBRD-27791-pr-8848",
                                "tabs": [{"id": "tab1", "name": "", "root": {"type": "block", "content": {"terminal": "t1"}}}],
                            },
                            {
                                "id": "c1c0ad932ddf4b97a98fef67695c984c",
                                "name": "",
                                "folder": "/w/omp-start",
                                "tabs": [{"id": "tab2", "name": "", "root": {"type": "block", "content": {"terminal": "t4"}}}],
                            },
                            {
                                "id": "3dc4be0704303b6df3d3cbb944d4a50b",
                                "name": "old-name",
                                "folder": "/w/chezmoi",
                                "tabs": [
                                    {"id": "tab3", "name": "", "root": {"type": "block", "content": {"terminal": "t2"}}},
                                    {"id": "tab4", "name": "", "root": {"type": "block", "content": {"terminal": "t3"}}},
                                ],
                            },
                        ]
                    },
                }
            },
        }
        self.install_fake_hc(fixture)

        dry = subprocess.run([str(HC_SORT), "--dry-run", "--json"], capture_output=True, text=True, env=self.env(), timeout=5)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        data = json.loads(dry.stdout)
        self.assertEqual(
            [w["label"] for w in data["final_order"]],
            ["chezmoi", "hcc-mobile", "omp-start", "CBRD-100"],
        )

    def test_sort_foreground_cwd_fallback_without_where_and_preserves_explicit_name(self) -> None:
        fixture = {
            "terminals": [
                {
                    "address": "t1",
                    "created_ms": 10,
                    "cwd": "/w/CBRD-27791-pr-8848",
                    "foreground": {"cwd": "/w/ignored-finished"},
                    "state": "finished",
                    "labels": {},
                },
                {
                    "address": "t2",
                    "created_ms": 15,
                    "cwd": "/w/CBRD-27791-pr-8848",
                    "foreground": {"cwd": "/w/ignored-closed"},
                    "state": "live",
                    "labels": {},
                },
                {
                    "address": "t3",
                    "created_ms": 20,
                    "cwd": "/w/CBRD-27791-pr-8848",
                    "foreground": {"cwd": "/home/u/.local/share/chezmoi"},
                    "state": "live",
                    "labels": {},
                },
                {
                    "address": "t4",
                    "created_ms": 30,
                    "cwd": "/w/other",
                    "foreground": {"cwd": "/w/other"},
                    "state": "live",
                    "labels": {},
                },
                {
                    "address": "t5",
                    "created_ms": 40,
                    "cwd": "/w/CBRD-200",
                    "foreground": {"cwd": "/w/CBRD-200"},
                    "state": "live",
                    "labels": {},
                },
            ],
            "docs": {
                "hc-tui": {
                    "version": 1,
                    "value": {
                        "closed": {"t2": {"created_ms": 15}},
                    },
                },
                "herdr-app": {
                    "version": 1,
                    "value": {
                        "spaces": [
                            {
                                "id": "CBRD-200",
                                "name": "",
                                "folder": "/w/CBRD-200",
                                "tabs": [{"id": "lead", "name": "", "root": {"type": "block", "content": {"terminal": "t5"}}}],
                            },
                            {
                                "id": "named-ws",
                                "name": "custom-ws",
                                "folder": "/w/old-folder",
                                "tabs": [{"id": "lead", "name": "", "root": {"type": "block", "content": {"terminal": "t4"}}}],
                            },
                            {
                                "id": "opaque-space",
                                "name": "",
                                "folder": "/w/CBRD-27791-pr-8848",
                                "tabs": [
                                    {"id": "tab1", "name": "", "root": {"type": "block", "content": {"terminal": "t1"}}},
                                    {"id": "tab2", "name": "", "root": {"type": "block", "content": {"terminal": "t2"}}},
                                    {"id": "tab3", "name": "", "root": {"type": "block", "content": {"terminal": "t3"}}},
                                ],
                            },
                        ]
                    },
                },
            },
        }
        self.install_fake_hc(fixture)

        dry = subprocess.run([str(HC_SORT), "--dry-run", "--json"], capture_output=True, text=True, env=self.env(), timeout=5)
        self.assertEqual(dry.returncode, 0, dry.stderr)
        data = json.loads(dry.stdout)
        self.assertEqual(
            [w["label"] for w in data["final_order"]],
            ["chezmoi", "custom-ws", "CBRD-200"],
        )


if __name__ == "__main__":
    unittest.main()
