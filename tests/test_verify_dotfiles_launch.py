"""Regression tests for verify-dotfiles launch under a real PTY."""
import os
from pathlib import Path
import pty
import selectors
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = ROOT / ".claude/skills/verify-dotfiles/scripts/launch"
CLEANUP = ROOT / ".claude/skills/verify-dotfiles/scripts/cleanup"


class VerifyDotfilesLaunchPtyTests(unittest.TestCase):
    def test_launch_completes_without_hanging_under_pty(self) -> None:
        with tempfile.TemporaryDirectory(prefix="test-vd-launch-", dir="/tmp") as tmp_root:
            master_fd, slave_fd = pty.openpty()
            proc = None
            output_chunks: list[bytes] = []
            run_dir: Path | None = None
            try:
                proc = subprocess.Popen(
                    [str(LAUNCH), "--source", str(ROOT), "--root", tmp_root],
                    stdin=slave_fd,
                    stdout=slave_fd,
                    stderr=slave_fd,
                    start_new_session=True,
                    close_fds=True,
                )
                os.close(slave_fd)
                slave_fd = -1

                os.set_blocking(master_fd, False)
                selector = selectors.DefaultSelector()
                selector.register(master_fd, selectors.EVENT_READ)

                deadline = time.monotonic() + 30.0
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        proc.kill()
                        proc.wait(timeout=5)
                        partial = b"".join(output_chunks).decode("utf-8", errors="replace")
                        self.fail(f"launch hung under PTY for >30s; output:\n{partial}")

                    events = selector.select(timeout=min(0.2, remaining))
                    for key, _ in events:
                        try:
                            chunk = os.read(key.fd, 4096)
                        except OSError:
                            chunk = b""
                        if chunk:
                            output_chunks.append(chunk)
                        else:
                            selector.unregister(key.fd)

                    if proc.poll() is not None:
                        # Drain any remaining buffered PTY output.
                        while True:
                            try:
                                chunk = os.read(master_fd, 4096)
                            except OSError:
                                break
                            if not chunk:
                                break
                            output_chunks.append(chunk)
                        break

                selector.close()
                output = b"".join(output_chunks).decode("utf-8", errors="replace")
                self.assertEqual(proc.returncode, 0, f"launch failed:\n{output}")

                lines = [line.strip() for line in output.splitlines() if line.strip()]
                self.assertTrue(lines, f"expected run directory on stdout/pty, got:\n{output}")
                run_dir = Path(lines[-1])
                self.assertTrue(run_dir.is_dir(), f"missing run dir {run_dir}; output:\n{output}")

                chezmoi_toml = run_dir / "home/.config/chezmoi/chezmoi.toml"
                self.assertTrue(chezmoi_toml.is_file(), f"missing {chezmoi_toml}")
                toml_text = chezmoi_toml.read_text(encoding="utf-8")
                self.assertIn("cubrid = false", toml_text)

                init_log = (run_dir / "evidence/launch-init.log").read_text(encoding="utf-8")
                self.assertNotIn("Enable the cubrid profile?", init_log)
            finally:
                if slave_fd >= 0:
                    os.close(slave_fd)
                os.close(master_fd)
                if proc is not None and proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
                if run_dir is not None and (run_dir / "run.json").exists():
                    subprocess.run([str(CLEANUP), str(run_dir)], check=False, capture_output=True)


if __name__ == "__main__":
    unittest.main()
