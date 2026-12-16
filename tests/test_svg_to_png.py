"""Unit and live-Chromium integration tests for private_dot_local/bin/executable_svg-to-png."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
SVG_TO_PNG_PATH = ROOT / "private_dot_local/bin/executable_svg-to-png"


def load_module():
    loader = importlib.machinery.SourceFileLoader("svg_to_png", str(SVG_TO_PNG_PATH))
    spec = importlib.util.spec_from_loader("svg_to_png", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def decode_png_ihdr_and_center_pixel(png_bytes: bytes) -> tuple[int, int, tuple[int, ...]]:
    """Verify PNG signature and return (width, height, center_pixel_channels)."""
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n", "invalid PNG signature"
    pos = 8
    width = height = bit_depth = color_type = None
    idat_parts: list[bytes] = []
    while pos < len(png_bytes):
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        ctype = png_bytes[pos + 4 : pos + 8]
        cdata = png_bytes[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", cdata)
            assert interlace == 0, "interlaced PNG unsupported in test decoder"
        elif ctype == b"IDAT":
            idat_parts.append(cdata)
        elif ctype == b"IEND":
            break
    assert width and height and bit_depth == 8
    bpp = {2: 3, 6: 4}[color_type]  # RGB or RGBA
    raw = zlib.decompress(b"".join(idat_parts))
    stride = width * bpp
    prev = bytearray(stride)
    rows: list[bytes] = []
    offset = 0
    for _ in range(height):
        flt = raw[offset]
        offset += 1
        scan = bytearray(raw[offset : offset + stride])
        offset += stride
        if flt == 0:
            pass
        elif flt == 1:
            for i in range(bpp, stride):
                scan[i] = (scan[i] + scan[i - bpp]) & 0xFF
        elif flt == 2:
            for i in range(stride):
                scan[i] = (scan[i] + prev[i]) & 0xFF
        elif flt == 3:
            for i in range(stride):
                left = scan[i - bpp] if i >= bpp else 0
                scan[i] = (scan[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif flt == 4:
            for i in range(stride):
                a = scan[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                scan[i] = (scan[i] + pr) & 0xFF
        else:
            raise AssertionError(f"unsupported PNG filter {flt}")
        rows.append(bytes(scan))
        prev = scan
    cy, cx = height // 2, width // 2
    pixel = tuple(rows[cy][cx * bpp : (cx + 1) * bpp])
    return width, height, pixel


class SvgToPngUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = load_module()

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parse_dimensions_prefers_viewbox_and_handles_commas_and_floats(self) -> None:
        svg = self.root / "vb.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="10, 20, 320.2, 180"></svg>', encoding="utf-8")
        self.assertEqual(self.mod.resolve_dimensions(svg, None, None), (321, 180))

    def test_parse_dimensions_falls_back_to_width_height_with_px(self) -> None:
        svg = self.root / "attr.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="400px" height="250px"></svg>', encoding="utf-8")
        self.assertEqual(self.mod.resolve_dimensions(svg, None, None), (400, 250))

    def test_single_dimension_override_preserves_aspect_ratio(self) -> None:
        svg = self.root / "ratio.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"></svg>', encoding="utf-8")
        self.assertEqual(self.mod.resolve_dimensions(svg, 400, None), (400, 200))
        self.assertEqual(self.mod.resolve_dimensions(svg, None, 50), (100, 50))

    def test_missing_dimensions_raises_clear_error(self) -> None:
        svg = self.root / "nodim.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect width="10" height="10"/></svg>', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "could not determine SVG dimensions"):
            self.mod.resolve_dimensions(svg, None, None)

    def test_fake_chrome_receives_exact_flags_and_respects_archify_chrome_env(self) -> None:
        args_log = self.root / "chrome-args.log"
        cdp_log = self.root / "chrome-cdp.json"
        fake_chrome = self.root / "fake-chrome"
        fake_chrome.write_text(
            f"""#!/usr/bin/env python3
import base64, json, os, pathlib, sys

pathlib.Path({str(args_log)!r}).write_text("\\n".join(sys.argv[1:]) + "\\n", encoding="utf-8")
commands = []
buf = bytearray()

def send(obj):
    wire = json.dumps(obj).encode("utf-8") + b"\\x00"
    os.write(4, wire)

