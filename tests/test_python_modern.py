"""Run with python3 -m unittest discover -s tests -p test_python_modern.py."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SHIM = Path(__file__).resolve().parents[1] / "private_dot_config/my-scripts/bin/executable_python-modern"
PROBE = "import sys; print(sys.executable)"


class PythonModernTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.cache = self.root / "cache/python-modern/interpreter"
        self.uv_log = self.root / "uv.log"
        self.env = {
            "PATH": f"{self.bin}{os.pathsep}/usr/bin{os.pathsep}/bin",
            "HOME": str(self.root),
            "XDG_CACHE_HOME": str(self.root / "cache"),
        }

    def fake_uv(self, answer):
        uv = self.bin / "uv"
        uv.write_text(f'#!/bin/sh\necho "$*" >> "{self.uv_log}"\necho "{answer}"\n')
        uv.chmod(0o755)

    def run_shim(self):
        result = subprocess.run([str(SHIM), "-c", PROBE], env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def uv_calls(self):
        return self.uv_log.read_text().splitlines() if self.uv_log.exists() else []

    def test_resolves_once_then_reuses_the_cached_interpreter(self):
        self.fake_uv(sys.executable)
        self.assertEqual(self.run_shim(), sys.executable)
        self.assertEqual(self.cache.read_text(), sys.executable + "\n")
        self.assertEqual(self.run_shim(), sys.executable)
        self.assertEqual(self.uv_calls(), ["python find --no-project >=3.12"])

    def test_stale_cache_is_resolved_again(self):
        self.fake_uv(sys.executable)
        self.cache.parent.mkdir(parents=True)
        self.cache.write_text(str(self.root / "removed/python3") + "\n")
        self.assertEqual(self.run_shim(), sys.executable)
        self.assertEqual(self.cache.read_text(), sys.executable + "\n")
        self.assertEqual(len(self.uv_calls()), 1)

    def test_falls_back_to_python3_without_uv(self):
        (self.bin / "python3").symlink_to(sys.executable)
        self.assertEqual(os.path.realpath(self.run_shim()), os.path.realpath(sys.executable))
        self.assertFalse(self.cache.exists())


if __name__ == "__main__":
    unittest.main()
