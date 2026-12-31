"""Integration checks with real eza, shell pipes, and less in a small PTY."""

import errno
import fcntl
import os
from pathlib import Path
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import tempfile
import termios
import time
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "private_dot_config/my-scripts/bin"
NAMES = ["ls-by-name", "ls-by-size", "ls-by-time", "ls-by-extension", "ls-tree", "ls-dirs", "ls-files",
         "ls-one-page", "ls-full", "lsf"]
PLAIN = ["--no-user", "--no-permissions", "--no-filesize", "--no-time", "--color=never", "--icons=never"]


@unittest.skipUnless(shutil.which("eza") and shutil.which("less"), "requires eza and less")
class ListingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        shutil.copyfile(SOURCE / "executable_ls-by-name", self.bin / "ls-by-name")
        (self.bin / "ls-by-name").chmod(0o755)
        (self.bin / "python-modern").symlink_to(SOURCE / "executable_python-modern")
        for name in NAMES[1:]:
            (self.bin / name).symlink_to((SOURCE / f"symlink_{name}").read_text().strip())
        self.data = self.root / "data"
        self.data.mkdir()
        for name, size, modified in [("a.txt", 1, 300), ("z.py", 100, 100), (".hidden", 10, 200)]:
            path = self.data / name
            path.write_text("x" * size)
            os.utime(path, (modified, modified))
        # Shell adapters record directory changes; keep them out of the real history.
        self.env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "TERM": "xterm", "LC_ALL": "C.UTF-8",
                    "XDG_STATE_HOME": str(self.root / "state")}

    def run_listing(self, name, *args, path=None, env=None):
        return subprocess.run(
            [str(self.bin / name), *PLAIN, *args, str(path or self.data)],
            capture_output=True, text=True, env=env or self.env, timeout=5,
        )

    def test_sort_defaults_and_reverse(self):
        for command, expected in {
            "ls-by-name": [".hidden", "a.txt", "z.py"],
            "ls-by-size": ["z.py", ".hidden", "a.txt"],
            "ls-by-time": ["a.txt", ".hidden", "z.py"],
        }.items():
            with self.subTest(command=command):
                normal = self.run_listing(command)
                self.assertEqual(normal.returncode, 0, normal.stderr)
                self.assertEqual(normal.stdout.splitlines(), expected)
                self.assertEqual(self.run_listing(command, "--reverse").stdout.splitlines(), expected[::-1])
                self.assertEqual(self.run_listing(command, "-r").stdout.splitlines(), expected[::-1])
                self.assertEqual(self.run_listing(command, "-lr").stdout.splitlines(), expected[::-1])

    def test_extension_secondary_name_order(self):
        (self.data / "b.py").touch()
        names = self.run_listing("ls-by-extension").stdout.splitlines()
        self.assertLess(names.index("b.py"), names.index("z.py"))
        self.assertLess(names.index("z.py"), names.index("a.txt"))

    def test_global_order_and_directory_filter(self):
        (self.data / "m-dir").mkdir()
        self.assertEqual(self.run_listing("ls-by-name").stdout.splitlines(), [".hidden", "a.txt", "m-dir", "z.py"])
        self.assertEqual(self.run_listing("ls-dirs").stdout.splitlines(), ["m-dir"])
        self.assertEqual(self.run_listing("ls-files").stdout.splitlines(), [".hidden", "a.txt", "z.py"])

    def test_tree_depth_and_override(self):
        nested = self.data / "one" / "two"
        nested.mkdir(parents=True)
        (nested / "deep-file").touch()
        default = self.run_listing("ls-tree").stdout
        self.assertIn("two", default)
        self.assertNotIn("deep-file", default)
        self.assertIn("deep-file", self.run_listing("ls-tree", "--level=3").stdout)

    def test_no_truncation_and_path_with_spaces(self):
        many = self.root / "many entries"
        many.mkdir()
        for n in range(450):
            (many / f"file-{n:03}").touch()
        result = self.run_listing("ls-by-name", path=many)
        self.assertEqual(len(result.stdout.splitlines()), 450)
        self.assertIn("file-449", result.stdout)

    def test_errors_and_literal_option_filename(self):
        missing = self.run_listing("ls-by-name", path=self.root / "absent")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("absent", missing.stderr)
        (self.data / "--no-pager").touch()
        literal = subprocess.run([str(self.bin / "ls-by-name"), *PLAIN, "--", "--no-pager"],
                                 cwd=self.data, capture_output=True, text=True, env=self.env)
        self.assertEqual(literal.returncode, 0, literal.stderr)
        self.assertEqual(literal.stdout.strip(), "--no-pager")

    def test_current_directory_with_option_values_and_explicit_stdin(self):
        for options in [[], ["--color", "never"], ["--icons"], ["--sort", "size"],
                        ["-sname"], ["-I", "-r"], ["--color-scale", "age", "size"]]:
            with self.subTest(options=options):
                result = subprocess.run([str(self.bin / "ls-by-name"), *options],
                                        cwd=self.data, capture_output=True, text=True, env=self.env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("a.txt", result.stdout)
        stdin = subprocess.run([str(self.bin / "ls-by-name"), *PLAIN, "--stdin"],
                               input="z.py\na.txt\n", cwd=self.data, capture_output=True,
                               text=True, env=self.env)
        self.assertEqual(stdin.returncode, 0, stdin.stderr)
        self.assertEqual(stdin.stdout.splitlines(), ["a.txt", "z.py"])

    def test_missing_dependencies(self):
        isolated = self.root / "isolated-bin"
        isolated.mkdir()
        (isolated / "python3").symlink_to(shutil.which("python3"))
        (isolated / "python-modern").symlink_to(SOURCE / "executable_python-modern")
        env = {**self.env, "PATH": str(isolated)}
        missing = self.run_listing("ls-by-name", env=env)
        self.assertEqual(missing.returncode, 127)
        self.assertIn("eza is required", missing.stderr)
        (isolated / "eza").symlink_to(shutil.which("eza"))
        many = self.root / "no-less"
        many.mkdir()
        for n in range(30):
            (many / f"entry-{n}").touch()
        self.terminal_listing([str(self.bin / "ls-by-name"), *PLAIN, str(many)], False, env=env)

    def test_shell_pipes_and_no_automatic_color(self):
        for shell in ("bash", "zsh", "nu"):
            if not shutil.which(shell):
                continue
            for command in ("ls-by-name", "ls-full", "lsf"):
                with self.subTest(shell=shell, command=command):
                    expression = command + (" | cat" if shell != "nu" else " | lines | length")
                    prefix = {"bash": ["--noprofile", "--norc"], "zsh": ["-f"], "nu": ["--no-config-file"]}[shell]
                    result = subprocess.run([shell, *prefix, "-c", expression], cwd=self.data,
                                            env=self.env, capture_output=True, text=True, timeout=5)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertNotIn("\x1b", result.stdout)
                    if shell == "nu":
                        self.assertEqual(result.stdout.strip(), "3")
                    else:
                        self.assertIn("a.txt", result.stdout)

    def terminal_listing(self, args, expect_pager, env=None, stdin_pipe=False, stdout_pipe=False,
                         expected_status=0, terminal_rows=12, terminal_columns=60):
        pid, master = pty.fork()
        if pid == 0:
            fcntl.ioctl(1, termios.TIOCSWINSZ,
                        struct.pack("HHHH", terminal_rows, terminal_columns, 0, 0))
            if stdin_pipe:
                read, write = os.pipe()
                os.close(write)
                os.dup2(read, 0)
                os.close(read)
            if stdout_pipe:
                # A shell pipe whose final output still reaches the terminal.
                os.execvpe("bash", ["bash", "--norc", "-c", '"$@" | cat', "bash", *args], env or self.env)
            os.execvpe(args[0], args, env or self.env)
        output = bytearray()
        status = None
        quit_sent = False
        deadline = time.monotonic() + 5
        try:
            while time.monotonic() < deadline:
                ready, _, _ = select.select([master], [], [], 0.05)
                if ready:
                    try:
                        chunk = os.read(master, 65536)
                    except OSError as error:
                        if error.errno != errno.EIO:
                            raise
                        chunk = b""
                    output.extend(chunk)
                # less uses ':' mid-file and inverse video at EOF.
                pager_visible = b":\x1b[K" in output or b"\x1b[7m" in output
                if expect_pager and pager_visible and not quit_sent:
                    os.write(master, b"q")
                    quit_sent = True
                ended, status_value = os.waitpid(pid, os.WNOHANG)
                if ended:
                    status = os.waitstatus_to_exitcode(status_value)
                    # Drain any output still buffered in the PTY after the child exits.
                    while time.monotonic() < deadline:
                        ready, _, _ = select.select([master], [], [], 0.05)
                        if not ready:
                            break
                        try:
                            chunk = os.read(master, 65536)
                        except OSError as error:
                            if error.errno != errno.EIO:
                                raise
                            break
                        if not chunk:
                            break
                        output.extend(chunk)
                    break
            self.assertIsNotNone(status, f"command hung: {bytes(output)!r}")
            self.assertEqual(status, expected_status, bytes(output))
            self.assertEqual(quit_sent, expect_pager, bytes(output))
            if not expect_pager:
                self.assertNotIn(b"\x1b[7m", output)
                self.assertNotIn(b":\x1b[K", output)
            return bytes(output)
        finally:
            if status is None:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
            os.close(master)

    def test_real_pager_short_long_wrapped_and_bypasses(self):
        many = self.root / "many"
        many.mkdir()
        for n in range(100):
            (many / f"file-{n:03}").touch()
        command = str(self.bin / "ls-by-name")
        self.terminal_listing([command, *PLAIN, str(self.data)], False)
        self.terminal_listing([command, *PLAIN, str(many)], True)
        self.terminal_listing([command, *PLAIN, "--no-pager", str(many)], False)
        self.terminal_listing([command, *PLAIN, str(many)], False, stdin_pipe=True)
        self.terminal_listing([command, *PLAIN, str(many)], False, stdout_pipe=True)
        self.terminal_listing([command, *PLAIN, str(many)], False, env={**self.env, "TERM": "dumb"})
        self.terminal_listing([command, *PLAIN, str(many)], False, env={**self.env, "TERM": ""})
        wide = self.root / "wide"
        wide.mkdir()
        for n in range(4):
            (wide / (str(n) + "x" * 220)).touch()
        self.terminal_listing([command, *PLAIN, str(wide)], True,
                              env={**self.env, "LESS": "-S -+F"})

    def test_paged_error_status_is_preserved(self):
        path = str(self.root / "absent")
        expected = subprocess.run(["eza", path], capture_output=True).returncode
        self.terminal_listing([str(self.bin / "ls-by-name"), path], False, expected_status=expected)

    def many_recent_entries(self, count=450):
        directory = self.root / "many recent entries"
        directory.mkdir()
        for number in range(count):
            path = directory / f"entry-{number:03}"
            if number % 2:
                path.mkdir()
            else:
                path.touch()
            os.utime(path, (100 + number, 100 + number))
        return directory

    def test_one_page_and_full_sort_all_entries_before_limiting(self):
        directory = self.many_recent_entries()
        command = str(self.bin / "ls-one-page")
        for terminal_rows, expected_rows in ((12, 8), (20, 14), (40, 28)):
            with self.subTest(terminal_rows=terminal_rows):
                output = self.terminal_listing(
                    [command, *PLAIN, str(directory)], False, terminal_rows=terminal_rows,
                    env={**self.env, "LINES": "999", "COLUMNS": "999"}).decode()
                lines = output.splitlines()
                self.assertEqual(len(lines), expected_rows)
                names = re.findall(r"entry-\d{3}", "\n".join(lines[:-1]))
                self.assertEqual(len(names), 4 * (expected_rows - 1))
                self.assertEqual(sorted(names, reverse=True),
                                 [f"entry-{number:03}" for number in range(449, 449 - len(names), -1)])
                self.assertTrue(all(len(line) <= 60 for line in lines[:-1]))
                self.assertEqual(lines[-1],
                                 f"... {450 - len(names)} entries skipped. Run ls-full or lsf to view all.")
        for name in ("ls-one-page", "ls-full", "lsf"):
            result = self.run_listing(name, path=directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(result.stdout.splitlines()), 450)
            self.assertNotIn("skipped", result.stdout)
            self.assertNotIn("\x1b", result.stdout)
        for command_name in ("ls-full", "lsf"):
            full = self.terminal_listing([str(self.bin / command_name), *PLAIN, str(directory)], False)
            self.assertEqual(len(re.findall(rb"entry-\d{3}", full)), 450)
            self.assertLess(len(full.splitlines()), 450)
        bypass = self.terminal_listing([command, *PLAIN, "--no-pager", str(directory)], False)
        self.assertEqual(len(re.findall(rb"entry-\d{3}", bypass)), 450)

        narrow = self.terminal_listing([command, *PLAIN, str(directory)], False,
                                       terminal_columns=20).decode()
        self.assertLessEqual(len(narrow.splitlines()) - 1 + 3, 8)  # notice wraps to three rows
        self.assertTrue(all(len(re.findall(r"entry-\d{3}", line)) == 1
                            for line in narrow.splitlines()[:-1]))

    def test_one_page_exact_fit_and_wrapped_unicode_rows(self):
        directory = self.many_recent_entries(8)
        command = str(self.bin / "ls-one-page")
        output = self.terminal_listing([command, *PLAIN, "-1", str(directory)], False)
        self.assertEqual(len(output.splitlines()), 8)
        self.assertNotIn(b"skipped", output)
        for entry in directory.iterdir():
            entry.rename(directory / (entry.name + "界" * 40))
        output = self.terminal_listing([command, *PLAIN, str(directory)], False).decode()
        self.assertEqual(len(output.splitlines()), 4)  # three two-row entries plus the notice
        self.assertIn("entry-007", output)
        self.assertNotIn("entry-004", output)
        self.assertIn("... 5 entries skipped.", output)

        colored = self.terminal_listing([command, *PLAIN, "--color=always", "--hyperlink=always",
                                        str(directory)], False).decode()
        self.assertIn("\x1b[", colored)
        self.assertIn("\x1b]8;", colored)
        self.assertEqual(len(colored.splitlines()), 4)

    def test_grid_preserves_quoted_unicode_names_and_colored_hyperlinks(self):
        directory = self.many_recent_entries(100)
        for entry in directory.iterdir():
            entry.rename(directory / (entry.name + " two  spaces 界"))
        output = self.terminal_listing(
            [str(self.bin / "ls-one-page"), *PLAIN, "--color=always", "--hyperlink=always", str(directory)],
            False, terminal_columns=160).decode()
        self.assertIn("\x1b[", output)
        self.assertIn("\x1b]8;", output)
        plain = re.sub(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]", "", output)
        lines = plain.splitlines()
        names = re.findall(r"entry-\d{3}", "\n".join(lines[:-1]))
        self.assertLessEqual(len(lines), 8)
        self.assertGreater(len(names), 7)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(sorted(names, reverse=True),
                         [f"entry-{number:03}" for number in range(99, 99 - len(names), -1)])
        self.assertEqual(plain.count("two  spaces 界"), len(names))
        self.assertIn(f"... {100 - len(names)} entries skipped.", lines[-1])

    def test_one_page_fallback_and_errors(self):
        isolated = self.root / "fallback-bin"
        isolated.mkdir()
        for program in ("python3", "ls"):
            (isolated / program).symlink_to(shutil.which(program))
        (isolated / "python-modern").symlink_to(SOURCE / "executable_python-modern")
        env = {**self.env, "PATH": str(isolated)}
        directory = self.many_recent_entries(20)
        output = self.terminal_listing([str(self.bin / "ls-one-page"), str(directory)], False, env=env)
        self.assertIn(b"entry-019", output)
        self.assertNotIn(b"entry-000", output)
        self.assertIn(b"Run ls-full or lsf", output)
        names = set(re.findall(rb"entry-\d{3}", output))
        self.assertIn(f"... {20 - len(names)} entries skipped.".encode(), output)
        (directory / "entry-000").rename(directory / "entry-000\nnewline")
        full = subprocess.run([str(self.bin / "lsf"), str(directory)], env=env,
                              capture_output=True, text=True, check=True)
        self.assertEqual(len(full.stdout.splitlines()), 21)  # 20 entries plus the total row
        missing = self.run_listing("ls-one-page", path=self.root / "absent")
        self.assertNotEqual(missing.returncode, 0)
        self.terminal_listing([str(self.bin / "ls-one-page"), str(self.root / "absent")],
                              False, expected_status=missing.returncode)

    def test_one_page_singular_count_symlinks_and_custom_layouts(self):
        directory = self.many_recent_entries(8)
        link = directory / "entry-001"
        link.rmdir()
        link.symlink_to("entry-003")
        os.utime(link, (101, 101), follow_symlinks=False)
        oldest = directory / "entry-000"
        oldest.rename(directory / (oldest.name + "x" * 80))
        command = str(self.bin / "ls-one-page")
        output = self.terminal_listing([command, *PLAIN, str(directory)], False).decode()
        self.assertIn("entry-001", output)
        self.assertIn("... 1 entry skipped. Run ls-full or lsf to view all.", output)
        for arguments in (["--header", str(directory)], [str(directory), str(self.data)]):
            with self.subTest(arguments=arguments):
                full = subprocess.run([str(self.bin / "ls-full"), *PLAIN, *arguments],
                                      env=self.env, capture_output=True, text=True, check=True)
                output = self.terminal_listing([command, *PLAIN, *arguments], False).decode()
                omitted = len(full.stdout.splitlines()) - len(output.splitlines()) + 1
                self.assertIn(f"... {omitted} lines skipped.", output)

    def test_one_page_in_real_shell_navigation_and_listing(self):
        directory = self.many_recent_entries()
        repo = SOURCE.parents[2]
        self.env["TARGET"] = str(directory)
        for shell in ("bash", "zsh", "nu"):
            if not shutil.which(shell):
                continue
            for expression in ("l", 'c "$TARGET"'):
                with self.subTest(shell=shell, expression=expression):
                    if shell == "nu":
                        code = (f'source {repo / "private_dot_config/nushell/eza.nu"}; '
                                f'source {repo / "private_dot_config/nushell/alias.nu"}; '
                                + ("c $env.TARGET" if expression.startswith("c ") else "l $env.TARGET"))
                        args = [shell, "--no-config-file", "-c", code]
                    else:
                        code = (f'source "{repo / "private_dot_config/my-scripts/shell/productivity.sh"}"; '
                                + (expression if expression.startswith("c ") else 'l "$TARGET"'))
                        args = [shell, *(["--noprofile", "--norc"] if shell == "bash" else ["-f"]),
                                "-c", code]
                    output = self.terminal_listing(args, False, terminal_columns=160)
                    self.assertIn(b"entry-449", output)
                    self.assertNotIn(b"entry-000", output)
                    self.assertIn(b"Run ls-full or lsf", output)
                    self.assertTrue(any(len(re.findall(rb"entry-\d{3}", line)) > 1
                                        for line in output.splitlines()[:-1]), output)


class HelperOptionParsingTests(unittest.TestCase):
    def test_fast_parser_matches_argparse_known_args(self):
        import contextlib
        import importlib.machinery
        import importlib.util
        import io
        import itertools

        loader = importlib.machinery.SourceFileLoader("ls_by_name", str(SOURCE / "executable_ls-by-name"))
        spec = importlib.util.spec_from_loader("ls_by_name", loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        parser = module.helper_parser("ls-one-page", "test")
        tokens = ["--", "-r", "--reverse", "--no-pager", "-?", "--help", "-1", "-T", "-", "",
                  "dir", "--sort=name", "--rev", "-x y", "--reverse=x", "--no-pager=1"]
        for length in range(4):
            for raw in itertools.product(tokens, repeat=length):
                arguments = module.expand_short_options(list(raw))
                fast = module.parse_helper_options(arguments)
                try:
                    with contextlib.redirect_stderr(io.StringIO()):
                        expected, forwarded = parser.parse_known_args(arguments)
                except SystemExit:
                    self.assertIsNone(fast, raw)
                    continue
                self.assertIsNotNone(fast, raw)
                self.assertEqual((vars(fast[0]), fast[1]), (vars(expected), forwarded), raw)


if __name__ == "__main__":
    unittest.main()