while True:
    while b"\\x00" not in buf:
        chunk = os.read(3, 4096)
        if not chunk:
            raise SystemExit(0)
        buf.extend(chunk)
    idx = buf.index(b"\\x00")
    raw = bytes(buf[:idx])
    del buf[: idx + 1]
    msg = json.loads(raw.decode("utf-8"))
    commands.append(msg)
    pathlib.Path({str(cdp_log)!r}).write_text(json.dumps(commands), encoding="utf-8")

    mid = msg["id"]
    method = msg["method"]
    if method == "Target.getTargets":
        send({{"id": mid, "result": {{"targetInfos": [{{"targetId": "page-1", "type": "page"}}]}}}})
    elif method == "Target.attachToTarget":
        send({{"id": mid, "result": {{"sessionId": "sess-1"}}}})
    elif method == "Page.navigate":
        send({{"id": mid, "result": {{}}}})
        send({{"method": "Page.loadEventFired", "sessionId": "sess-1", "params": {{}}}})
    elif method == "Page.captureScreenshot":
        payload = base64.b64encode(b"\\x89PNG\\r\\n\\x1a\\nfake").decode("ascii")
        send({{"id": mid, "result": {{"data": payload}}}})
    elif method == "Browser.close":
        send({{"id": mid, "result": {{}}}})
        break
    else:
        send({{"id": mid, "result": {{}}}})
""",
            encoding="utf-8",
        )
        fake_chrome.chmod(0o755)

        svg = self.root / "box.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 160"></svg>', encoding="utf-8")
        out_png = self.root / "out/box.png"

        env = {
            "HOME": str(self.root / "empty-home"),
            "PATH": "/usr/bin:/bin",
            "ARCHIFY_CHROME": str(fake_chrome),
        }
        res = subprocess.run(
            [str(SVG_TO_PNG_PATH), str(svg), str(out_png), "--scale", "2"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(out_png.is_file())
        self.assertTrue(out_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

        recorded = args_log.read_text(encoding="utf-8").splitlines()
        self.assertIn("--headless=new", recorded)
        self.assertIn("--remote-debugging-pipe", recorded)

        import json
        cdp_calls = json.loads(cdp_log.read_text(encoding="utf-8"))
        metrics = next(c["params"] for c in cdp_calls if c["method"] == "Emulation.setDeviceMetricsOverride")
        self.assertEqual(metrics["width"], 320)
        self.assertEqual(metrics["height"], 160)
        self.assertEqual(metrics["deviceScaleFactor"], 2.0)
        bg = next(c["params"] for c in cdp_calls if c["method"] == "Emulation.setDefaultBackgroundColorOverride")
        self.assertEqual(bg["color"], {"r": 0, "g": 0, "b": 0, "a": 0.0})


class SvgToPngLiveChromiumTests(unittest.TestCase):
    def test_renders_css_variable_svg_without_black_boxes(self) -> None:
        chrome = os.environ.get("ARCHIFY_CHROME") or str(Path.home() / ".local/bin/playwright-chromium")
        if not (Path(chrome).is_file() and os.access(chrome, os.X_OK)):
            self.skipTest("playwright-chromium not available on host")
        if shutil.which("python3") is None:
            self.skipTest("python3 unavailable")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            svg = tmp / "archify-style.svg"
            svg.write_text(
                """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">
  <style>
    :root { --card-bg: #3b82f6; --card-stroke: #1d4ed8; }
    rect { fill: var(--card-bg); stroke: var(--card-stroke); stroke-width: 4; }
  </style>
  <rect x="0" y="0" width="200" height="100" />
</svg>
""",
                encoding="utf-8",
            )
            out_png = tmp / "archify-style.png"
            res = subprocess.run(
                [str(SVG_TO_PNG_PATH), str(svg), str(out_png)],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"stderr:\n{res.stderr}")
            width, height, pixel = decode_png_ihdr_and_center_pixel(out_png.read_bytes())
            self.assertEqual((width, height), (200, 100))
            # Center pixel must be #3b82f6 (59, 130, 246), NOT solid black (0, 0, 0).
            r, g, b = pixel[:3]
            self.assertGreater(b, 200, f"expected blue pixel from var(--card-bg), got {pixel}")
            self.assertLess(r, 90, f"unexpected pixel {pixel}")
            self.assertTrue(90 <= g <= 165, f"unexpected pixel {pixel}")


if __name__ == "__main__":
    unittest.main()
