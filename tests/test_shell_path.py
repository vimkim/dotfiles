#!/usr/bin/env python3

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def render_template(path: Path) -> str:
    text = path.read_text()
    chezmoi = shutil.which("chezmoi")
    if chezmoi:
        result = subprocess.run(
            [chezmoi, "--source", str(ROOT), "execute-template"],
            input=text,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout

    # Fallback when chezmoi is unavailable in a minimal test environment.
    text = re.sub(r"\{\{\s*template\s+\"deeptutor-env\.sh\"\s+\.\s*\}\}", "", text)
    return text.replace("{{ .chezmoi.homeDir }}", "$HOME")


class ShellPathTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name) / "home"
        self.home.mkdir()
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / ".config/my-scripts/bin").mkdir(parents=True)
        (self.home / ".cargo/bin").mkdir(parents=True)

        shell_dir = self.home / ".config/my-scripts/shell"
        shell_dir.mkdir()
        shutil.copyfile(
            ROOT / "private_dot_config/my-scripts/shell/path.sh", shell_dir / "path.sh"
        )
        shutil.copyfile(ROOT / "dot_bash_profile", self.home / ".bash_profile")
        shutil.copyfile(ROOT / "dot_bashrc", self.home / ".bashrc")
        shutil.copyfile(ROOT / "dot_zshrc", self.home / ".zshrc")
        (self.home / ".profile").write_text(render_template(ROOT / "dot_profile.tmpl"))
        (self.home / ".zshenv").write_text(render_template(ROOT / "dot_zshenv.tmpl"))

        self.bash = shutil.which("bash") or "/bin/bash"
        self.sh = shutil.which("sh") or "/bin/sh"
        self.zsh = shutil.which("zsh")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def base_env(self, extra_path: list[str] | None = None) -> dict[str, str]:
        path_parts = [*(extra_path or []), "/usr/local/bin", "/usr/bin", "/bin"]
        return {
            "HOME": str(self.home),
            "ZDOTDIR": str(self.home),
            "USER": os.environ.get("USER", "tester"),
            "PATH": os.pathsep.join(path_parts),
        }

    def run_shell(
        self,
        argv: list[str],
        extra_path: list[str] | None = None,
    ) -> list[str]:
        result = subprocess.run(
            argv,
            env=self.base_env(extra_path=extra_path),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 0, f"{argv} failed: {result.stderr}")
        self.assertEqual(result.stderr, "", f"{argv} wrote stderr: {result.stderr}")
        return result.stdout.strip().split(os.pathsep)

    def test_includes_my_cubrid_bin_when_directory_exists(self) -> None:
        cubrid_bin = self.home / "my-cubrid/bin"
        cubrid_bin.mkdir(parents=True)
        local_bin = str(self.home / ".local/bin")
        cubrid_bin_str = str(cubrid_bin)

        cases: list[tuple[str, list[str], bool]] = [
            ("bash -lc", [self.bash, "-lc", 'printf "%s\n" "$PATH"'], True),
            ("bash -ic", [self.bash, "-ic", 'printf "%s\n" "$PATH"'], True),
            ("sh -lc", [self.sh, "-lc", 'printf "%s\n" "$PATH"'], True),
        ]
        if self.zsh:
            cases.append(("zsh -c", [self.zsh, "-c", 'printf "%s\n" "$PATH"'], False))
            cases.append(
                (
                    "zsh -fc source .zshrc",
                    [self.zsh, "-fc", 'source "$HOME/.zshrc" && printf "%s\n" "$PATH"'],
                    False,
                )
            )

        for label, argv, check_local_precedence in cases:
            with self.subTest(shell=label):
                entries = self.run_shell(argv)
                self.assertEqual(entries.count(cubrid_bin_str), 1, entries)
                if check_local_precedence:
                    self.assertIn(local_bin, entries)
                    self.assertLess(
                        entries.index(local_bin),
                        entries.index(cubrid_bin_str),
                        entries,
                    )

    def test_omits_my_cubrid_bin_when_directory_absent(self) -> None:
        cubrid_bin_str = str(self.home / "my-cubrid/bin")
        cases: list[tuple[str, list[str]]] = [
            ("bash -lc", [self.bash, "-lc", 'printf "%s\n" "$PATH"']),
            ("bash -ic", [self.bash, "-ic", 'printf "%s\n" "$PATH"']),
            ("sh -lc", [self.sh, "-lc", 'printf "%s\n" "$PATH"']),
        ]
        if self.zsh:
            cases.append(("zsh -c", [self.zsh, "-c", 'printf "%s\n" "$PATH"']))
            cases.append(
                (
                    "zsh -fc source .zshrc",
                    [self.zsh, "-fc", 'source "$HOME/.zshrc" && printf "%s\n" "$PATH"'],
                )
            )

        for label, argv in cases:
            with self.subTest(shell=label):
                entries = self.run_shell(argv)
                self.assertNotIn(cubrid_bin_str, entries)

    def test_deduplicates_my_cubrid_bin_when_already_on_path(self) -> None:
        cubrid_bin = self.home / "my-cubrid/bin"
        cubrid_bin.mkdir(parents=True)
        cubrid_bin_str = str(cubrid_bin)

        cases: list[tuple[str, list[str]]] = [
            ("bash -lc", [self.bash, "-lc", 'printf "%s\n" "$PATH"']),
            ("bash -ic", [self.bash, "-ic", 'printf "%s\n" "$PATH"']),
            ("sh -lc", [self.sh, "-lc", 'printf "%s\n" "$PATH"']),
        ]
        if self.zsh:
            cases.append(("zsh -c", [self.zsh, "-c", 'printf "%s\n" "$PATH"']))
            cases.append(
                (
                    "zsh -fc source .zshrc",
                    [self.zsh, "-fc", 'source "$HOME/.zshrc" && printf "%s\n" "$PATH"'],
                )
            )

        for label, argv in cases:
            with self.subTest(shell=label):
                entries = self.run_shell(argv, extra_path=[cubrid_bin_str])
                self.assertEqual(entries.count(cubrid_bin_str), 1, entries)

    def bun_cases(self) -> list[tuple[str, list[str]]]:
        show = 'printf "%s\n" "$PATH"'
        cases = [
            ("bash -lc", [self.bash, "-lc", show]),
            ("bash source .bashrc", [self.bash, "-c", f'. "$HOME/.bashrc"; {show}']),
            ("sh -lc", [self.sh, "-lc", show]),
        ]
        if self.zsh:
            cases += [
                ("zsh -lc", [self.zsh, "-lc", show]),
                (
                    "zsh -fc source .zshrc",
                    [self.zsh, "-fc", f'source "$HOME/.zshrc" && {show}'],
                ),
            ]
        if nu := shutil.which("nu"):
            env_nu = str(ROOT / "private_dot_config/nushell/env.nu")
            show_nu = "print ($env.PATH | str join (char esep))"
            cases.append(("nu env.nu", [nu, "--env-config", env_nu, "-c", show_nu]))
        return cases

    def test_bun_bin_follows_inherited_mise_shims(self) -> None:
        # omp needs mise's newer bun, so ~/.bun/bin must never shadow the shims.
        bun_bin = self.home / ".bun/bin"
        shims = self.home / ".local/share/mise/shims"
        bun_bin.mkdir(parents=True)
        shims.mkdir(parents=True)

        for label, argv in self.bun_cases():
            for inherited in ([str(shims)], [str(shims), str(bun_bin)]):
                with self.subTest(shell=label, inherited=inherited):
                    entries = self.run_shell(argv, extra_path=inherited)
                    self.assertEqual(entries.count(str(bun_bin)), 1, entries)
                    self.assertLess(
                        entries.index(str(shims)), entries.index(str(bun_bin)), entries
                    )

    def test_omits_bun_bin_when_directory_absent(self) -> None:
        for label, argv in self.bun_cases():
            with self.subTest(shell=label):
                self.assertNotIn(str(self.home / ".bun/bin"), self.run_shell(argv))

    def test_path_entries_are_unique(self) -> None:
        # Nu used to add "dir/" while other shells added "dir", and the Codex
        # installer block prepends ~/.local/bin without checking.
        local_bin = str(self.home / ".local/bin")
        # .zshrc prepends ~/vcpkg by assigning the PATH string, not the path array.
        vcpkg = self.home / "vcpkg"
        vcpkg.mkdir()
        inherited = [local_bin, f"{local_bin}/", "/usr/bin/", local_bin, str(vcpkg)]
        show = 'printf "%s\n" "$PATH"'
        cases = [
            ("bash -lc", [self.bash, "-lc", show]),
            ("bash source .bashrc", [self.bash, "-c", f'. "$HOME/.bashrc"; {show}']),
            ("sh -lc", [self.sh, "-lc", show]),
        ]
        if self.zsh:
            # .zshenv makes PATH unique for the rest of startup, .zshrc included.
            source_all = 'source "$HOME/.zshenv" && source "$HOME/.zshrc"'
            cases += [
                ("zsh -lc", [self.zsh, "-lc", show]),
                (
                    "zsh source .zshenv .zshrc",
                    [self.zsh, "-fc", f"{source_all} && {show}"],
                ),
            ]
        for label, argv in cases:
            with self.subTest(shell=label):
                entries = self.run_shell(argv, extra_path=inherited)
                normalized = [entry.rstrip("/") for entry in entries]
                self.assertEqual(len(normalized), len(set(normalized)), entries)
                self.assertIn(local_bin, entries)

    def test_nu_path_additions_have_no_trailing_slash(self) -> None:
        config = (ROOT / "private_dot_config/nushell/config.nu").read_text()
        self.assertEqual(re.findall(r"^\s*path add \S+/$", config, re.M), [])

    def test_zsh_does_not_cache_mise_activation(self) -> None:
        # `mise activate` output embeds the PATH of the shell that generated it.
        self.assertNotIn("_cached_source mise", (ROOT / "dot_zshrc").read_text())


if __name__ == "__main__":
    unittest.main()
