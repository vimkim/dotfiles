"""PTY and cache-invalidation tests for live-filtering completion menus in Zsh and Bash."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
import pty
import re
import select
import shutil
import struct
import subprocess
import tempfile
import termios
import time
import unittest


REPO = Path(__file__).resolve().parents[1]
BASHRC = REPO / "dot_bashrc"
ZSHRC = REPO / "dot_zshrc"
PLUGINS_TOML = REPO / "private_dot_config/sheldon/plugins.toml"
BLESH_INIT = REPO / "private_dot_config/blesh/init.sh"
PRODUCTIVITY = REPO / "private_dot_config/my-scripts/shell/productivity.sh"
FZF_BASH_COMPLETION = REPO / "private_dot_config/bash/fzf-bash-completion.sh"
GLUE = REPO / "private_dot_config/my-scripts/shell/bash-carapace-fzf.sh"
HELPER = REPO / "private_dot_config/my-scripts/bin/executable_carapace-fzf-complete"

REAL_BLESH_DIR = Path.home() / ".local/share/blesh"
REAL_BLESH_CACHE = Path.home() / ".cache/blesh"
REAL_OH_MY_ZSH = Path.home() / ".oh-my-zsh"
REAL_SHELDON_DATA = Path.home() / ".local/share/sheldon"

_ANSI_RE = re.compile(r"\x1b\[[0-9;?>]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b\([A-Z0-9]")


def read_until(master: int, marker: bytes, timeout: float = 10.0) -> bytes:
    """Read from PTY master until `marker` appears, answering DSR and DA2 probes."""
    output = b""
    dsr_answered = 0
    da2_answered = 0
    deadline = time.monotonic() + timeout
    while marker not in output and time.monotonic() < deadline:
        remaining = max(0.05, deadline - time.monotonic())
        if select.select([master], [], [], min(0.05, remaining))[0]:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
            dsr_count = output.count(b"\x1b[6n")
            while dsr_answered < dsr_count:
                os.write(master, b"\x1b[5;1R")
                dsr_answered += 1
            da2_count = output.count(b"\x1b[>c")
            while da2_answered < da2_count:
                os.write(master, b"\x1b[>0;10;1c")
                da2_answered += 1
    return output


def _drain(master: int, duration: float = 0.25) -> bytes:
    out = b""
    dsr_answered = 0
    da2_answered = 0
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        if select.select([master], [], [], 0.05)[0]:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
            dsr_count = out.count(b"\x1b[6n")
            while dsr_answered < dsr_count:
                os.write(master, b"\x1b[5;1R")
                dsr_answered += 1
            da2_count = out.count(b"\x1b[>c")
            while da2_answered < da2_count:
                os.write(master, b"\x1b[>0;10;1c")
                da2_answered += 1
    return out


def _spawn_pty(
    argv: list[str],
    env: dict[str, str],
    cwd: Path,
    cleanup_target: unittest.TestCase,
) -> int:
    master, slave = pty.openpty()
    cleanup_target.addCleanup(os.close, master)
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))

    def setup_ctty() -> None:
        os.setsid()
        fcntl.ioctl(slave, termios.TIOCSCTTY, 0)

    proc = subprocess.Popen(
        argv,
        stdin=slave,
        stdout=slave,
        stderr=slave,
        cwd=cwd,
        env=env,
        preexec_fn=setup_ctty,
    )
    os.close(slave)
    cleanup_target.addCleanup(proc.wait, timeout=5)
    cleanup_target.addCleanup(proc.kill)
    return master


@unittest.skipUnless(
    shutil.which("zsh") and shutil.which("carapace"),
    "requires zsh and carapace",
)
class ZshNativeInteractiveMenuTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.home / ".config/sheldon").mkdir(parents=True)
        (self.home / ".config/my-scripts/shell").mkdir(parents=True)
        (self.home / ".config/my-scripts/bin").mkdir(parents=True)
        (self.home / ".cache").mkdir(parents=True)

        shutil.copyfile(ZSHRC, self.home / ".zshrc")
        shutil.copyfile(PLUGINS_TOML, self.home / ".config/sheldon/plugins.toml")
        shutil.copyfile(PRODUCTIVITY, self.home / ".config/my-scripts/shell/productivity.sh")
        if REAL_OH_MY_ZSH.exists():
            (self.home / ".oh-my-zsh").symlink_to(REAL_OH_MY_ZSH)
        if REAL_SHELDON_DATA.exists():
            (self.home / ".local/share").mkdir(parents=True, exist_ok=True)
            (self.home / ".local/share/sheldon").symlink_to(REAL_SHELDON_DATA)

    def test_zsh_cached_source_invalidates_when_watch_file_changes(self) -> None:
        data_file = self.root / "tool-version.txt"
        data_file.write_text("v1\n")
        watch_file = self.root / "plugins.toml"
        watch_file.write_text("[plugins]\n")

        dummy_tool = self.bin / "dummy-init-tool"
        dummy_tool.write_text(
            f"#!/bin/sh\nprintf 'echo DUMMY_VER=%s\\n' \"$(cat {data_file})\"\n"
        )
        dummy_tool.chmod(0o755)

        zshrc_text = ZSHRC.read_text()
        m = re.search(
            r"(_zsh_cache_dir=.*?^_cached_source\(\) \{.*?^\})",
            zshrc_text,
            flags=re.MULTILINE | re.DOTALL,
        )
        self.assertIsNotNone(m)
        assert m is not None

        script = (
            m.group(1)
            + f'\n_cached_source dummy "dummy-init-tool" "{watch_file}"\n'
        )
        env = {
            **os.environ,
            "HOME": str(self.home),
            "PATH": f"{self.bin}:{os.environ['PATH']}",
        }

        res1 = subprocess.run(["zsh", "-f", "-c", script], capture_output=True, text=True, env=env, check=True)
        self.assertEqual(res1.stdout.strip(), "DUMMY_VER=v1")

        # Update underlying output without touching watch_file -> cache hit keeps v1.
        data_file.write_text("v2\n")
        res2 = subprocess.run(["zsh", "-f", "-c", script], capture_output=True, text=True, env=env, check=True)
        self.assertEqual(res2.stdout.strip(), "DUMMY_VER=v1")

        # Touch watch_file strictly newer than the cache file -> cache regenerates v2.
        cache_file = self.home / ".cache/zsh-init/dummy.zsh"
        future = max(time.time(), cache_file.stat().st_mtime) + 2.0
        os.utime(watch_file, (future, future))
        res3 = subprocess.run(["zsh", "-f", "-c", script], capture_output=True, text=True, env=env, check=True)
        self.assertEqual(res3.stdout.strip(), "DUMMY_VER=v2")

    def test_zsh_native_menu_select_interactive_live_filters_carapace(self) -> None:
        has_wt = bool(shutil.which("wt"))
        env = {
            **os.environ,
            "HOME": str(self.home),
            "ZDOTDIR": str(self.home),
            "TERM": "xterm-256color",
            "DISABLE_AUTO_UPDATE": "true",
        }
        master = _spawn_pty([shutil.which("zsh") or "zsh", "-i"], env, REPO, self)
        read_until(master, b"\x1b[?2004h", timeout=12.0)

        probe = (
            b'print -r -- "FZF_TAB=$+functions[_fzf_tab_complete]"; '
            b'zstyle -L ":completion:*" menu; '
            b'zstyle -L ":completion:*" matcher-list; '
            b'print -r -- "git=$_comps[git]"; '
            + (b'print -r -- "wt=$_comps[wt]"; ' if has_wt else b"")
            + b'printf "ZCHK_%s\\n" "OK"\r'
        )
        os.write(master, probe)
        probe_out = _ANSI_RE.sub("", read_until(master, b"ZCHK_OK", timeout=10.0).decode(errors="replace"))
        self.assertIn("FZF_TAB=0", probe_out, probe_out)
        self.assertIn("select interactive", probe_out, probe_out)
        self.assertIn("matcher-list", probe_out, probe_out)
        self.assertIn("git=_carapace_completer", probe_out, probe_out)
        if has_wt:
            self.assertIn("wt=_wt_lazy_complete", probe_out, probe_out)
        read_until(master, b"\x1b[?2004h", timeout=5.0)

        # Open interactive menuselect with Carapace descriptions while preserving editline.
        os.write(master, b"git b\t")
        menu_raw = read_until(master, b"interactive:", timeout=8.0) + _drain(master, 0.3)
        menu_out = _ANSI_RE.sub("", menu_raw.decode(errors="replace"))
        self.assertIn("interactive:", menu_out, menu_out)
        self.assertIn("List, create, or delete branches", menu_out, menu_out)

        # Typing `ra` updates editline to `git bra` and filters away `blame`.
        os.write(master, b"ra")
        filtered = _ANSI_RE.sub("", read_until(master, b"git bra", timeout=6.0).decode(errors="replace"))
        self.assertIn("git br", filtered, filtered)
        after_filter = filtered.split("git br", 1)[1]
        self.assertIn("branch", after_filter, filtered)
        self.assertNotIn("blame", after_filter, filtered)

        # Pressing Enter accepts `branch` onto editline without executing `git branch`.
        os.write(master, b"\r")
        _drain(master, 0.35)

        def capture_zsh_line() -> str:
            os.write(master, b"\x01printf '%s=[%s]_%s\\n' 'ZLINE' '\x05' 'ZDONE'\r")
            line_out = _ANSI_RE.sub("", read_until(master, b"_ZDONE\r\n", timeout=6.0).decode(errors="replace"))
            m = re.search(r"ZLINE=\[([^\r\n]*)\]_ZDONE", line_out)
            self.assertIsNotNone(m, line_out)
            assert m is not None
            read_until(master, b"\x1b[?2004h", timeout=5.0)
            return m.group(1)

        self.assertEqual(capture_zsh_line(), "git branch ")

        # `git checko<Tab>` prioritizes `main commands` (`checkout`) over `low-level manipulator commands` (`checkout-index`).
        os.write(master, b"git checko\t")
        checko_raw = read_until(master, b"interactive:", timeout=8.0) + _drain(master, 0.3)
        checko_out = _ANSI_RE.sub("", checko_raw.decode(errors="replace"))
        self.assertIn("Completing main commands", checko_out, checko_out)
        self.assertIn("Completing low-level manipulator commands", checko_out, checko_out)
        self.assertLess(
            checko_out.index("Completing main commands"),
            checko_out.index("Completing low-level manipulator commands"),
            checko_out,
        )
        os.write(master, b"\r")
        _drain(master, 0.3)
        self.assertEqual(capture_zsh_line(), "git checkout ")

        # Second Tab in `menuselect` moves down to `checkout-index`.
        os.write(master, b"git checko\t")
        read_until(master, b"interactive:", timeout=8.0)
        _drain(master, 0.25)
        os.write(master, b"\t")
        _drain(master, 0.25)
        os.write(master, b"\r")
        _drain(master, 0.3)
        self.assertEqual(capture_zsh_line(), "git checkout-index ")

        # Tab then Shift-Tab returns to `checkout`.
        os.write(master, b"git checko\t")
        read_until(master, b"interactive:", timeout=8.0)
        _drain(master, 0.25)
        os.write(master, b"\t")
        _drain(master, 0.25)
        os.write(master, b"\x1b[Z")
        _drain(master, 0.25)
        os.write(master, b"\r")
        _drain(master, 0.3)
        self.assertEqual(capture_zsh_line(), "git checkout ")


@unittest.skipUnless(
    shutil.which("bash") and shutil.which("carapace") and REAL_BLESH_DIR.joinpath("ble.sh").is_file(),
    "requires bash, carapace, and ~/.local/share/blesh/ble.sh",
)
class BashMinimalBleshLiveMenuTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.home / ".config/blesh").mkdir(parents=True)
        (self.home / ".config/bash").mkdir(parents=True)
        (self.home / ".config/my-scripts/shell").mkdir(parents=True)
        (self.home / ".config/my-scripts/bin").mkdir(parents=True)
        (self.home / ".local/share").mkdir(parents=True)
        (self.home / ".cache").mkdir(parents=True)

        shutil.copyfile(BASHRC, self.home / ".bashrc")
        shutil.copyfile(BLESH_INIT, self.home / ".config/blesh/init.sh")
        shutil.copyfile(PRODUCTIVITY, self.home / ".config/my-scripts/shell/productivity.sh")
        shutil.copyfile(FZF_BASH_COMPLETION, self.home / ".config/bash/fzf-bash-completion.sh")
        shutil.copyfile(GLUE, self.home / ".config/my-scripts/shell/bash-carapace-fzf.sh")
        helper_dst = self.home / ".config/my-scripts/bin/carapace-fzf-complete"
        shutil.copyfile(HELPER, helper_dst)
        helper_dst.chmod(0o755)

        (self.home / ".local/share/blesh").symlink_to(REAL_BLESH_DIR)
        if REAL_BLESH_CACHE.is_dir():
            shutil.copytree(REAL_BLESH_CACHE, self.home / ".cache/blesh")

        self.work = self.root / "repo"
        self.work.mkdir()
        subprocess.run(["git", "init", "-b", "main"], cwd=self.work, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.work, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.work, check=True)
        (self.work / "README.md").write_text("hi\n")
        subprocess.run(["git", "add", "README.md"], cwd=self.work, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.work, check=True, stdout=subprocess.DEVNULL)

    def test_bash_blesh_live_menu_filter_alias_wt_and_ctrl_o(self) -> None:
        has_wt = bool(shutil.which("wt"))
        mock_ed = self.bin / "mock-ed"
        mock_ed.write_text("#!/bin/sh\necho 'echo EDITED_CTRL_O' > \"$1\"\n")
        mock_ed.chmod(0o755)

        env = {
            **os.environ,
            "HOME": str(self.home),
            "TERM": "xterm-256color",
            "BUFFER_EDITOR": str(mock_ed),
            "PATH": f"{self.home / '.config/my-scripts/bin'}:{os.environ['PATH']}",
        }
        master = _spawn_pty(
            [shutil.which("bash") or "bash", "--noprofile", "--rcfile", str(self.home / ".bashrc"), "-i"],
            env,
            self.work,
            self,
        )
        # Wait for Starship prompt to finish attaching ble.sh.
        read_until(master, b"\xe2\x9d\xaf", timeout=10.0)
        _drain(master, 0.35)

        probe = (
            b'printf "BLE=%s\\n" "$BLE_VERSION"; '
            b'complete -p git; '
            + (b'complete -p wt; ' if has_wt else b"")
            + b'shopt -q progcomp_alias && echo "PROGCOMP_ALIAS=on"; '
            b'bleopt highlight_syntax complete_menu_filter; '
            b'printf "BCHK_%s\\n" "OK"\r'
        )
        os.write(master, probe)
        probe_out = _ANSI_RE.sub("", read_until(master, b"BCHK_OK", timeout=10.0).decode(errors="replace"))
        self.assertRegex(probe_out, r"BLE=\d+")
        self.assertIn("_carapace_completer_ble", probe_out, probe_out)
        if has_wt:
            self.assertIn("_wt_lazy_complete", probe_out, probe_out)
        self.assertIn("PROGCOMP_ALIAS=on", probe_out, probe_out)
        self.assertIn("bleopt highlight_syntax=", probe_out, probe_out)
        self.assertIn("bleopt complete_menu_filter=1", probe_out, probe_out)
        _drain(master, 0.25)

        # 1) `git b<Tab>` opens Carapace desc menu, typing `ra` live-filters, `Tab` completes `branch `.
        os.write(master, b"git b")
        _drain(master, 0.2)
        os.write(master, b"\t")
        menu_out = _ANSI_RE.sub(
            "",
            read_until(master, b"List, create, or delete branches", timeout=8.0).decode(errors="replace"),
        )
        self.assertIn("List, create, or delete branches", menu_out, menu_out)

        os.write(master, b"ra")
        filtered = _ANSI_RE.sub("", read_until(master, b"bra", timeout=6.0).decode(errors="replace"))
        self.assertIn("branch", filtered, filtered)

        os.write(master, b"\t")
        completed = _ANSI_RE.sub("", read_until(master, b"branch ", timeout=6.0).decode(errors="replace"))
        self.assertIn("branch ", completed, completed)
        os.write(master, b"\x03")
        _drain(master, 0.3)

        # 2) Alias `gco <Tab>` expands `git checkout` via progcomp_alias + bash-ble.
        os.write(master, b"gco ")
        _drain(master, 0.2)
        os.write(master, b"\t")
        alias_out = _ANSI_RE.sub("", read_until(master, b"init", timeout=8.0).decode(errors="replace"))
        self.assertIn("main", alias_out, alias_out)
        os.write(master, b"\x03")
        _drain(master, 0.3)

        # 3) Ctrl-O edits buffer without executing until Enter is pressed.
        os.write(master, b"echo before")
        _drain(master, 0.2)
        os.write(master, b"\x0f")
        ctrl_o_out = _ANSI_RE.sub("", read_until(master, b"echo EDITED_CTRL_O", timeout=6.0).decode(errors="replace"))
        self.assertIn("echo EDITED_CTRL_O", ctrl_o_out, ctrl_o_out)
        os.write(master, b"\r")
        exec_out = _ANSI_RE.sub("", read_until(master, b"EDITED_CTRL_O\r\n", timeout=6.0).decode(errors="replace"))
        self.assertIn("EDITED_CTRL_O", exec_out, exec_out)

    @unittest.skipUnless(shutil.which("fzf"), "requires fzf for fallback mode")
    def test_bash_disable_blesh_falls_back_to_carapace_bash_and_fzf(self) -> None:
        env = {
            **os.environ,
            "HOME": str(self.home),
            "TERM": "xterm-256color",
            "BASH_DISABLE_BLESH": "1",
            "PATH": f"{self.home / '.config/my-scripts/bin'}:{os.environ['PATH']}",
        }
        master = _spawn_pty(
            [shutil.which("bash") or "bash", "--noprofile", "--rcfile", str(self.home / ".bashrc"), "-i"],
            env,
            self.work,
            self,
        )
        read_until(master, b"\x1b[?2004h", timeout=8.0)

        os.write(master, b'printf "BLE=[%s]\\n" "${BLE_VERSION-}"; complete -p git; bind -X; printf "FB_%s\\n" "OK"\r')
        out = _ANSI_RE.sub("", read_until(master, b"FB_OK", timeout=8.0).decode(errors="replace"))
        self.assertIn("BLE=[]", out, out)
        self.assertIn("-F _carapace_completer git", out, out)
        self.assertNotIn("_carapace_completer_ble", out, out)
        self.assertIn("_bash_fzf_tab_complete", out, out)


if __name__ == "__main__":
    unittest.main()
