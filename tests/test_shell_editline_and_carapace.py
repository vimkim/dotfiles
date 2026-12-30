"""Verify carapace completion and Nushell-identical Ctrl-O editline behavior in Bash and Zsh."""

import fcntl
import os
from pathlib import Path
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import time
import unittest


REPO = Path(__file__).resolve().parents[1]
BASHRC = REPO / "dot_bashrc"
ZSHRC = REPO / "dot_zshrc"
PRODUCTIVITY = REPO / "private_dot_config/my-scripts/shell/productivity.sh"


def read_until(master: int, marker: bytes, timeout: float = 10.0) -> bytes:
    """Read from PTY master until marker appears or timeout expires."""
    output = b""
    deadline = time.monotonic() + timeout
    while marker not in output and time.monotonic() < deadline:
        remaining = max(0.05, deadline - time.monotonic())
        if select.select([master], [], [], min(0.1, remaining))[0]:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
    return output


class ShellEditlineAndCarapaceTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.home = self.root / "home"
        (self.home / ".config/my-scripts/shell").mkdir(parents=True)
        (self.home / ".config/my-scripts/bin").mkdir(parents=True)
        (self.home / ".cache").mkdir(parents=True)
        shutil.copyfile(BASHRC, self.home / ".bashrc")
        shutil.copyfile(ZSHRC, self.home / ".zshrc")
        shutil.copyfile(PRODUCTIVITY, self.home / ".config/my-scripts/shell/productivity.sh")

    def _spawn_pty_shell(self, argv: list[str], env: dict[str, str], cwd: Path) -> tuple[int, subprocess.Popen[bytes]]:
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)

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
        self.addCleanup(proc.wait, timeout=5)
        self.addCleanup(proc.kill)
        return master, proc

    def test_shell_syntax(self) -> None:
        for shell, files in (
            ("bash", [BASHRC, PRODUCTIVITY]),
            ("zsh", [ZSHRC, PRODUCTIVITY]),
        ):
            if not shutil.which(shell):
                continue
            with self.subTest(shell=shell):
                for path in files:
                    res = subprocess.run([shell, "-n", str(path)], capture_output=True, text=True, timeout=5)
                    self.assertEqual(res.returncode, 0, f"{shell} -n {path}: {res.stderr}")

    def test_buffer_editor_prefers_nvim_light_then_falls_back(self) -> None:
        log = self.root / "editor.log"
        nvim_light = self.bin / "nvim-light"
        nvim_light.write_text(f"#!/bin/sh\necho nvim-light >> {log}\n")
        nvim_light.chmod(0o755)
        fallback = self.bin / "fallback-ed"
        fallback.write_text(f"#!/bin/sh\necho fallback >> {log}\n")
        fallback.chmod(0o755)

        target_file = self.root / "sample.txt"
        target_file.write_text("hello\n")

        for shell in [s for s in ("bash", "zsh") if shutil.which(s)]:
            with self.subTest(shell=shell):
                log.unlink(missing_ok=True)
                prefix = ["--noprofile", "--norc"] if shell == "bash" else ["-f"]
                env = {
                    **os.environ,
                    "HOME": str(self.home),
                    "PATH": f"{self.bin}:{os.environ['PATH']}",
                    "VISUAL": str(fallback),
                    "EDITOR": str(fallback),
                }
                env.pop("BUFFER_EDITOR", None)

                master, _ = self._spawn_pty_shell(
                    [shell, *prefix, "-c",
                     f'source "{PRODUCTIVITY}"; _productivity_run_buffer_editor "{target_file}"; '
                     f'PATH=/usr/bin:/bin _productivity_run_buffer_editor "{target_file}"; '
                     f'printf "ED_%s\\n" "DONE"'],
                    env,
                    self.root,
                )
                output = read_until(master, b"ED_DONE", timeout=5.0)
                self.assertIn(b"ED_DONE", output, output.decode(errors="replace"))
                self.assertEqual(log.read_text().splitlines(), ["nvim-light", "fallback"])

    def test_ctrl_o_edits_line_without_executing_and_preserves_on_abort(self) -> None:
        mock_ed = self.bin / "mock-ed.py"
        mock_ed.write_text(
            f"#!{sys.executable}\n"
            "import os, sys\n"
            "from pathlib import Path\n"
            "p = Path(sys.argv[1])\n"
            "mode = Path(os.environ['ED_MODE_FILE']).read_text().strip()\n"
            "if mode == 'append':\n"
            "    text = p.read_text().rstrip('\\n')\n"
            "    p.write_text(text + ' after\\n')\n"
            "    sys.exit(0)\n"
            "p.write_text('echo WRONG_ABORT\\n')\n"
            "sys.exit(1)\n"
        )
        mock_ed.chmod(0o755)
        mode_file = self.root / "ed-mode.txt"

        for shell in [s for s in ("bash", "zsh") if shutil.which(s)]:
            with self.subTest(shell=shell):
                env = {
                    **os.environ,
                    "HOME": str(self.home),
                    "TERM": "xterm-256color",
                    "PATH": f"{self.bin}:{os.environ['PATH']}",
                    "BUFFER_EDITOR": str(mock_ed),
                    "ED_MODE_FILE": str(mode_file),
                }
                if shell == "bash":
                    rc = self.root / f"rc.{shell}"
                    rc.write_text(f'PS1="READY> "\nsource "{PRODUCTIVITY}"\n')
                    argv = [shell, "--noprofile", "--rcfile", str(rc), "-i"]
                else:
                    zdot = self.root / "zdot"
                    zdot.mkdir(exist_ok=True)
                    (zdot / ".zshrc").write_text(f'PROMPT="READY> "\nsource "{PRODUCTIVITY}"\n')
                    env["ZDOTDIR"] = str(zdot)
                    argv = [shell, "-i"]

                master, _ = self._spawn_pty_shell(argv, env, self.root)
                out = read_until(master, b"READY> ")
                self.assertIn(b"READY> ", out)

                # 1) Normal edit (exit 0): appends " after", must NOT auto-execute.
                mode_file.write_text("append\n")
                os.write(master, b"echo before")
                time.sleep(0.15)
                os.write(master, b"\x0f")
                out = read_until(master, b"echo before after", timeout=5.0)
                self.assertIn(b"echo before after", out, out.decode(errors="replace"))
                self.assertNotIn(b"before after\r\n", out)

                # Press Enter to execute edited command.
                os.write(master, b"\r")
                out = read_until(master, b"READY> ", timeout=5.0)
                self.assertIn(b"before after", out, out.decode(errors="replace"))

                # 2) Aborted edit (exit 1): original buffer must remain intact.
                mode_file.write_text("abort\n")
                os.write(master, b"echo kept")
                time.sleep(0.15)
                os.write(master, b"\x0f")
                time.sleep(0.3)
                os.write(master, b"\r")
                out = read_until(master, b"READY> ", timeout=5.0)
                self.assertIn(b"kept", out, out.decode(errors="replace"))
                self.assertNotIn(b"WRONG_ABORT", out, out.decode(errors="replace"))

    @unittest.skipUnless(shutil.which("carapace"), "requires carapace")
    def test_carapace_registers_git_and_preserves_wt_completer(self) -> None:
        has_wt = bool(shutil.which("wt"))
        for shell in [s for s in ("bash", "zsh") if shutil.which(s)]:
            with self.subTest(shell=shell):
                env = {
                    **os.environ,
                    "HOME": str(self.home),
                    "ZDOTDIR": str(self.home),
                    "TERM": "xterm-256color",
                    "DISABLE_AUTO_UPDATE": "true",
                }
                if shell == "bash":
                    argv = [shell, "--noprofile", "--rcfile", str(self.home / ".bashrc"), "-i"]
                    probe = (
                        b'complete -p git; '
                        + (b'complete -p wt; ' if has_wt else b'')
                        + b'printf "CARAPACE_%s\\n" "OK"\r'
                    )
                else:
                    argv = [shell, "-i"]
                    probe = (
                        b'print -r -- "git=$_comps[git]"; '
                        + (b'print -r -- "wt=$_comps[wt]"; ' if has_wt else b'')
                        + b'printf "CARAPACE_%s\\n" "OK"\r'
                    )

                master, _ = self._spawn_pty_shell(argv, env, self.root)
                read_until(master, b"\x1b[?2004h", timeout=8.0)
                os.write(master, probe)
                out = read_until(master, b"CARAPACE_OK", timeout=10.0)
                decoded = out.decode(errors="replace")
                self.assertIn("CARAPACE_OK", decoded, decoded)
                self.assertIn("_carapace_completer", decoded, decoded)
                if has_wt:
                    self.assertIn("_wt_lazy_complete", decoded, decoded)

    @unittest.skipUnless(shutil.which("carapace"), "requires carapace")
    def test_bash_readline_single_tab_lists_and_cycles_carapace_matches(self) -> None:
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("requires bash")
        env = {
            **os.environ,
            "HOME": str(self.home),
            "TERM": "xterm-256color",
        }
        argv = [bash, "--noprofile", "--rcfile", str(self.home / ".bashrc"), "-i"]
        master, _ = self._spawn_pty_shell(argv, env, self.root)
        read_until(master, b"\x1b[?2004h", timeout=8.0)

        os.write(
            master,
            b'bind -v; bind -q menu-complete; bind -q menu-complete-backward; printf "BIND_%s\\n" "OK"\r',
        )
        probe_out = read_until(master, b"BIND_OK", timeout=8.0).decode(errors="replace")
        self.assertIn("BIND_OK", probe_out, probe_out)
        for expected in (
            "set show-all-if-ambiguous on",
            "set menu-complete-display-prefix on",
            "set completion-ignore-case on",
            "set colored-stats on",
            "set colored-completion-prefix on",
            r'"\C-i"',
            r'"\e[Z"',
        ):
            self.assertIn(expected, probe_out, probe_out)

        read_until(master, b"\x1b[?2004h", timeout=5.0)
        os.write(master, b"git che")
        echo_out = read_until(master, b"git che", timeout=5.0)
        self.assertIn(b"git che", echo_out)

        # First Tab immediately lists Carapace candidates without requiring a second Tab.
        os.write(master, b"\t")
        first_tab = read_until(master, b"git che", timeout=8.0).decode(errors="replace")
        clean_first = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07", "", first_tab)
        self.assertIn("check-attr", clean_first, clean_first)
        self.assertIn("checkout", clean_first, clean_first)

        # Second Tab cycles onto the first match on the edit line.
        os.write(master, b"\t")
        second_tab = read_until(master, b"ck-attr", timeout=5.0).decode(errors="replace")
        self.assertIn("ck-attr", second_tab, second_tab)

    @unittest.skipUnless(
        shutil.which("carapace") and Path("/home/vimkim/gh/shell-live-complete/bash/init.bash").is_file(),
        "requires carapace and /home/vimkim/gh/shell-live-complete",
    )
    def test_dotfiles_integrate_with_shell_live_complete(self) -> None:
        has_wt = bool(shutil.which("wt"))
        slc_dir = "/home/vimkim/gh/shell-live-complete"

        if shutil.which("zsh"):
            with self.subTest(shell="zsh"):
                env = {
                    **os.environ,
                    "HOME": str(self.home),
                    "XDG_CONFIG_HOME": str(self.home / ".config"),
                    "XDG_DATA_HOME": str(self.home / ".local/share"),
                    "ZDOTDIR": str(self.home),
                    "TERM": "xterm-256color",
                    "DISABLE_AUTO_UPDATE": "true",
                    "SHELL_LIVE_COMPLETE_DIR": slc_dir,
                }
                master, _ = self._spawn_pty_shell([shutil.which("zsh") or "zsh", "-i"], env, self.root)
                read_until(master, b"\x1b[?2004h", timeout=8.0)
                probe = (
                    b'print -r -- "FZF_TAB=$(( $+functions[fzf-tab-complete] || $+functions[_fzf_tab_complete] ))"; '
                    b'zstyle -L ":completion:*:*:*:*:*" menu; '
                    b'print -r -- "git=$_comps[git]"; '
                    + (b'print -r -- "wt=$_comps[wt]"; ' if has_wt else b"")
                    + b'printf "SLC_ZSH_%s\\n" "OK"\r'
                )
                os.write(master, probe)
                out = read_until(master, b"SLC_ZSH_OK", timeout=10.0).decode(errors="replace")
                self.assertIn("SLC_ZSH_OK", out, out)
                self.assertIn("FZF_TAB=0", out, out)
                self.assertIn("menu select interactive", out, out)
                self.assertIn("git=_carapace_completer", out, out)
                if has_wt:
                    self.assertIn("wt=_wt_lazy_complete", out, out)

        if shutil.which("bash") and shutil.which("fzf"):
            with self.subTest(shell="bash-fzf"):
                env = {
                    **os.environ,
                    "HOME": str(self.home),
                    "TERM": "xterm-256color",
                    "BASH_DISABLE_BLESH": "1",
                    "SHELL_LIVE_COMPLETE_DIR": slc_dir,
                }
                master, _ = self._spawn_pty_shell(
                    [shutil.which("bash") or "bash", "--noprofile", "--rcfile", str(self.home / ".bashrc"), "-i"],
                    env,
                    self.root,
                )
                read_until(master, b"\x1b[?2004h", timeout=8.0)
                probe = (
                    b'complete -p git; '
                    + (b'complete -p wt; ' if has_wt else b"")
                    + b'bind -X; printf "SLC_BASH_%s\\n" "OK"\r'
                )
                os.write(master, probe)
                out = read_until(master, b"SLC_BASH_OK", timeout=10.0).decode(errors="replace")
                self.assertIn("SLC_BASH_OK", out, out)
                self.assertIn("_carapace_completer", out, out)
                self.assertIn("_slc_bash_fzf_tab_complete", out, out)
                if has_wt:
                    self.assertIn("_wt_lazy_complete", out, out)

    def test_bash_inshellisense_is_opt_in_and_fzf_is_default(self) -> None:
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("requires bash")
        fake_is = self.bin / "is"
        fake_is.write_text("#!/bin/sh\nexit 0\n")
        fake_is.chmod(0o755)
        init_file = self.home / ".local/share/inshellisense/init/bash/init.sh"
        init_file.parent.mkdir(parents=True, exist_ok=True)
        init_file.write_text('printf "IS_HOOK_%s\\n" "LOADED"\n')

        base_env = {
            **os.environ,
            "HOME": str(self.home),
            "TERM": "xterm-256color",
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "BASH_DISABLE_BLESH": "1",
        }
        base_env.pop("BASH_ENABLE_INSHELLISENSE", None)
        base_env.pop("SHELL_LIVE_COMPLETE_MODE", None)
        base_env.pop("XDG_DATA_HOME", None)

        with self.subTest(mode="default-opt-out-and-fzf-default"):
            master, _ = self._spawn_pty_shell(
                [bash, "--noprofile", "--rcfile", str(self.home / ".bashrc"), "-i"],
                base_env,
                self.root,
            )
            read_until(master, b"\x1b[?2004h", timeout=8.0)
            os.write(master, b'printf "MODE=%s IS_DEFAULT_%s\\n" "$SHELL_LIVE_COMPLETE_MODE" "OK"\r')
            out = read_until(master, b"IS_DEFAULT_OK", timeout=8.0).decode(errors="replace")
            self.assertIn("MODE=fzf IS_DEFAULT_OK", out, out)
            self.assertNotIn("IS_HOOK_LOADED", out, out)

        with self.subTest(mode="opt-in-enabled"):
            enabled_env = {**base_env, "BASH_ENABLE_INSHELLISENSE": "1"}
            master, _ = self._spawn_pty_shell(
                [bash, "--noprofile", "--rcfile", str(self.home / ".bashrc"), "-i"],
                enabled_env,
                self.root,
            )
            out = read_until(master, b"IS_HOOK_LOADED", timeout=8.0).decode(errors="replace")
            self.assertIn("IS_HOOK_LOADED", out, out)

    def test_inshellisense_rc_toml_is_valid(self) -> None:
        import tomllib

        rc_path = REPO / "private_dot_config/inshellisense/rc.toml"
        data = tomllib.loads(rc_path.read_text(encoding="utf-8"))
        self.assertEqual(
            data,
            {
                "useAliases": True,
                "useNerdFont": True,
                "maxSuggestions": 10,
                "boxBorderStyle": "rounded",
            },
        )

    def test_sheldon_plugins_toml_enables_fzf_tab(self) -> None:
        import tomllib

        plugins_path = REPO / "private_dot_config/sheldon/plugins.toml"
        data = tomllib.loads(plugins_path.read_text(encoding="utf-8"))
        self.assertEqual(data["plugins"]["fzf-tab"], {"github": "Aloxaf/fzf-tab"})

    @unittest.skipUnless(
        shutil.which("zsh") and shutil.which("carapace") and Path("/home/vimkim/gh/shell-live-complete/zsh/init.zsh").is_file(),
        "requires zsh, carapace, and /home/vimkim/gh/shell-live-complete",
    )
    def test_zsh_detects_fzf_tab_complete_for_carapace_and_skips_complist(self) -> None:
        fake_sheldon = self.bin / "sheldon"
        fake_sheldon.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "source" ]; then\n'
            '  printf "fzf-tab-complete() { :; }\\n"\n'
            "fi\n"
        )
        fake_sheldon.chmod(0o755)
        plugins_toml = self.home / ".config/sheldon/plugins.toml"
        plugins_toml.parent.mkdir(parents=True, exist_ok=True)
        plugins_toml.write_text('[plugins.fzf-tab]\ngithub = "Aloxaf/fzf-tab"\n')

        env = {
            **os.environ,
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "XDG_DATA_HOME": str(self.home / ".local/share"),
            "ZDOTDIR": str(self.home),
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "TERM": "xterm-256color",
            "DISABLE_AUTO_UPDATE": "true",
            "SHELL_LIVE_COMPLETE_DIR": "/home/vimkim/gh/shell-live-complete",
        }
        master, _ = self._spawn_pty_shell([shutil.which("zsh") or "zsh", "-i"], env, self.root)
        read_until(master, b"\x1b[?2004h", timeout=8.0)
        os.write(
            master,
            b'print -r -- "FZF_TAB=$+functions[fzf-tab-complete]"; '
            b'zstyle -L ":completion:*:descriptions" format; '
            b'zstyle -L ":completion:*" menu; '
            b'printf "FT_DET_%s\\n" "OK"\r',
        )
        out = read_until(master, b"FT_DET_OK", timeout=10.0).decode(errors="replace")
        self.assertIn("FT_DET_OK", out, out)
        self.assertIn("FZF_TAB=1", out, out)
        self.assertIn("zstyle ':completion:*:descriptions' format '[%d]'", out, out)
        self.assertNotIn("menu select interactive", out, out)


if __name__ == "__main__":
    unittest.main()
