#!/usr/bin/env python3

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WRAPPER_SRC = ROOT / "private_dot_local/bin/executable_playwright-chromium"
ENV_NU_SRC = ROOT / "private_dot_config/nushell/env.nu"


def render_template(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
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
    text = re.sub(r"\{\{\s*template\s+\"deeptutor-env\.sh\"\s+\.\s*\}\}", "", text)
    return text.replace("{{ .chezmoi.homeDir }}", "$HOME")


def make_executable(path: Path, body: str = "#!/bin/sh\nexit 0\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    return path


class PlaywrightChromiumWrapperTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.wrapper = self.home / ".local/bin/playwright-chromium"
        self.wrapper.parent.mkdir(parents=True)
        shutil.copyfile(WRAPPER_SRC, self.wrapper)
        self.wrapper.chmod(0o755)
        self.cache_dir = self.home / ".cache/ms-playwright"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def base_env(self, extra_path: list[str] | None = None) -> dict[str, str]:
        path_parts = [*(extra_path or []), "/usr/local/bin", "/usr/bin", "/bin"]
        return {
            "HOME": str(self.home),
            "PATH": os.pathsep.join(path_parts),
        }

    def test_print_path_picks_highest_numeric_revision_and_ignores_non_numeric(self) -> None:
        make_executable(self.cache_dir / "chromium-999/chrome-linux64/chrome")
        make_executable(self.cache_dir / "chromium-1234/chrome-linux64/chrome")
        expected = make_executable(self.cache_dir / "chromium-1248/chrome-linux64/chrome")
        make_executable(self.cache_dir / "chromium-bad/chrome-linux64/chrome")

        result = subprocess.run(
            [str(self.wrapper), "--print-path"],
            env=self.base_env(),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(expected))

    def test_print_path_supports_chrome_linux_fallback(self) -> None:
        expected = make_executable(self.cache_dir / "chromium-1248/chrome-linux/chrome")

        result = subprocess.run(
            [str(self.wrapper), "--print-path"],
            env=self.base_env(),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(expected))

    def test_print_path_falls_back_to_path_when_cache_empty(self) -> None:
        bin_dir = self.root / "sysbin"
        expected = make_executable(bin_dir / "chromium")
        # Ensure wrapper on PATH does not shadow or loop on itself.
        result = subprocess.run(
            [str(self.wrapper), "--print-path"],
            env=self.base_env(extra_path=[str(self.wrapper.parent), str(bin_dir)]),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(expected))

    def test_missing_chromium_returns_nonzero(self) -> None:
        env = self.base_env(extra_path=[str(self.wrapper.parent)])
        print_res = subprocess.run(
            [str(self.wrapper), "--print-path"],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(print_res.returncode, 1)
        self.assertEqual(print_res.stdout, "")

        exec_res = subprocess.run(
            [str(self.wrapper), "--headless=new"],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(exec_res.returncode, 127)
        self.assertIn("no Chromium found", exec_res.stderr)

    def test_exec_forwards_argv_and_preserves_extra_fd(self) -> None:
        chrome = self.cache_dir / "chromium-1248/chrome-linux64/chrome"
        r_fd, w_fd = os.pipe()
        make_executable(
            chrome,
            body=(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                f"data = os.read({r_fd}, 64).decode('utf-8')\n"
                "print('argv=' + '|'.join(sys.argv[1:]))\n"
                "print('fd=' + data)\n"
            ),
        )
        try:
            os.write(w_fd, b"cdp-pipe-ok")
            os.close(w_fd)
            w_fd = -1
            result = subprocess.run(
                [str(self.wrapper), "--headless=new", "--remote-debugging-pipe"],
                env=self.base_env(),
                pass_fds=(r_fd,),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        finally:
            if w_fd >= 0:
                os.close(w_fd)
            os.close(r_fd)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("argv=--headless=new|--remote-debugging-pipe", result.stdout)
        self.assertIn("fd=cdp-pipe-ok", result.stdout)


class ShellEnvChromiumTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name) / "home"
        self.home.mkdir()
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / ".config/my-scripts/bin").mkdir(parents=True)
        (self.home / ".cargo/bin").mkdir(parents=True)
        (self.home / ".config/nushell").mkdir(parents=True)

        self.wrapper = self.home / ".local/bin/playwright-chromium"
        shutil.copyfile(WRAPPER_SRC, self.wrapper)
        self.wrapper.chmod(0o755)

        shutil.copyfile(ROOT / "dot_bash_profile", self.home / ".bash_profile")
        shutil.copyfile(ROOT / "dot_bashrc", self.home / ".bashrc")
        shutil.copyfile(ROOT / "dot_zshrc", self.home / ".zshrc")
        (self.home / ".profile").write_text(render_template(ROOT / "dot_profile.tmpl"), encoding="utf-8")
        (self.home / ".zshenv").write_text(render_template(ROOT / "dot_zshenv.tmpl"), encoding="utf-8")
        shutil.copyfile(ENV_NU_SRC, self.home / ".config/nushell/env.nu")
        self.empty_nu = self.home / ".config/nushell/empty.nu"
        self.empty_nu.write_text("", encoding="utf-8")

        self.bash = shutil.which("bash") or "/bin/bash"
        self.sh = shutil.which("sh") or "/bin/sh"
        self.zsh = shutil.which("zsh")
        self.nu = shutil.which("nu")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def base_env(self, overrides: dict[str, str] | None = None) -> dict[str, str]:
        env = {
            "HOME": str(self.home),
            "ZDOTDIR": str(self.home),
            "USER": os.environ.get("USER", "tester"),
            "PATH": "/usr/local/bin:/usr/bin:/bin",
        }
        if overrides:
            env.update(overrides)
        return env

    def shell_cases(self) -> list[tuple[str, list[str]]]:
        cases = [
            (
                "sh -lc",
                [self.sh, "-lc", 'printf "%s|%s\\n" "${SERVE_HTML_CHROMIUM_EXECUTABLE:-}" "${ARCHIFY_CHROME:-}"'],
            ),
            (
                "bash -lc",
                [self.bash, "-lc", 'printf "%s|%s\\n" "${SERVE_HTML_CHROMIUM_EXECUTABLE:-}" "${ARCHIFY_CHROME:-}"'],
            ),
            (
                "bash -ic",
                [self.bash, "-ic", 'printf "%s|%s\\n" "${SERVE_HTML_CHROMIUM_EXECUTABLE:-}" "${ARCHIFY_CHROME:-}"'],
            ),
        ]
        if self.zsh:
            cases.append((
                "zsh -c",
                [self.zsh, "-c", 'printf "%s|%s\\n" "${SERVE_HTML_CHROMIUM_EXECUTABLE:-}" "${ARCHIFY_CHROME:-}"'],
            ))
        if self.nu:
            cases.append((
                "nu -c",
                [
                    self.nu,
                    "--config",
                    str(self.empty_nu),
                    "--env-config",
                    str(self.home / ".config/nushell/env.nu"),
                    "-c",
                    'print $"($env.SERVE_HTML_CHROMIUM_EXECUTABLE? | default "")|($env.ARCHIFY_CHROME? | default "")"',
                ],
            ))
        return cases

    def test_sets_env_vars_when_cached_chromium_exists(self) -> None:
        make_executable(self.home / ".cache/ms-playwright/chromium-1248/chrome-linux64/chrome")
        expected = f"{self.wrapper}|{self.wrapper}"
        for label, argv in self.shell_cases():
            with self.subTest(shell=label):
                res = subprocess.run(
                    argv,
                    env=self.base_env(),
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stderr, "", f"{label} stderr: {res.stderr}")
                self.assertEqual(res.stdout.strip(), expected)

    def test_unset_and_quiet_when_cached_chromium_absent(self) -> None:
        for label, argv in self.shell_cases():
            with self.subTest(shell=label):
                res = subprocess.run(
                    argv,
                    env=self.base_env(),
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stderr, "", f"{label} stderr: {res.stderr}")
                self.assertEqual(res.stdout.strip(), "|")

    def test_preserves_existing_env_overrides(self) -> None:
        make_executable(self.home / ".cache/ms-playwright/chromium-1248/chrome-linux64/chrome")
        overrides = {
            "SERVE_HTML_CHROMIUM_EXECUTABLE": "/custom/serve-chrome",
            "ARCHIFY_CHROME": "/custom/archify-chrome",
        }
        for label, argv in self.shell_cases():
            with self.subTest(shell=label):
                res = subprocess.run(
                    argv,
                    env=self.base_env(overrides),
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stderr, "", f"{label} stderr: {res.stderr}")
                self.assertEqual(res.stdout.strip(), "/custom/serve-chrome|/custom/archify-chrome")


if __name__ == "__main__":
    unittest.main()
