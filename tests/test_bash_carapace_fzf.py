"""Unit and PTY tests for Bash fzf-tab completion with Carapace descriptions."""

from __future__ import annotations

import fcntl
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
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
PRODUCTIVITY = REPO / "private_dot_config/my-scripts/shell/productivity.sh"
FZF_BASH_COMPLETION = REPO / "private_dot_config/bash/fzf-bash-completion.sh"
GLUE = REPO / "private_dot_config/my-scripts/shell/bash-carapace-fzf.sh"
HELPER = REPO / "private_dot_config/my-scripts/bin/executable_carapace-fzf-complete"

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07")


def _load_helper():
    loader = SourceFileLoader("carapace_fzf_complete", str(HELPER))
    spec = spec_from_loader(loader.name, loader)
    assert spec is not None
    module = module_from_spec(spec)
    loader.exec_module(module)
    return module


cfc = _load_helper()


def read_until(
    master: int,
    marker: bytes,
    timeout: float = 8.0,
    answer_dsr: bool = True,
) -> bytes:
    """Read from PTY master until `marker` appears, answering cursor-pos DSR probes."""
    output = b""
    dsr_answered = 0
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
            if answer_dsr:
                count = output.count(b"\x1b[6n")
                while dsr_answered < count:
                    os.write(master, b"\x1b[5;1R")
                    dsr_answered += 1
    return output


class CarapaceFzfCompleteUnitTests(unittest.TestCase):
    def test_extract_active_segment_and_tokenize(self) -> None:
        seg, offset = cfc.extract_active_segment("echo hi | git b")
        self.assertEqual(seg, " git b")
        self.assertEqual(offset, 9)
        tokens = cfc.tokenize_segment(seg, base_offset=offset)
        self.assertEqual([t.text for t in tokens], ["git", "b"])
        self.assertEqual((tokens[1].start, tokens[1].end), (14, 15))

        seg2, offset2 = cfc.extract_active_segment('echo "a|b" && FOO=1 git ')
        tokens2 = cfc.strip_leading_env_assignments(
            cfc.tokenize_segment(seg2, base_offset=offset2)
        )
        self.assertEqual([t.text for t in tokens2], ["git", ""])
        self.assertEqual((tokens2[1].start, tokens2[1].end), (24, 24))

        # Unclosed quotes should tokenize cleanly without raising.
        seg3, offset3 = cfc.extract_active_segment('git commit -m "wip')
        tokens3 = cfc.tokenize_segment(seg3, base_offset=offset3)
        self.assertEqual([t.text for t in tokens3], ["git", "commit", "-m", "wip"])

    def test_expand_command_aliases_and_cycle_guard(self) -> None:
        aliases = {"gco": "git checkout", "a": "b", "b": "a"}
        self.assertEqual(cfc.expand_command_aliases(["gco", "ma"], aliases), ["git", "checkout", "ma"])
        self.assertEqual(cfc.expand_command_aliases(["a", "arg"], aliases), ["a", "arg"])

    def test_escape_bash_word(self) -> None:
        self.assertEqual(cfc.escape_bash_word("checkout"), "checkout")
        self.assertEqual(cfc.escape_bash_word("hello world.txt"), r"hello\ world.txt")
        self.assertEqual(cfc.escape_bash_word("sub dir/"), r"sub\ dir/")
        self.assertEqual(cfc.escape_bash_word("~/my dir/"), r"~/my\ dir/")
        self.assertEqual(cfc.escape_bash_word("stash@{0}"), r"stash@\{0\}")
        self.assertEqual(cfc.escape_bash_word("--pretty=format:"), "--pretty=format:")

    def test_style_and_format_fzf_lines_collapses_multiline_descriptions(self) -> None:
        values = [
            {
                "value": "--pretty=email",
                "display": "email",
                "description": "line1\nline2\tline3",
                "style": "blue bold",
            },
            {
                "value": "--pretty=full",
                "display": "full",
                "description": "",
                "style": "",
            },
        ]
        lines = cfc.format_fzf_lines(values)
        self.assertEqual(len(lines), 2)
        self.assertIn("\x1b[34;1memail\x1b[0m", lines[0])
        self.assertIn("line1 line2 line3", lines[0])
        self.assertNotIn("\n", lines[0])

    def test_apply_replacement_nospace_and_midline(self) -> None:
        line = "ls sub  --all"
        cur = cfc.Token(start=3, end=6, text="sub", raw="sub")
        point, new_line = cfc.apply_replacement(line, cur, "sub dir/", "/")
        self.assertEqual(new_line, r"ls sub\ dir/  --all")
        self.assertEqual(point, 12)

        cur2 = cfc.Token(start=4, end=6, text="co", raw="co")
        point2, new_line2 = cfc.apply_replacement("git co --all", cur2, "commit", "")
        # Suffix already starts with space, so avoid inserting a duplicate space.
        self.assertEqual(new_line2, "git commit --all")
        self.assertEqual(point2, 10)

        cur3 = cfc.Token(start=4, end=6, text="co", raw="co")
        point3, new_line3 = cfc.apply_replacement("git co", cur3, "commit", "*")
        self.assertEqual(new_line3, "git commit")
        self.assertEqual(point3, 10)

    def test_complete_line_fallback_and_messages_behavior(self) -> None:
        ctx = cfc.ParsedContext(carapace_cmds={"git", "just"}, aliases={"gco": "git checkout"})
        # Word 0 falls back.
        self.assertEqual(cfc.complete_line("gi", 2, ctx)[0], cfc.FALLBACK_EXIT_CODE)
        # Variable completion falls back.
        self.assertEqual(cfc.complete_line("git $HO", 7, ctx)[0], cfc.FALLBACK_EXIT_CODE)
        # Non-carapace command falls back.
        self.assertEqual(cfc.complete_line("wt ", 3, ctx)[0], cfc.FALLBACK_EXIT_CODE)
        # Empty values with no messages falls back.
        code, rep = cfc.complete_line(
            "git zzz",
            7,
            ctx,
            querier=lambda _c, _a: {"values": [], "messages": []},
        )
        self.assertEqual((code, rep), (cfc.FALLBACK_EXIT_CODE, None))
        # Empty values WITH messages stops cleanly without fallback.
        code2, rep2 = cfc.complete_line(
            "just ",
            5,
            ctx,
            querier=lambda _c, _a: {"values": [], "messages": ["error: no justfile found"]},
        )
        self.assertEqual((code2, rep2), (0, None))


