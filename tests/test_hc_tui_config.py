"""Tests for hc-tui config, helper scripts, and shell wrappers."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import unittest


REPO = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO / "private_dot_config/hc-tui/config.toml"
EDIT_SCROLLBACK = REPO / "private_dot_local/bin/executable_hc-edit-scrollback"
HC_LOCATION = REPO / "private_dot_local/bin/executable_hc-location"
HC_ATTENTION = REPO / "private_dot_local/bin/executable_hc-attention"
PRODUCTIVITY_SH = REPO / "private_dot_config/my-scripts/shell/productivity.sh"
ALIAS_NU = REPO / "private_dot_config/nushell/alias.nu"


class ConfigTests(unittest.TestCase):
    def test_toml_keys_and_command_constraints(self) -> None:
        config = tomllib.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        keys = config["keys"]

        self.assertEqual(keys["prefix"], "ctrl+a")
        self.assertEqual(keys["workspace_picker"], "alt+w")
        self.assertEqual(keys["settings"], "prefix+shift+s")
        self.assertEqual(keys["goto"], ["alt+g", "prefix+g", "prefix+j"])
        self.assertEqual(keys["previous_workspace"], ["alt+p", "alt+up"])
        self.assertEqual(keys["next_workspace"], ["alt+n", "alt+down"])
        self.assertEqual(keys["new_workspace"], [])
        self.assertEqual(keys["rename_workspace"], "alt+shift+w")
        self.assertEqual(keys["close_workspace"], "prefix+shift+d")
        self.assertEqual(keys["switch_workspace"], ["alt+1..9", "prefix+shift+1..9"])

        self.assertEqual(keys["new_tab"], [])
        self.assertEqual(keys["rename_tab"], "alt+shift+t")
        self.assertEqual(keys["close_tab"], "prefix+shift+x")
        self.assertEqual(keys["previous_tab"], ["alt+h", "alt+left"])
        self.assertEqual(keys["next_tab"], ["alt+i", "alt+right"])
        self.assertEqual(keys["move_tab_previous"], "alt+shift+h")
        self.assertEqual(keys["move_tab_next"], "alt+shift+i")
        self.assertEqual(keys["switch_tab"], "alt+shift+1..9")

        self.assertEqual(keys["edit_scrollback"], [])
        self.assertEqual(keys["copy_mode"], "alt+s")
        self.assertEqual(keys["focus_pane_down"], "alt+j")
        self.assertEqual(keys["focus_pane_up"], "alt+k")
        self.assertEqual(keys["focus_pane_right"], "alt+l")
        self.assertEqual(keys["last_pane"], "prefix+shift+j")
        self.assertEqual(keys["close_pane"], "prefix+x")
        self.assertEqual(keys["split_vertical"], "alt+v")
        self.assertEqual(keys["split_horizontal"], "prefix+minus")
        self.assertEqual(keys["zoom"], "alt+f")

        seen: dict[str, str] = {}
        for field, value in keys.items():
            if field in {"prefix", "command"}:
                continue
            combos = [value] if isinstance(value, str) else list(value)
            for combo in combos:
                self.assertNotIn(combo, seen, f"duplicate combo {combo} in {field} vs {seen.get(combo)}")
                seen[combo] = f"keys.{field}"

        commands = keys["command"]
        self.assertEqual(len(commands), 9)
        for index, entry in enumerate(commands):
            self.assertEqual(entry.get("machine"), "local", f"command[{index}] must set machine=local")
            if entry.get("type") == "shell" and any(
                helper in entry["command"]
                for helper in ("hc-attention", "hc-next-to-current", "hc-move-workspace")
            ):
                self.assertIn("HC_FOCUSED_", entry["command"], f"command[{index}] shell must reference HC_FOCUSED_")
            if entry.get("type") == "popup":
                self.assertIs(entry.get("persistent"), False, f"command[{index}] popup must set persistent=false")

            raw_key = entry["key"]
            combos = [raw_key] if isinstance(raw_key, str) else list(raw_key)
            for combo in combos:
                self.assertNotIn(combo, seen, f"duplicate combo {combo} in command[{index}] vs {seen.get(combo)}")
                seen[combo] = f"keys.command[{index}]"

        move_commands = [entry for entry in commands if "hc-move-workspace" in entry["command"]]
        self.assertEqual(len(move_commands), 2)
        self.assertEqual(move_commands[0]["key"], ["alt+comma", "alt+shift+p", "alt+shift+up"])
        self.assertEqual(move_commands[0]["type"], "shell")
        self.assertEqual(move_commands[0]["machine"], "local")
        self.assertIn(" up ", move_commands[0]["command"])
        self.assertEqual(move_commands[1]["key"], ["alt+.", "alt+shift+n", "alt+shift+down"])
        self.assertEqual(move_commands[1]["type"], "shell")
        self.assertEqual(move_commands[1]["machine"], "local")
        self.assertIn(" down ", move_commands[1]["command"])


class HelperTestBase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.state = self.root / "state"
        self.state.mkdir()

    def write_exec(self, path: Path, content: str) -> Path:
        path.write_text(content, encoding="utf-8")
        path.chmod(0o755)
        return path

    def base_env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if k not in {"HC_SOCKET", "HC_TERMINAL_SOCKET", "HC_FOCUSED_TERMINAL", "HC_TERMINAL_ID", "HC_FOCUSED_MACHINE", "HC_FOCUSED_SPACE", "HC_FOCUSED_TAB"}}
        env["PATH"] = f"{self.bin}:{env['PATH']}"
        env["FAKE_STATE_DIR"] = str(self.state)
        if extra:
            env.update(extra)
        return env


class HcAttentionTests(HelperTestBase):
    def install_fake_hc(self, fixture: dict) -> Path:
        fixture_path = self.state / "fixture.json"
        fixture_path.write_text(json.dumps(fixture), encoding="utf-8")
        return self.write_exec(
            self.bin / "hc",
            f"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

state_dir = Path(os.environ["FAKE_STATE_DIR"])
fixture = json.loads((state_dir / "fixture.json").read_text())
log_path = state_dir / "hc.log"
with log_path.open("a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "hc_socket": os.environ.get("HC_SOCKET", "")}}) + "\\n")

args = sys.argv[1:]
if args == ["connect"]:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        rid = req["id"]
        method = req["method"]
        params = req.get("params", {{}})
        if method == "terminal.list":
            resp = {{"jsonrpc": "2.0", "id": rid, "result": {{"terminals": fixture["terminals"]}}}}
        elif method == "doc.get":
            name = params["name"]
            doc = fixture.get("docs", {{}}).get(name, {{"value": None, "version": 0}})
            resp = {{"jsonrpc": "2.0", "id": rid, "result": doc}}
        elif method == "doc.set":
            name = params["name"]
            docs = fixture.setdefault("docs", {{}})
            cur = docs.get(name, {{"value": None, "version": 0}})
            conflicts = fixture.get("conflicts_left", 0)
            if conflicts > 0:
                fixture["conflicts_left"] = conflicts - 1
                (state_dir / "fixture.json").write_text(json.dumps(fixture))
                resp = {{"jsonrpc": "2.0", "id": rid, "error": {{"code": -32000, "message": "conflict", "data": {{"kind": "conflict"}}}}}}
            elif params["version"] != cur["version"]:
                resp = {{"jsonrpc": "2.0", "id": rid, "error": {{"code": -32000, "message": "conflict", "data": {{"kind": "conflict"}}}}}}
            else:
                new_ver = cur["version"] + 1
                docs[name] = {{"value": params["value"], "version": new_ver}}
                (state_dir / "fixture.json").write_text(json.dumps(fixture))
                resp = {{"jsonrpc": "2.0", "id": rid, "result": {{"version": new_ver}}}}
        else:
            resp = {{"jsonrpc": "2.0", "id": rid, "error": {{"code": -32601, "message": "unknown"}}}}
        print(json.dumps(resp), flush=True)
elif args[:2] == ["read", "--lines"]:
    addr = args[3]
    sys.stdout.write(fixture.get("screens", {{}}).get(addr, ""))
else:
    sys.stderr.write(f"unexpected hc args: {{args}}\\n")
    sys.exit(2)
""",
        )

    def test_next_previous_list_priority_worker_skip_and_cas_retry(self) -> None:
        busy_claude = "\n".join(
            [
                "──────────",
                "❯ working",
                "──────────",
                "⏵⏵ bypass permissions · 1 shell",
            ]
        )
        idle_claude = "\n".join(
            [
                "──────────",
                "❯ ",
                "──────────",
                "⏵⏵ bypass permissions on",
            ]
        )
        fixture = {
            "terminals": [
                {
                    "address": "t1",
                    "created_ms": 100,
                    "cwd": "/tmp/ws1",
                    "state": "live",
                    "turn": 0,
                    "parent": None,
                    "labels": {"herdr.space": "ws1", "herdr.tab": "main", "herdr.seen": "0"},
                    "status": {"app": "claude-code", "state": "working"},
                },
                {
                    "address": "t2",
                    "created_ms": 150,
                    "cwd": "/tmp/ws1",
                    "state": "live",
                    "turn": 1,
                    "parent": "t1",
                    "labels": {},
                    "status": {"app": "claude-code", "state": "blocked"},
                },
                {
                    "address": "t3",
                    "created_ms": 200,
                    "cwd": "/tmp/ws2",
                    "state": "live",
                    "turn": 0,
                    "parent": None,
                    "labels": {"herdr.space": "ws2", "herdr.tab": "main", "herdr.seen": "0"},
                    "status": {"app": "claude-code", "state": "idle"},
                },
                {
                    "address": "t4",
                    "created_ms": 300,
                    "cwd": "/tmp/ws3",
                    "state": "live",
                    "turn": 2,
                    "parent": None,
                    "labels": {"herdr.space": "ws3", "herdr.tab": "main", "herdr.seen": "1"},
                    "status": {"app": "claude-code", "state": "idle"},
                },
                {
                    "address": "t5",
                    "created_ms": 310,
                    "cwd": "/tmp/ws3",
                    "state": "live",
                    "turn": 0,
                    "parent": None,
                    "labels": {"herdr.space": "ws3", "herdr.tab": "main", "herdr.seen": "0"},
                    "status": {"app": "antigravity", "state": "blocked"},
                },
            ],
            "docs": {
                "hc-tui-focus": {"value": {"schema": 1, "id": "old", "target": {"terminal": "t1"}}, "version": 4}
            },
            "conflicts_left": 1,
            "screens": {
                "t3": busy_claude,
                "t4": idle_claude,
            },
        }
        self.install_fake_hc(fixture)
        env = self.base_env({"HC_TERMINAL_SOCKET": "/tmp/test-core.sock"})

        # list skips worker child t2, includes t1 (working -> state_excluded), t3 (claude_busy), t4 (done), t5 (blocked)
        list_res = subprocess.run(
            [str(HC_ATTENTION), "list", "--json"],
            capture_output=True,
            text=True,
            env=env,
            timeout=5,
        )
        self.assertEqual(list_res.returncode, 0, list_res.stderr)
        decisions = json.loads(list_res.stdout)["data"]["decisions"]
        self.assertEqual([d["terminal"]["address"] for d in decisions], ["t1", "t3", "t4", "t5"])
        self.assertEqual(decisions[1]["reason"], "claude_busy")
        self.assertFalse(decisions[1]["eligible"])
        self.assertEqual(decisions[2]["terminal"]["state"], "done")
        self.assertTrue(decisions[2]["eligible"])

        # next from t1 skips ws2 (only busy claude t3) and picks blocked t5 over done t4 in ws3, retrying CAS conflict once
        next_res = subprocess.run(
            [str(HC_ATTENTION), "next", "--terminal", "t1", "--json"],
            capture_output=True,
            text=True,
            env=env,
            timeout=5,
        )
        self.assertEqual(next_res.returncode, 0, next_res.stderr)
        selected = json.loads(next_res.stdout)["data"]["selected"]
        self.assertEqual(selected["terminal"]["address"], "t5")

        updated_fixture = json.loads((self.state / "fixture.json").read_text())
        focus_doc = updated_fixture["docs"]["hc-tui-focus"]
        self.assertEqual(focus_doc["version"], 5)
        self.assertEqual(focus_doc["value"]["schema"], 1)
        self.assertEqual(focus_doc["value"]["target"], {"terminal": "t5"})
        self.assertTrue(focus_doc["value"]["id"])

        # previous from t1 wraps around to ws3 (t5)
        prev_res = subprocess.run(
            [str(HC_ATTENTION), "previous", "--terminal", "t1", "--json"],
            capture_output=True,
            text=True,
            env=env,
            timeout=5,
        )
        self.assertEqual(prev_res.returncode, 0, prev_res.stderr)
        self.assertEqual(json.loads(prev_res.stdout)["data"]["selected"]["terminal"]["address"], "t5")

        logs = [json.loads(line) for line in (self.state / "hc.log").read_text().splitlines()]
        self.assertTrue(all(entry["hc_socket"] == "/tmp/test-core.sock" for entry in logs))


