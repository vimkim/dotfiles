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

    def test_wh_symlink_points_at_which_find(self) -> None:
        self.assertEqual((BIN / "symlink_wh").read_text().strip(), "which-find")


if __name__ == "__main__":
    unittest.main()