@unittest.skipUnless(
    shutil.which("bash") and shutil.which("carapace") and shutil.which("fzf"),
    "requires bash, carapace, and fzf",
)
class BashCarapaceFzfPtyTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        (self.home / ".config/bash").mkdir(parents=True)
        (self.home / ".config/my-scripts/shell").mkdir(parents=True)
        (self.home / ".config/my-scripts/bin").mkdir(parents=True)
        (self.home / ".cache").mkdir(parents=True)

        shutil.copyfile(BASHRC, self.home / ".bashrc")
        shutil.copyfile(PRODUCTIVITY, self.home / ".config/my-scripts/shell/productivity.sh")
        shutil.copyfile(FZF_BASH_COMPLETION, self.home / ".config/bash/fzf-bash-completion.sh")
        shutil.copyfile(GLUE, self.home / ".config/my-scripts/shell/bash-carapace-fzf.sh")
        helper_dst = self.home / ".config/my-scripts/bin/carapace-fzf-complete"
        shutil.copyfile(HELPER, helper_dst)
        helper_dst.chmod(0o755)

        self.work = self.root / "repo"
        self.work.mkdir()
        (self.work / "alpha_dir").mkdir()
        (self.work / "beta_dir").mkdir()
        subprocess.run(["git", "init", "-b", "main"], cwd=self.work, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.work, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.work, check=True)
        (self.work / "README.md").write_text("hi\n")
        subprocess.run(["git", "add", "README.md"], cwd=self.work, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.work, check=True, stdout=subprocess.DEVNULL)

    def _spawn_bash(self) -> int:
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))

        def setup_ctty() -> None:
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)

        env = {
            **os.environ,
            "HOME": str(self.home),
            "TERM": "xterm-256color",
            "PATH": f"{self.home / '.config/my-scripts/bin'}:{os.environ['PATH']}",
        }
        proc = subprocess.Popen(
            [shutil.which("bash") or "bash", "--noprofile", "--rcfile", str(self.home / ".bashrc"), "-i"],
            stdin=slave,
            stdout=slave,
            stderr=slave,
            cwd=self.work,
            env=env,
            preexec_fn=setup_ctty,
        )
        os.close(slave)
        self.addCleanup(proc.wait, timeout=5)
        self.addCleanup(proc.kill)
        read_until(master, b"\x1b[?2004h", timeout=8.0)
        return master

    def _capture_line(self, master: int) -> str:
        # Wrap current READLINE_LINE in a printf command so we read its exact value.
        os.write(master, b"\x01printf '%s=[%s]_%s\\n' 'GOT_LINE' '\x05' 'CAPDONE'\r")
        out = read_until(master, b"_CAPDONE\r\n", timeout=5.0).decode(errors="replace")
        clean = _ANSI_RE.sub("", out)
        m = re.search(r"GOT_LINE=\[([^\r\n]*)\]_CAPDONE", clean)
        self.assertIsNotNone(m, clean)
        assert m is not None
        read_until(master, b"\x1b[?2004h", timeout=5.0)
        return m.group(1)

    def test_carapace_fzf_menu_descriptions_single_match_alias_cancel_and_fallback(self) -> None:
        master = self._spawn_bash()

        # 1) Both Ctrl-O editline and Tab fzf completion are bound.
        os.write(master, b'bind -X; printf "BINDX_%s\\n" "OK"\r')
        bindx = read_until(master, b"BINDX_OK", timeout=5.0).decode(errors="replace")
        self.assertIn("_productivity_open_editor_bash", bindx)
        self.assertIn("_bash_fzf_tab_complete", bindx)
        read_until(master, b"\x1b[?2004h", timeout=5.0)

        # 2) `git b<Tab>` opens fzf with Carapace descriptions; selecting `branch` inserts `git branch `.
        os.write(master, b"git b")
        read_until(master, b"git b", timeout=5.0)
        os.write(master, b"\t")
        popup = read_until(master, b"List, create, or delete branches", timeout=8.0).decode(errors="replace")
        self.assertIn("List, create, or delete branches", _ANSI_RE.sub("", popup))
        os.write(master, b"ranch")
        time.sleep(0.2)
        os.write(master, b"\r")
        read_until(master, b"\x1b[?2004h", timeout=5.0)
        self.assertEqual(self._capture_line(master), "git branch ")

        # 3) Single match (`ls --col<Tab>`) completes immediately without waiting in fzf.
        os.write(master, b"ls --col")
        read_until(master, b"ls --col", timeout=5.0)
        os.write(master, b"\t")
        read_until(master, b"\x1b[?2004h", timeout=5.0)
        self.assertEqual(self._capture_line(master), "ls --color ")

        # 4) Alias (`gco <Tab>`) expands `git checkout`, shows branch description, preserves `gco`.
        os.write(master, b"gco ")
        read_until(master, b"gco ", timeout=5.0)
        os.write(master, b"\t")
        alias_popup = read_until(master, b"init", timeout=8.0).decode(errors="replace")
        self.assertIn("main", _ANSI_RE.sub("", alias_popup))
        os.write(master, b"main")
        time.sleep(0.2)
        os.write(master, b"\r")
        read_until(master, b"\x1b[?2004h", timeout=5.0)
        self.assertEqual(self._capture_line(master), "gco main ")

        # 5) Cancelling fzf with Esc leaves `git b` untouched.
        os.write(master, b"git b")
        read_until(master, b"git b", timeout=5.0)
        os.write(master, b"\t")
        read_until(master, b"List, create, or delete branches", timeout=8.0)
        os.write(master, b"\x1b")
        read_until(master, b"\x1b[?2004h", timeout=5.0)
        self.assertEqual(self._capture_line(master), "git b")

        # 6) Non-carapace command (`cd <Tab>`) falls back to fzf_bash_completion cleanly.
        os.write(master, b"cd ")
        read_until(master, b"cd ", timeout=5.0)
        os.write(master, b"\t")
        cd_popup = read_until(master, b"beta_dir", timeout=8.0).decode(errors="replace")
        self.assertIn("beta_dir", _ANSI_RE.sub("", cd_popup))
        os.write(master, b"beta")
        time.sleep(0.2)
        os.write(master, b"\r")
        read_until(master, b"\x1b[?2004h", timeout=5.0)
        self.assertEqual(self._capture_line(master), "cd beta_dir/")


if __name__ == "__main__":
    unittest.main()
