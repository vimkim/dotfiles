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
            ("bash", [BASHRC, PRODUCTIVITY, REPO / ".chezmoiscripts/run_once_after_install-flyline.sh"]),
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
                    "BASH_DISABLE_FLYLINE": "1",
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
            "BASH_DISABLE_FLYLINE": "1",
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

    def test_bash_errors_when_flyline_missing(self) -> None:
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("requires bash")
        env = {
            **os.environ,
            "HOME": str(self.home),
            "TERM": "xterm-256color",
            "BASH_FULL_INIT": "1",
        }
        env.pop("BASH_DISABLE_FLYLINE", None)
        env.pop("FLYLINE_LIB", None)
        res = subprocess.run(
            [
                bash,
                "--noprofile",
                "--norc",
                "-i",
                "-c",
                f'source "{self.home / ".bashrc"}"; printf "RC=%s\\n" "$?"',
            ],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertIn("bashrc: error: flyline not installed", res.stderr, res.stderr)
        self.assertIn("RC=1", res.stdout, res.stdout)

    def test_bash_errors_when_flyline_load_fails(self) -> None:
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("requires bash")
        bad_lib = self.home / ".local/lib/libflyline.so"
        bad_lib.parent.mkdir(parents=True, exist_ok=True)
        bad_lib.write_text("not an elf shared object\n")
        env = {
            **os.environ,
            "HOME": str(self.home),
            "TERM": "xterm-256color",
            "BASH_FULL_INIT": "1",
        }
        env.pop("BASH_DISABLE_FLYLINE", None)
        env.pop("FLYLINE_LIB", None)
        res = subprocess.run(
            [
                bash,
                "--noprofile",
                "--norc",
                "-i",
                "-c",
                f'source "{self.home / ".bashrc"}"; printf "RC=%s\\n" "$?"',
            ],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertIn("bashrc: error: failed to load flyline", res.stderr, res.stderr)
        self.assertIn("RC=1", res.stdout, res.stdout)

    @unittest.skipUnless(
        Path("/home/vimkim/.local/lib/libflyline.so").is_file(),
        "requires installed /home/vimkim/.local/lib/libflyline.so",
    )
    def test_install_flyline_script_skips_when_already_loadable(self) -> None:
        install_dir = self.root / "lib"
        install_dir.mkdir()
        (install_dir / "libflyline.so").symlink_to("/home/vimkim/.local/lib/libflyline.so")
        script = REPO / ".chezmoiscripts/run_once_after_install-flyline.sh"
        res = subprocess.run(
            ["bash", str(script)],
            env={
                **os.environ,
                "FLYLINE_INSTALL_DIR": str(install_dir),
                "PATH": f"{self.bin}:/usr/bin:/bin",
            },
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    @unittest.skipUnless(
        shutil.which("bash")
        and shutil.which("carapace")
        and Path("/home/vimkim/.local/lib/libflyline.so").is_file(),
        "requires bash, carapace, and /home/vimkim/.local/lib/libflyline.so",
    )
    def test_bash_loads_installed_flyline_and_carapace(self) -> None:
        bash = shutil.which("bash") or "bash"
        env = {
            **os.environ,
            "HOME": str(self.home),
            "TERM": "xterm-256color",
            "BASH_FULL_INIT": "1",
            "FLYLINE_LIB": "/home/vimkim/.local/lib/libflyline.so",
        }
        env.pop("BASH_DISABLE_FLYLINE", None)
        res = subprocess.run(
            [
                bash,
                "--noprofile",
                "--rcfile",
                str(self.home / ".bashrc"),
                "-i",
                "-c",
                f'printf "TYPE=%s\\n" "$(type -t flyline)"; '
                f'complete -p git; '
                f'source "{self.home / ".bashrc"}"; '
                f'printf "RESOURCE=%s\\n" "$?"',
            ],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("bashrc: error:", res.stderr, res.stderr)
        self.assertIn("TYPE=builtin", res.stdout, res.stdout)
        self.assertIn("_carapace_completer", res.stdout, res.stdout)
        self.assertIn("RESOURCE=0", res.stdout, res.stdout)

    def test_chezmoiexternal_declares_core_zsh_plugins(self) -> None:
        import tomllib

        self.assertFalse((REPO / "private_dot_config/sheldon/plugins.toml").exists())
        chezmoiremove = (REPO / ".chezmoiremove").read_text(encoding="utf-8")
        self.assertIn(".config/sheldon/plugins.toml", chezmoiremove)

        externals_path = REPO / ".chezmoiexternal.toml"
        data = tomllib.loads(externals_path.read_text(encoding="utf-8"))

        fzf_tab = data[".local/share/zsh/plugins/fzf-tab"]
        self.assertEqual(fzf_tab["type"], "archive")
        self.assertIn("Aloxaf/fzf-tab", fzf_tab["url"])
        self.assertTrue(fzf_tab.get("refreshPeriod"))

        autosuggest = data[".local/share/zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh"]
        self.assertEqual(autosuggest["type"], "file")
        self.assertIn("zsh-users/zsh-autosuggestions", autosuggest["url"])
        self.assertTrue(autosuggest.get("refreshPeriod"))

        highlighting = data[".local/share/zsh/plugins/zsh-syntax-highlighting"]
        self.assertEqual(highlighting["type"], "archive")
        self.assertIn("zsh-users/zsh-syntax-highlighting", highlighting["url"])
        self.assertIn("*/highlighters", highlighting["include"])
        self.assertIn("*/highlighters/*", highlighting["include"])
        self.assertNotIn("exclude", highlighting)
        self.assertTrue(highlighting.get("refreshPeriod"))

    @unittest.skipUnless(
        shutil.which("zsh") and shutil.which("carapace"),
        "requires zsh and carapace",
    )
    def test_zsh_loads_core_plugins_and_detects_fzf_tab_for_carapace(self) -> None:
        plugins_dir = self.home / ".local/share/zsh/plugins"
        (plugins_dir / "fzf-tab").mkdir(parents=True, exist_ok=True)
        (plugins_dir / "zsh-autosuggestions").mkdir(parents=True, exist_ok=True)
        (plugins_dir / "zsh-syntax-highlighting").mkdir(parents=True, exist_ok=True)

        (plugins_dir / "fzf-tab/fzf-tab.plugin.zsh").write_text(
            "typeset -ga _test_plugin_order\n"
            "fzf-tab-complete() { :; }\n"
            "_test_plugin_order+=(fzf-tab)\n",
            encoding="utf-8",
        )
        (plugins_dir / "zsh-autosuggestions/zsh-autosuggestions.zsh").write_text(
            "autosuggest-accept() { :; }\n"
            "zle -N autosuggest-accept\n"
            "_test_plugin_order+=(autosuggestions)\n",
            encoding="utf-8",
        )
        (plugins_dir / "zsh-syntax-highlighting/zsh-syntax-highlighting.zsh").write_text(
            "if (( $+functions[_productivity_edit_command] )); then\n"
            "  ZSH_HIGHLIGHT_STUB=1\n"
            "fi\n"
            "_test_plugin_order+=(syntax-highlighting)\n",
            encoding="utf-8",
        )

        env = {
            **os.environ,
            "HOME": str(self.home),
            "ZDOTDIR": str(self.home),
            "TERM": "xterm-256color",
            "DISABLE_AUTO_UPDATE": "true",
        }
        master, _ = self._spawn_pty_shell([shutil.which("zsh") or "zsh", "-i"], env, self.root)
        read_until(master, b"\x1b[?2004h", timeout=8.0)
        os.write(
            master,
            b'print -r -- "FZF_TAB=$+functions[fzf-tab-complete]"; '
            b'zstyle -L ":completion:*:descriptions" format; '
            b'bindkey "^ "; '
            b'print -r -- "ORDER=${(j:,:)_test_plugin_order}"; '
            b'print -r -- "HL=$ZSH_HIGHLIGHT_STUB"; '
            b'printf "FT_DET_%s\\n" "OK"\r',
        )
        out = read_until(master, b"FT_DET_OK", timeout=10.0).decode(errors="replace")
        self.assertIn("FT_DET_OK", out, out)
        self.assertIn("FZF_TAB=1", out, out)
        self.assertIn("zstyle ':completion:*:descriptions' format '[%d]'", out, out)
        self.assertIn("autosuggest-accept", out, out)
        self.assertIn("ORDER=fzf-tab,autosuggestions,syntax-highlighting", out, out)
        self.assertIn("HL=1", out, out)
        self.assertNotIn("zshrc: warning:", out, out)

    @unittest.skipUnless(shutil.which("zsh"), "requires zsh")
    def test_zsh_warns_when_core_plugins_missing(self) -> None:
        env = {
            **os.environ,
            "HOME": str(self.home),
            "ZDOTDIR": str(self.home),
            "TERM": "xterm-256color",
            "DISABLE_AUTO_UPDATE": "true",
        }
        res = subprocess.run(
            [shutil.which("zsh") or "zsh", "-i", "-c", 'printf "INIT_%s\\n" "OK"'],
            cwd=self.root,
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("INIT_OK", res.stdout, res.stdout)
        for name in ("fzf-tab", "zsh-autosuggestions", "zsh-syntax-highlighting"):
            self.assertIn(f"zshrc: warning: {name} not installed", res.stderr, res.stderr)
        self.assertIn("chezmoi apply ~/.local/share/zsh/plugins", res.stderr, res.stderr)


if __name__ == "__main__":
    unittest.main()
