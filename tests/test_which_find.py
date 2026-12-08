#!/usr/bin/env python3

import importlib.machinery
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


WORKTREE_ROOT = Path(__file__).resolve().parents[1]
BIN = WORKTREE_ROOT / "private_dot_config/my-scripts/bin"
HELPER = BIN / "executable_which-find"


def load_module():
    loader = importlib.machinery.SourceFileLoader("which_find", str(HELPER))
    spec = importlib.util.spec_from_loader("which_find", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


wf = load_module()


def make_exec(path: Path, body: str = "#!/bin/sh\necho hi\n") -> Path:
    path.write_text(body)
    path.chmod(0o755)
    return path


class CollectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.a = root / "a"
        self.b = root / "b"
        self.a.mkdir()
        self.b.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def collect(self, *dirs: str) -> list:
        return list(wf.collect_executables(os.pathsep.join(dirs)))

    def test_lists_only_executable_files(self) -> None:
        make_exec(self.a / "tool")
        (self.a / "plain").write_text("x")
        (self.a / "subdir").mkdir()
        self.assertEqual(
            [(e.name, e.shadowed) for e in self.collect(str(self.a))],
            [("tool", False)],
        )

    def test_later_duplicates_are_shadowed(self) -> None:
        make_exec(self.a / "tool")
        make_exec(self.b / "tool")
        entries = self.collect(str(self.a), str(self.b))
        self.assertEqual(
            [(e.path, e.shadowed) for e in entries],
            [(str(self.a / "tool"), False), (str(self.b / "tool"), True)],
        )

    def test_repeated_empty_and_missing_dirs_are_skipped(self) -> None:
        make_exec(self.a / "tool")
        entries = self.collect(str(self.a), "", str(self.a), str(self.a / "missing"))
        self.assertEqual([e.path for e in entries], [str(self.a / "tool")])

    def test_symlinked_executable_keeps_path_on_path(self) -> None:
        make_exec(self.a / "real")
        (self.a / "alias").symlink_to("real")
        (self.a / "dangling").symlink_to("nowhere")
        entries = self.collect(str(self.a))
        self.assertEqual([e.name for e in entries], ["alias", "real"])
        self.assertEqual(
            wf.output_paths(wf.format_line(entries[0]) + "\n", resolve=True),
            [os.path.realpath(self.a / "real")],
        )


class PreviewTest(unittest.TestCase):
    def test_text_script_shows_head(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = make_exec(Path(tmp) / "s", "#!/bin/sh\necho preview-marker\n")
            self.assertIn("echo preview-marker", wf.preview(str(script)))

    def test_binary_is_not_dumped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "bin"
            binary.write_bytes(b"\x7fELF\0\0\0garbage")
            binary.chmod(0o755)
            text = wf.preview(str(binary))
            self.assertIn("(binary)", text)
            self.assertNotIn("garbage", text)


class DetectShellTest(unittest.TestCase):
    """detect_shell walks a fake /proc tree: 40 (python) <- 30 <- 20 <- 10."""

    def make_proc(self, chain: list) -> str:
        root = Path(self.tmp.name)
        for pid, comm, ppid in chain:
            (root / str(pid)).mkdir()
            (root / str(pid) / "comm").write_text(comm + "\n")
            (root / str(pid) / "stat").write_text(f"{pid} ({comm}) S {ppid} 1 1 0\n")
        return str(root)

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_skips_wrappers_up_to_the_first_shell(self) -> None:
        proc = self.make_proc([(30, "env", 20), (20, "timeout", 10), (10, "nu", 1)])
        self.assertEqual(wf.detect_shell(30, proc), ("nu", 10))

    def test_login_shell_dash_prefix_is_ignored(self) -> None:
        proc = self.make_proc([(30, "-zsh", 1)])
        self.assertEqual(wf.detect_shell(30, proc), ("zsh", 30))

    def test_first_shell_wins_even_if_unsupported(self) -> None:
        proc = self.make_proc([(30, "sh", 20), (20, "zsh", 1)])
        self.assertEqual(wf.detect_shell(30, proc), ("sh", 30))

    def test_no_shell_returns_none(self) -> None:
        proc = self.make_proc([(30, "sshd", 1)])
        self.assertIsNone(wf.detect_shell(30, proc))


def sdef(kind: str, name: str, file: str = "", line: int = 0, definition: str = ""):
    return wf.ShellDef(kind, name, file, line, definition)


class ShellEntriesTest(unittest.TestCase):
    def test_lookup_order_marks_later_kinds_shadowed(self) -> None:
        defs = [sdef("builtin", "cd"), sdef("function", "cd", "/rc", 3), sdef("alias", "cd", definition="cl")]
        entries = wf.shell_entries("bash", defs)
        self.assertEqual(
            [wf.format_line(e) for e in entries],
            ["cd\tcl\talias", "cd\t/rc:3\tfunction shadowed", "cd\tbash builtin\tbuiltin shadowed"],
        )

    def test_shell_names_shadow_path_copies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_exec(Path(tmp) / "ls")
            make_exec(Path(tmp) / "other")
            entries = list(wf.collect_executables(tmp, ["ls"]))
        self.assertEqual([(e.name, e.shadowed, e.kind) for e in entries], [("ls", True, ""), ("other", False, "")])

    def test_selection_prints_name_for_shell_entries(self) -> None:
        selected = "ll\teza -l\talias\ncd\tbash builtin\tbuiltin shadowed\nls\t/usr/bin/ls\tshadowed\n"
        self.assertEqual(wf.output_paths(selected, resolve=False), ["ll", "cd", "/usr/bin/ls"])

    def test_parse_nul_records(self) -> None:
        data = b"alias\0ll\0\0\0ls -l\0function\0f\0/rc\0007\0f () { :; }\n\0"
        self.assertEqual(
            wf.parse_nul_records(data),
            [sdef("alias", "ll", definition="ls -l"), sdef("function", "f", "/rc", 7, "f () { :; }")],
        )

    def test_fzf_preview_passes_shell_fields_only_with_defs(self) -> None:
        args = wf.parse_args(["-a"])
        self.assertNotIn("--defs", " ".join(wf.fzf_command(wf.parse_args([]), "/s")))
        self.assertIn("--preview-marks {3} --defs '/d.json'", " ".join(wf.fzf_command(args, "/s", "/d.json")))


class DefinitionIndexTest(unittest.TestCase):
    def test_sh_and_nu_definition_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc = Path(tmp) / "rc"
            rc.write_text("# c\nfoo() {\n:\n}\nfunction bar {\n:\n}\n")
            nu = Path(tmp) / "c.nu"
            nu.write_text('alias ll = ls -l\nexport def --env "go there" [] {}\ndef plain [x] {}\n')
            self.assertEqual(wf.index_definitions(str(rc), "sh"), {"function\tfoo": 2, "function\tbar": 5})
            self.assertEqual(
                wf.index_definitions(str(nu), "nu"),
                {"alias\tll": 1, "function\tgo there": 2, "function\tplain": 3},
            )


class PreviewShellTest(unittest.TestCase):
    def preview(self, shell: str, defs: list, kind: str, name: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "defs.json")
            wf.write_defs(path, shell, defs)
            return wf.preview_shell(path, kind, name)

    def test_alias_shows_expansion(self) -> None:
        self.assertIn("ll -> ls -l", self.preview("bash", [sdef("alias", "ll", definition="ls -l")], "alias", "ll"))

    def test_zsh_function_is_wrapped_with_location(self) -> None:
        text = self.preview("zsh", [sdef("function", "f", "/rc", 4, "\techo hi")], "function", "f")
        self.assertIn("/rc:4", text)
        self.assertIn("f () {\n\techo hi\n}", text)

    def test_builtin_shows_description(self) -> None:
        text = self.preview("nu", [sdef("builtin", "ls", definition="List files.")], "builtin", "ls")
        self.assertIn("List files.", text)
        self.assertIn("help ls", text)

    def test_cli_routes_shell_marks_to_shell_preview(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "defs.json")
            wf.write_defs(path, "bash", [sdef("alias", "ll", definition="ls -l")])
            result = subprocess.run(
                [sys.executable, str(HELPER), "--preview", "ls -l", "--preview-name", "ll",
                 "--preview-marks", "alias", "--defs", path],
                capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ll: bash alias", result.stdout)


RC_BODIES = {
    "bash": "alias wfalias='echo from-alias'\nwffunc() {\n  echo hi\n}\n",
    "zsh": "alias wfalias='echo from-alias'\nwffunc() {\n  echo hi\n}\n",
    "nu": "alias wfalias = echo from-alias\ndef wffunc [] {\n  echo hi\n}\n",
}


class RealCollectorTest(unittest.TestCase):
    """Run each collector against its real shell with throwaway startup files."""

    def collect(self, shell: str) -> tuple:
        binary = shutil.which(shell)
        if binary is None:
            self.skipTest(f"{shell} not installed")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        rc = {"bash": root / ".bashrc", "zsh": root / ".zshrc", "nu": root / "nushell/config.nu"}[shell]
        rc.parent.mkdir(parents=True, exist_ok=True)
        rc.write_text(RC_BODIES[shell])
        env = {"HOME": str(root), "ZDOTDIR": str(root), "XDG_CONFIG_HOME": str(root)}
        with mock.patch.dict(os.environ, env):
            found, defs = wf.collect_shell(shell, str(root))
        self.assertEqual(found, shell)
        return rc, {(d.kind, d.name): d for d in defs}

    def check(self, shell: str, builtin: str) -> None:
        rc, defs = self.collect(shell)
        self.assertIn("echo from-alias", defs[("alias", "wfalias")].definition)
        func = defs[("function", "wffunc")]
        self.assertEqual((func.file, func.line), (str(rc), 2))
        self.assertIn("echo hi", func.definition)
        self.assertIn(("builtin", builtin), defs)

    def test_bash(self) -> None:
        self.check("bash", "cd")

    def test_zsh(self) -> None:
        self.check("zsh", "whence")

    def test_nu(self) -> None:
        self.check("nu", "ls")


@unittest.skipIf(shutil.which("fzf") is None, "fzf not installed")
class FilterModeTest(unittest.TestCase):
    def run_helper(self, *args: str, path_dirs: list) -> subprocess.CompletedProcess:
        env = dict(os.environ, PATH=os.pathsep.join(path_dirs))
        return subprocess.run(
            [sys.executable, str(HELPER), *args],
            env=env, capture_output=True, text=True, check=False,
        )

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.tools = root / "tools"
        self.tools.mkdir()
        self.fzf_dir = root / "fzf"
        self.fzf_dir.mkdir()
        (self.fzf_dir / "fzf").symlink_to(shutil.which("fzf"))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_filter_prints_every_name_match(self) -> None:
        for name in ("jira-kanban", "kanban-sync", "unrelated"):
            make_exec(self.tools / name)
        result = self.run_helper("-f", "kanban", path_dirs=[str(self.tools), str(self.fzf_dir)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            sorted(result.stdout.split()),
            [str(self.tools / "jira-kanban"), str(self.tools / "kanban-sync")],
        )

    def test_name_match_ignores_directory_unless_requested(self) -> None:
        kanban_dir = Path(self.tmp.name) / "kanban"
        kanban_dir.mkdir()
        make_exec(kanban_dir / "other")
        dirs = [str(kanban_dir), str(self.fzf_dir)]
        self.assertEqual(self.run_helper("-f", "kanban", path_dirs=dirs).returncode, 1)
        result = self.run_helper("-f", "-p", "kanban", path_dirs=dirs)
        self.assertEqual(result.stdout.split(), [str(kanban_dir / "other")])

    def test_all_prints_shell_names_and_shadows_path(self) -> None:
        if shutil.which("bash") is None:
            self.skipTest("bash not installed")
        home = Path(self.tmp.name) / "home"
        home.mkdir()
        (home / ".bashrc").write_text("alias wftool='echo x'\n")
        make_exec(self.tools / "wftool")
        bash_dir = Path(self.tmp.name) / "bash"
        bash_dir.mkdir()
        (bash_dir / "bash").symlink_to(shutil.which("bash"))
        env = dict(os.environ, HOME=str(home),
                   PATH=os.pathsep.join([str(self.tools), str(self.fzf_dir), str(bash_dir)]))
        result = subprocess.run(
            [sys.executable, str(HELPER), "--shell", "bash", "-f", "^wftool$"],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split(), ["wftool", str(self.tools / "wftool")])

    def test_wh_symlink_points_at_which_find(self) -> None:
        self.assertEqual((BIN / "symlink_wh").read_text().strip(), "which-find")


if __name__ == "__main__":
    unittest.main()
