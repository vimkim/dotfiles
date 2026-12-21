"""Check that Bash and Zsh carry the Nushell shortcuts and their shared scripts."""

import base64
from importlib.machinery import SourceFileLoader
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "private_dot_config/my-scripts"
SOURCE = SCRIPTS / "shell/productivity.sh"

# Names from nushell/alias.nu that productivity.sh defines for both shells.
SHARED_NAMES = """
activate dea cla cyo cds docs jira dp fca lf he dv dn chzdiff chezdiff gfpa glp
glpr grbpr gh_auth_login ghcf ghcu ghmy ghpd ghpr ghrr ji ni xe nn je ne nie nae
n1 n2 n3 n4 n5 n6 n7 n8 n9 nb nbr ncb nd ns np nt ta tsn zs zn zv ii battery caps
caps_reset crc e fm fmake hg hc-tui lzpu mdsf my-cargo-install perf-enable pf ppath re
rgf starbucks_archlinux ts w wa
""".split()


def load_dashboard():
    path = SCRIPTS / "bin/executable_gh-pr-dashboard"
    loader = SourceFileLoader("gh_pr_dashboard", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


class NuParityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()

    def fake(self, name, body):
        target = self.bin / name
        target.write_text("#!/bin/sh\n" + body)
        target.chmod(0o755)

    def test_both_shells_define_every_shared_name(self):
        for shell in [s for s in ("bash", "zsh") if shutil.which(s)]:
            with self.subTest(shell=shell):
                prefix = ["--noprofile", "--norc"] if shell == "bash" else ["-f"]
                lookup = "type" if shell == "bash" else "whence"
                code = ('source "$PRODUCTIVITY_SOURCE"; for name in $NAMES; do '
                        f'{lookup} "$name" >/dev/null 2>&1 || echo "$name"; done')
                if shell == "bash":
                    code = "shopt -s expand_aliases; " + code
                else:
                    code = "setopt sh_word_split; " + code
                result = subprocess.run(
                    [shell, *prefix, "-c", code], capture_output=True, text=True, timeout=10,
                    env={**os.environ, "PRODUCTIVITY_SOURCE": str(SOURCE),
                         "NAMES": " ".join(SHARED_NAMES)})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.split(), [])

    def test_dashboard_orders_actionable_states_first_then_oldest(self):
        dashboard = load_dashboard()

        def node(number, updated, draft=False, decision=None):
            return {"number": number, "title": f"t{number}", "isDraft": draft,
                    "reviewDecision": decision, "updatedAt": updated + "T00:00:00Z",
                    "repository": {"nameWithOwner": "o/r"}}

        rows = dashboard.dashboard_rows([
            node(1, "2026-01-01", draft=True),
            node(2, "2026-01-02"),
            node(3, "2026-01-03", decision="APPROVED"),
            node(4, "2026-01-01", decision="CHANGES_REQUESTED"),
            node(5, "2026-01-05"),
        ])
        self.assertEqual([row["pr"] for row in rows], ["#4", "#3", "#2", "#5", "#1"])
        self.assertEqual(rows[3]["state"], "PENDING")
        self.assertEqual(rows[3]["updated"], "2026-01-05")
        table = dashboard.format_table(rows).splitlines()
        self.assertTrue(table[0].startswith("repo"))
        self.assertTrue(table[1].endswith("t4"))
        self.assertEqual(dashboard.format_table([]), "No open pull requests.")

    def _clip_env(self, **overrides):
        stripped = {
            "SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY",
            "DISPLAY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE", "WSL_DISTRO_NAME",
        }
        env = {k: v for k, v in os.environ.items() if k not in stripped}
        env.update(overrides)
        return env

    def _run_clip(self, text="hello\n", **env_overrides):
        return subprocess.run(
            ["bash", str(SCRIPTS / "bin/executable_clip")],
            input=text,
            capture_output=True,
            text=True,
            timeout=10,
            env=self._clip_env(**env_overrides),
        )

    def test_clip_uses_osc52_over_ssh(self):
        payload = base64.b64encode(b"hello\n").decode()
        for var in ("SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY"):
            with self.subTest(var=var):
                result = self._run_clip(**{var: "1 2 3 4" if var != "SSH_TTY" else "/dev/pts/0"})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, f"\033]52;c;{payload}\a")

    def test_clip_uses_osc52_when_headless_even_if_xclip_exists(self):
        marker = self.root / "xclip-called"
        self.fake("xclip", f'touch "{marker}"; echo "xclip should not run" >&2; exit 99\n')
        result = self._run_clip(PATH=f"{self.bin}:{os.environ['PATH']}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(marker.exists())
        payload = base64.b64encode(b"hello\n").decode()
        self.assertEqual(result.stdout, f"\033]52;c;{payload}\a")

    def test_clip_uses_osc52_for_forwarded_x11_display(self):
        marker = self.root / "xclip-called"
        self.fake("xclip", f'touch "{marker}"; echo "xclip should not run" >&2; exit 99\n')
        result = self._run_clip(DISPLAY="localhost:10.0", PATH=f"{self.bin}:{os.environ['PATH']}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(marker.exists())
        payload = base64.b64encode(b"hello\n").decode()
        self.assertEqual(result.stdout, f"\033]52;c;{payload}\a")

    def test_clip_uses_xclip_on_local_x11_display(self):
        log = self.root / "xclip.log"
        self.fake("xclip", f'printf "args:%s\\n" "$*" > "{log}"; cat >> "{log}"\n')
        result = self._run_clip(text="copied text", DISPLAY=":0", PATH=f"{self.bin}:{os.environ['PATH']}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(log.read_text(), "args:-selection clipboard\ncopied text")

    def test_clip_uses_wl_copy_on_wayland(self):
        log = self.root / "wl-copy.log"
        self.fake("wl-copy", f'printf "args:%s\\n" "$*" > "{log}"; cat >> "{log}"\n')
        result = self._run_clip(text="wayland text", WAYLAND_DISPLAY="wayland-0", PATH=f"{self.bin}:{os.environ['PATH']}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(log.read_text(), "args:\nwayland text")

    def test_zellij_new_picks_layout_and_names_a_fresh_session(self):
        home = self.root / "home"
        layouts = home / ".config/zellij/layouts"
        layouts.mkdir(parents=True)
        (layouts / "vtabs.kdl").write_text("")
        self.fake("fzf", "cat >/dev/null; echo vtabs\n")
        self.fake("zellij", 'printf "%s\\n" "$@"\n')
        env = {**os.environ, "HOME": str(home), "PATH": f"{self.bin}:{os.environ['PATH']}"}
        script = str(SCRIPTS / "bin/executable_zellij-new")
        named = subprocess.run(["bash", script, "work"], capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(named.stdout.split(), ["-s", "work", "--new-session-with-layout", "vtabs"])
        unnamed = subprocess.run(["bash", script], capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(unnamed.stdout.split(), ["--layout", "vtabs"])


if __name__ == "__main__":
    unittest.main()