class HcLocationTests(HelperTestBase):
    def install_fake_hc(self, payloads: dict[str, dict]) -> None:
        p = self.state / "get.json"
        p.write_text(json.dumps(payloads), encoding="utf-8")
        self.write_exec(
            self.bin / "hc",
            f"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
state_dir = Path(os.environ["FAKE_STATE_DIR"])
payloads = json.loads((state_dir / "get.json").read_text())
(state_dir / "socket.txt").write_text(os.environ.get("HC_SOCKET", ""))
target = sys.argv[2]
if target not in payloads:
    print(json.dumps({{"error": {{"kind": "not_found", "message": "terminal not found"}}}}), file=sys.stderr)
    sys.exit(3)
print(json.dumps(payloads[target]))
""",
        )

    def test_local_remote_opaque_and_missing(self) -> None:
        self.install_fake_hc(
            {
                "t7": {
                    "address": "t7",
                    "cwd": "/home/vimkim/gh/proj",
                    "foreground": {"cwd": "/home/vimkim/gh/proj/sub"},
                    "labels": {"herdr.space": "proj", "herdr.tab": "lead", "where": "proj / 1"},
                    "status": {"app": "claude-code", "state": "idle"},
                    "state": "live",
                },
                "devbox/t3": {
                    "address": "devbox/t3",
                    "cwd": "/srv/app",
                    "foreground": {"cwd": "/srv/app"},
                    "labels": {
                        "herdr.space": "ffeff38d7e634b1d57c278d6555cb22a",
                        "herdr.tab": "f56f35bafed7da901805dc1dfdfb4f8d",
                        "where": "app / 2",
                    },
                    "status": None,
                    "state": "live",
                },
            }
        )
        env = self.base_env({"HC_TERMINAL_SOCKET": "/tmp/hc-sock.sock", "HC_FOCUSED_TERMINAL": "t7"})

        local = subprocess.run([str(HC_LOCATION)], capture_output=True, text=True, env=env, timeout=5)
        self.assertEqual(local.returncode, 0, local.stderr)
        self.assertEqual(local.stdout.strip(), 'space "proj", tab "lead", terminal t7')
        self.assertEqual((self.state / "socket.txt").read_text(), "/tmp/hc-sock.sock")

        remote = subprocess.run(
            [str(HC_LOCATION), "--terminal", "devbox/t3"],
            capture_output=True,
            text=True,
            env=env,
            timeout=5,
        )
        self.assertEqual(remote.returncode, 0, remote.stderr)
        self.assertEqual(remote.stdout.strip(), 'machine "devbox", space "app", tab "2", terminal devbox/t3')

        missing = subprocess.run(
            [str(HC_LOCATION), "--terminal", "t999"],
            capture_output=True,
            text=True,
            env=env,
            timeout=5,
        )
        self.assertEqual(missing.returncode, 1)
        self.assertIn("terminal not found", missing.stderr)


class HcEditScrollbackTests(HelperTestBase):
    def test_editor_args_socket_propagation_and_cleanup(self) -> None:
        self.write_exec(
            self.bin / "hc",
            """#!/usr/bin/env python3
import os, sys
from pathlib import Path
state_dir = Path(os.environ["FAKE_STATE_DIR"])
(state_dir / "hc_args.txt").write_text("\\n".join(sys.argv[1:]))
(state_dir / "hc_socket.txt").write_text(os.environ.get("HC_SOCKET", ""))
print("line1\\nline2")
""",
        )
        for name in ("nvim", "cat-ed"):
            self.write_exec(
                self.bin / name,
                """#!/usr/bin/env python3
import os, sys
from pathlib import Path
state_dir = Path(os.environ["FAKE_STATE_DIR"])
(state_dir / "ed_args.txt").write_text("\\n".join(sys.argv[1:]))
(state_dir / "ed_content.txt").write_text(Path(sys.argv[-1]).read_text())
""",
            )

        tmpdir = self.root / "tmp"
        tmpdir.mkdir()

        env_nvim = self.base_env(
            {
                "TMPDIR": str(tmpdir),
                "HC_TERMINAL_SOCKET": "/tmp/sb.sock",
                "HC_FOCUSED_TERMINAL": "t12",
                "VISUAL": "nvim",
            }
        )
        res1 = subprocess.run([str(EDIT_SCROLLBACK)], capture_output=True, text=True, env=env_nvim, timeout=5)
        self.assertEqual(res1.returncode, 0, res1.stderr)
        self.assertEqual((self.state / "hc_args.txt").read_text().splitlines(), ["read", "--lines", "5000", "t12"])
        self.assertEqual((self.state / "hc_socket.txt").read_text(), "/tmp/sb.sock")
        ed_args = (self.state / "ed_args.txt").read_text().splitlines()
        self.assertEqual(ed_args[0], "+")
        self.assertEqual((self.state / "ed_content.txt").read_text(), "line1\nline2\n")
        self.assertEqual(list(tmpdir.iterdir()), [])

        env_other = self.base_env(
            {
                "TMPDIR": str(tmpdir),
                "HC_TERMINAL_ID": "t15",
                "VISUAL": "cat-ed",
            }
        )
        res2 = subprocess.run([str(EDIT_SCROLLBACK)], capture_output=True, text=True, env=env_other, timeout=5)
        self.assertEqual(res2.returncode, 0, res2.stderr)
        ed_args2 = (self.state / "ed_args.txt").read_text().splitlines()
        self.assertEqual(len(ed_args2), 1)
        self.assertEqual(list(tmpdir.iterdir()), [])


class ShellWrapperTests(HelperTestBase):
    def install_fake_hc_tui(self) -> None:
        self.write_exec(
            self.bin / "hc-tui",
            """#!/usr/bin/env python3
import json, os, sys
print(json.dumps({
    "args": sys.argv[1:],
    "herdr_config_path": os.environ.get("HERDR_CONFIG_PATH"),
}))
""",
        )

    def test_bash_and_zsh_wrappers(self) -> None:
        self.install_fake_hc_tui()
        home = self.root / "home"
        home.mkdir()
        expected = str(home / ".config/hc-tui/config.toml")

        for shell in [s for s in ("bash", "zsh") if shutil.which(s)]:
            with self.subTest(shell=shell):
                flags = ["--noprofile", "--norc"] if shell == "bash" else ["-f"]
                script = (
                    f'source "{PRODUCTIVITY_SH}"; '
                    'hc-tui --session demo --remote box; '
                    'printf "AFTER=%s\\n" "${HERDR_CONFIG_PATH:-UNSET}"; '
                    'HERDR_CONFIG_PATH=/custom/c.toml hc-tui --version'
                )
                env = self.base_env({"HOME": str(home)})
                env.pop("HERDR_CONFIG_PATH", None)
                res = subprocess.run([shell, *flags, "-c", script], capture_output=True, text=True, env=env, timeout=10)
                self.assertEqual(res.returncode, 0, res.stderr)
                lines = res.stdout.splitlines()
                first = json.loads(lines[0])
                self.assertEqual(first["args"], ["--session", "demo", "--remote", "box"])
                self.assertEqual(first["herdr_config_path"], expected)
                self.assertEqual(lines[1], "AFTER=UNSET")
                second = json.loads(lines[2])
                self.assertEqual(second["args"], ["--version"])
                self.assertEqual(second["herdr_config_path"], "/custom/c.toml")

    def test_nushell_wrapper(self) -> None:
        if not shutil.which("nu"):
            self.skipTest("nu not installed")
        self.install_fake_hc_tui()
        home = self.root / "home"
        home.mkdir()
        nu_cfg = home / ".config/nushell"
        nu_cfg.mkdir(parents=True)
        # alias.nu sources ~/.config/nushell/bookmark.nu
        (nu_cfg / "bookmark.nu").write_text("", encoding="utf-8")
        expected = str(home / ".config/hc-tui/config.toml")

        script = (
            f"source {ALIAS_NU}; "
            "hc-tui --session demo --remote box; "
            'print $"AFTER=($env.HERDR_CONFIG_PATH? | default \'UNSET\')"; '
            "with-env { HERDR_CONFIG_PATH: '/custom/c.toml' } { hc-tui --version }"
        )
        env = self.base_env({"HOME": str(home)})
        env.pop("HERDR_CONFIG_PATH", None)
        res = subprocess.run(["nu", "--no-config-file", "-c", script], capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.splitlines()
        first = json.loads(lines[0])
        self.assertEqual(first["args"], ["--session", "demo", "--remote", "box"])
        self.assertEqual(first["herdr_config_path"], expected)
        self.assertEqual(lines[1], "AFTER=UNSET")
        second = json.loads(lines[2])
        self.assertEqual(second["args"], ["--version"])
        self.assertEqual(second["herdr_config_path"], "/custom/c.toml")


if __name__ == "__main__":
    unittest.main()
