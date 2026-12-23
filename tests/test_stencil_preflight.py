"""Unit tests for tattoo-stencil-preflight (zero third-party dependencies)."""

from __future__ import annotations

import io
import json
import re
import struct
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from image_probe import inspect_image
from stencil_preflight import main, run_preflight
from stencil_specs import compute_tile_grid


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def _make_png(
    width: int,
    height: int,
    rows: list[bytes],
    color_type: int = 6,
    bit_depth: int = 8,
    dpi: int | None = None,
    palette: bytes | None = None,
    trns: bytes | None = None,
    filter_type: int = 0,
) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, 0)
    chunks = [b"\x89PNG\r\n\x1a\n", _png_chunk(b"IHDR", ihdr)]
    if dpi is not None:
        ppm = round(dpi / 0.0254)
        chunks.append(_png_chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1)))
    if palette is not None:
        chunks.append(_png_chunk(b"PLTE", palette))
    if trns is not None:
        chunks.append(_png_chunk(b"tRNS", trns))

    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    encoded = bytearray()
    prev = bytes(len(rows[0]))
    for row in rows:
        encoded.append(filter_type)
        if filter_type == 0:
            encoded.extend(row)
        elif filter_type == 1:
            for i, b in enumerate(row):
                left = row[i - bpp] if i >= bpp else 0
                encoded.append((b - left) & 0xFF)
        elif filter_type == 2:
            for i, b in enumerate(row):
                encoded.append((b - prev[i]) & 0xFF)
        elif filter_type == 3:
            for i, b in enumerate(row):
                left = row[i - bpp] if i >= bpp else 0
                encoded.append((b - ((left + prev[i]) >> 1)) & 0xFF)
        elif filter_type == 4:
            for i, b in enumerate(row):
                left = row[i - bpp] if i >= bpp else 0
                up = prev[i]
                ul = prev[i - bpp] if i >= bpp else 0
                p = left + up - ul
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - ul)
                pred = left if (pa <= pb and pa <= pc) else (up if pb <= pc else ul)
                encoded.append((b - pred) & 0xFF)
        else:
            raise ValueError("Test helper supports filter 0..4")
        prev = row

    chunks.append(_png_chunk(b"IDAT", zlib.compress(bytes(encoded))))
    chunks.append(_png_chunk(b"IEND", b""))
    return b"".join(chunks)


def _make_minimal_jpeg(width: int, height: int, dpi: int = 203) -> bytes:
    jfif = b"JFIF\x00\x01\x01\x01" + struct.pack(">HHBB", dpi, dpi, 0, 0)
    app0 = b"\xff\xe0" + struct.pack(">H", len(jfif) + 2) + jfif
    sof_body = struct.pack(">BHHB", 8, height, width, 3) + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof_body) + 2) + sof_body
    return b"\xff\xd8" + app0 + sof0 + b"\xff\xd9"


class StencilPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_clean_rgba_linework_passes(self) -> None:
        w, h = 1000, 1000
        rows = []
        for y in range(h):
            row = bytearray(w * 4)
            # Draw sparse dark linework (~12% coverage) on transparent background
            if y % 8 == 0:
                for x in range(w):
                    i = x * 4
                    row[i : i + 4] = b"\x10\x10\x10\xff"
            rows.append(bytes(row))
        p = self.tmp_dir / "clean_linework.png"
        p.write_bytes(_make_png(w, h, rows, color_type=6, dpi=203))

        res = run_preflight(str(p), width=12.0, height=12.0, paper="letter", dpi=203)
        self.assertEqual(res["status"], "pass")
        self.assertEqual(res["exit_code"], 0)
        self.assertTrue(res["image"]["has_alpha_channel"])
        self.assertTrue(res["image"]["has_transparent_pixels"])
        self.assertGreaterEqual(res["image"]["ink_coverage_pct"], 10.0)
        self.assertLessEqual(res["image"]["ink_coverage_pct"], 15.0)
        self.assertFalse(res["tiling"]["needs_tiling"])

    def test_heavy_black_smudge_triggers_nonzero_exit(self) -> None:
        w, h = 1000, 1000
        dark_row = b"\x05\x05\x05" * w
        white_row = b"\xf5\xf5\xf5" * w
        rows = [dark_row if y < 480 else white_row for y in range(h)]
        p = self.tmp_dir / "heavy_dark.png"
        p.write_bytes(_make_png(w, h, rows, color_type=2, filter_type=1))

        res = run_preflight(str(p), width=12.0, height=12.0, paper="a4", dpi=203)
        self.assertEqual(res["status"], "fail")
        self.assertEqual(res["exit_code"], 1)
        codes = {item["code"] for item in res["issues"]}
        self.assertIn("over_ink_smudge_risk", codes)
        self.assertIn("no_alpha_channel", codes)
        self.assertGreater(res["image"]["ink_coverage_pct"], 45.0)
        self.assertIn("realism-portrait-tattoo-stencil?utm_source=github", res["handoff"]["url"])

    def test_low_effective_dpi_fails(self) -> None:
        w, h = 400, 400
        rows = [
            (b"\x00\x00\x00\xff" * 40 + b"\x00\x00\x00\x00" * 360)
            for _ in range(h)
        ]
        p = self.tmp_dir / "low_res.png"
        p.write_bytes(_make_png(w, h, rows, color_type=6, filter_type=2))

        res = run_preflight(str(p), width=20.0, height=20.0, paper="letter", dpi=203)
        self.assertEqual(res["status"], "fail")
        self.assertEqual(res["exit_code"], 1)
        codes = {item["code"] for item in res["issues"]}
        self.assertIn("low_effective_dpi", codes)
        self.assertLess(res["effective_dpi"][0], 60.0)

    def test_indexed_palette_png_with_trns(self) -> None:
        w, h = 100, 100
        palette = bytes([255, 255, 255, 10, 10, 10])
        trns = bytes([0, 255])  # index 0 transparent, index 1 opaque black
        rows = [bytes([1] * 20 + [0] * 80) for _ in range(h)]
        p = self.tmp_dir / "indexed.png"
        p.write_bytes(_make_png(w, h, rows, color_type=3, palette=palette, trns=trns, dpi=300))

        info = inspect_image(p)
        self.assertTrue(info["has_alpha_channel"])
        self.assertTrue(info["has_transparent_pixels"])
        self.assertAlmostEqual(info["ink_coverage_pct"], 20.0, delta=0.5)
        self.assertAlmostEqual(info["embedded_dpi_x"], 300.0, delta=0.5)

    def test_jpeg_header_dpi_and_no_alpha(self) -> None:
        p = self.tmp_dir / "sample.jpg"
        p.write_bytes(_make_minimal_jpeg(1600, 2400, dpi=203))
        info = inspect_image(p)
        self.assertEqual(info["format"], "JPEG")
        self.assertEqual(info["width_px"], 1600)
        self.assertEqual(info["height_px"], 2400)
        self.assertEqual(info["embedded_dpi_x"], 203.0)
        self.assertFalse(info["has_alpha_channel"])
        self.assertFalse(info["pixel_coverage_computed"])

    def test_tiling_grids_letter_legal_a4(self) -> None:
        # 27 x 27 cm on A4 (usable 194 x 281 mm, overlap 10 mm) -> 2 x 1 = 2 sheets
        a4 = compute_tile_grid(270.0, 270.0, paper="a4", margin_mm=8.0, overlap_mm=10.0)
        self.assertTrue(a4["needs_tiling"])
        self.assertEqual(a4["total_sheets"], 2)

        # 18 x 32 cm on US Legal (usable 199.9 x 339.6 mm) -> fits on 1 sheet
        legal = compute_tile_grid(180.0, 320.0, paper="legal", margin_mm=8.0, overlap_mm=10.0)
        self.assertFalse(legal["needs_tiling"])
        self.assertEqual(legal["total_sheets"], 1)

        # 32 x 36 cm on US Letter (usable 199.9 x 263.4 mm) -> 2 x 2 = 4 sheets
        letter = compute_tile_grid(320.0, 360.0, paper="letter", margin_mm=8.0, overlap_mm=10.0)
        self.assertEqual(letter["cols"], 2)
        self.assertEqual(letter["rows"], 2)
        self.assertEqual(letter["total_sheets"], 4)

    def test_cli_json_spec_checklist_and_invalid_exit_2(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--width", "28", "--height", "20", "--paper", "a4", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["tiling"]["paper"], "a4")
        self.assertTrue(payload["tiling"]["needs_tiling"])

        buf_spec = io.StringIO()
        with redirect_stdout(buf_spec):
            self.assertEqual(main(["--spec", "--dpi", "203"]), 0)
        self.assertIn("0.1251 mm/dot", buf_spec.getvalue())

        buf_chk = io.StringIO()
        with redirect_stdout(buf_chk):
            self.assertEqual(main(["--checklist"]), 0)
        self.assertIn("100% Actual Size", buf_chk.getvalue())

        bad = self.tmp_dir / "not_an_image.txt"
        bad.write_text("hello", encoding="utf-8")
        buf_err = io.StringIO()
        with redirect_stdout(buf_err):
            self.assertEqual(main([str(bad), "--json"]), 2)

    def test_png_average_and_paeth_filters(self) -> None:
        w, h = 120, 120
        rows = [
            (b"\x14\x14\x14" * 24 + b"\xf0\xf0\xf0" * 96)
            for _ in range(h)
        ]
        for ftype in (3, 4):
            p = self.tmp_dir / f"filter_{ftype}.png"
            p.write_bytes(_make_png(w, h, rows, color_type=2, filter_type=ftype))
            info = inspect_image(p)
            self.assertAlmostEqual(info["ink_coverage_pct"], 20.0, delta=0.5)

    def test_compliance_guardrails_zero_forbidden_terms(self) -> None:
        forbidden = [
            r"\bAI\s+art\b",
            r"\bAI\s+stencil\b",
            r"\bgenerative\b",
            r"\bneural\b",
            r"\bstencil\s*ai\b",
            r"\bstencilpro\b",
            r"\bghostline\b",
            r"\bfx\s*stencil\b",
            r"\brapidresizer\b",
            r"\bprocreate\b",
            r"\bstencil\s*stuff\b",
            r"\bphomemo\b",
            r"\bbrother\b",
            r"\bspirit\b",
            r"r/TattooArtists",
            r"[?&]source=",
            r"pages\.dev",
        ]
        for fpath in ROOT.rglob("*"):
            if fpath.is_dir() or "__pycache__" in fpath.parts or fpath.name == "test_stencil_preflight.py":
                continue
            if fpath.suffix not in {".py", ".md", ".html", ".js", ".css", ".toml"}:
                continue
            text = fpath.read_text(encoding="utf-8")
            for rx in forbidden:
                self.assertIsNone(re.search(rx, text, re.I), f"Forbidden pattern {rx} found in {fpath.name}")


if __name__ == "__main__":
    unittest.main()
