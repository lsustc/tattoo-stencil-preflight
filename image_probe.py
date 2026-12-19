"""Zero-dependency read-only PNG and JPEG header + PNG pixel ink probe.

Uses only Python standard library (struct, zlib, pathlib). Never modifies files.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PNG_SIG = b"\x89PNG\r\n\x1a\n"
JPEG_SOF_MARKERS = {
    0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
}


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter_scanline(
    ftype: int, raw: bytes, prev: bytes, bpp: int
) -> bytearray:
    out = bytearray(len(raw))
    if ftype == 0:
        out[:] = raw
    elif ftype == 1:
        for i, v in enumerate(raw):
            left = out[i - bpp] if i >= bpp else 0
            out[i] = (v + left) & 0xFF
    elif ftype == 2:
        for i, v in enumerate(raw):
            out[i] = (v + prev[i]) & 0xFF
    elif ftype == 3:
        for i, v in enumerate(raw):
            left = out[i - bpp] if i >= bpp else 0
            up = prev[i]
            out[i] = (v + ((left + up) >> 1)) & 0xFF
    elif ftype == 4:
        for i, v in enumerate(raw):
            left = out[i - bpp] if i >= bpp else 0
            up = prev[i]
            ul = prev[i - bpp] if i >= bpp else 0
            out[i] = (v + _paeth(left, up, ul)) & 0xFF
    else:
        raise ValueError(f"Unsupported PNG filter type: {ftype}")
    return out


def _sample_png_pixels(
    idat: bytes,
    width: int,
    height: int,
    bit_depth: int,
    color_type: int,
    palette: List[Tuple[int, int, int]],
    trns: Optional[bytes],
    dark_threshold: int,
    max_samples: int,
) -> Tuple[float, float, int]:
    channels_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    channels = channels_map.get(color_type)
    if channels is None or bit_depth not in (1, 2, 4, 8, 16):
        raise ValueError(f"Unsupported PNG color_type={color_type} bit_depth={bit_depth}")

    raw_data = zlib.decompress(idat)
    bits_per_pixel = channels * bit_depth
    row_bytes = (width * bits_per_pixel + 7) // 8
    stride_bytes = row_bytes + 1
    bpp = max(1, bits_per_pixel // 8)

    if len(raw_data) < height * stride_bytes:
        raise ValueError("Truncated PNG IDAT stream.")

    total_px = width * height
    if total_px > max_samples:
        step = max(1, int((total_px / max_samples) ** 0.5))
        if step > 1 and step % 2 == 0:
            step += 1
    else:
        step = 1

    prev = bytearray(row_bytes)
    sampled = 0
    dark_count = 0
    transparent_count = 0

    trns_gray = struct.unpack(">H", trns[:2])[0] if (color_type == 0 and trns and len(trns) >= 2) else None
    trns_rgb = struct.unpack(">HHH", trns[:6]) if (color_type == 2 and trns and len(trns) >= 6) else None

    for y in range(height):
        offset = y * stride_bytes
        ftype = raw_data[offset]
        line = _unfilter_scanline(ftype, raw_data[offset + 1 : offset + stride_bytes], prev, bpp)
        prev = line
        if y % step != 0:
            continue

        for x in range(0, width, step):
            a = 255
            if bit_depth == 8:
                idx = x * channels
                if color_type == 0:
                    r = g = b = line[idx]
                    if trns_gray is not None and r == trns_gray:
                        a = 0
                elif color_type == 2:
                    r, g, b = line[idx], line[idx + 1], line[idx + 2]
                    if trns_rgb is not None and (r, g, b) == trns_rgb:
                        a = 0
                elif color_type == 3:
                    pidx = line[idx]
                    r, g, b = palette[pidx] if pidx < len(palette) else (255, 255, 255)
                    if trns and pidx < len(trns):
                        a = trns[pidx]
                elif color_type == 4:
                    r = g = b = line[idx]
                    a = line[idx + 1]
                else:
                    r, g, b, a = line[idx], line[idx + 1], line[idx + 2], line[idx + 3]
            elif bit_depth == 16:
                idx = x * channels * 2
                if color_type == 0:
                    v16 = (line[idx] << 8) | line[idx + 1]
                    r = g = b = line[idx]
                    if trns_gray is not None and v16 == trns_gray:
                        a = 0
                elif color_type == 2:
                    r16 = (line[idx] << 8) | line[idx + 1]
                    g16 = (line[idx + 2] << 8) | line[idx + 3]
                    b16 = (line[idx + 4] << 8) | line[idx + 5]
                    r, g, b = line[idx], line[idx + 2], line[idx + 4]
                    if trns_rgb is not None and (r16, g16, b16) == trns_rgb:
                        a = 0
                elif color_type == 4:
                    r = g = b = line[idx]
                    a = line[idx + 2]
                else:
                    r, g, b, a = line[idx], line[idx + 2], line[idx + 4], line[idx + 6]
            else:
                per_byte = 8 // bit_depth
                byte_val = line[x // per_byte]
                shift = 8 - bit_depth * ((x % per_byte) + 1)
                mask = (1 << bit_depth) - 1
                val = (byte_val >> shift) & mask
                if color_type == 3:
                    r, g, b = palette[val] if val < len(palette) else (255, 255, 255)
                    if trns and val < len(trns):
                        a = trns[val]
                else:
                    scale = 255 // mask
                    r = g = b = val * scale
                    if trns_gray is not None and val == trns_gray:
                        a = 0

            if a < 250:
                transparent_count += 1
            luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
            eff_luma = luma * (a / 255.0) + 255.0 * (1.0 - a / 255.0)
            if eff_luma < dark_threshold:
                dark_count += 1
            sampled += 1

    ink_pct = round((dark_count / sampled) * 100.0, 2) if sampled else 0.0
    trans_pct = round((transparent_count / sampled) * 100.0, 2) if sampled else 0.0
    return ink_pct, trans_pct, sampled


def _inspect_png(raw: bytes, dark_threshold: int, max_samples: int) -> Dict[str, object]:
    pos = 8
    width = height = bit_depth = color_type = interlace = 0
    ihdr_found = False
    dpi_x: Optional[float] = None
    dpi_y: Optional[float] = None
    palette: List[Tuple[int, int, int]] = []
    trns: Optional[bytes] = None
    idat_parts: List[bytes] = []

    while pos + 8 <= len(raw):
        length, ctype = struct.unpack(">I4s", raw[pos : pos + 8])
        pos += 8
        cdata = raw[pos : pos + length]
        pos += length + 4  # skip CRC

        if ctype == b"IHDR" and len(cdata) >= 13:
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", cdata[:13])
            ihdr_found = True
        elif ctype == b"pHYs" and len(cdata) >= 9:
            ppu_x, ppu_y, unit = struct.unpack(">IIB", cdata[:9])
            if unit == 1 and ppu_x > 0 and ppu_y > 0:
                dpi_x = round(ppu_x * 0.0254, 1)
                dpi_y = round(ppu_y * 0.0254, 1)
        elif ctype == b"PLTE":
            palette = [(cdata[i], cdata[i + 1], cdata[i + 2]) for i in range(0, len(cdata) - 2, 3)]
        elif ctype == b"tRNS":
            trns = cdata
        elif ctype == b"IDAT":
            idat_parts.append(cdata)
        elif ctype == b"IEND":
            break

    if not ihdr_found or width <= 0 or height <= 0:
        raise ValueError("Invalid PNG: missing or malformed IHDR chunk.")

    has_alpha_channel = color_type in (4, 6) or (trns is not None)
    ink_pct: Optional[float] = None
    trans_pct: Optional[float] = None
    sampled = 0
    decode_note: Optional[str] = None

    if interlace == 0 and idat_parts:
        try:
            ink_pct, trans_pct, sampled = _sample_png_pixels(
                b"".join(idat_parts),
                width,
                height,
                bit_depth,
                color_type,
                palette,
                trns,
                dark_threshold,
                max_samples,
            )
        except Exception as exc:
            decode_note = f"PNG pixel decode skipped: {exc}"
    elif interlace != 0:
        decode_note = "Adam7 interlaced PNG pixel sampling skipped in zero-dependency CLI; use the browser Canvas inspector for exact coverage."

    return {
        "format": "PNG",
        "width_px": width,
        "height_px": height,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "interlaced": interlace != 0,
        "embedded_dpi_x": dpi_x,
        "embedded_dpi_y": dpi_y,
        "has_alpha_channel": has_alpha_channel,
        "has_transparent_pixels": bool(trans_pct is not None and trans_pct >= 0.5),
        "transparent_pixel_pct": trans_pct,
        "ink_coverage_pct": ink_pct,
        "pixel_coverage_computed": ink_pct is not None,
        "pixels_sampled": sampled,
        "decode_note": decode_note,
    }


def _inspect_jpeg(raw: bytes) -> Dict[str, object]:
    pos = 2
    width = height = components = 0
    dpi_x: Optional[float] = None
    dpi_y: Optional[float] = None

    while pos + 4 <= len(raw):
        if raw[pos] != 0xFF:
            pos += 1
            continue
        while pos < len(raw) and raw[pos] == 0xFF:
            pos += 1
        if pos >= len(raw):
            break
        marker = raw[pos]
        pos += 1
        if marker in (0xD9, 0xDA):  # EOI or SOS
            break
        if marker == 0x01 or (0xD0 <= marker <= 0xD7):
            continue
        if pos + 2 > len(raw):
            break
        seg_len = struct.unpack(">H", raw[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > len(raw):
            break
        seg = raw[pos + 2 : pos + seg_len]
        pos += seg_len

        if marker == 0xE0 and len(seg) >= 12 and seg[:5] == b"JFIF\x00":
            units = seg[7]
            xd, yd = struct.unpack(">HH", seg[8:12])
            if units == 1 and xd > 0 and yd > 0:
                dpi_x, dpi_y = float(xd), float(yd)
            elif units == 2 and xd > 0 and yd > 0:
                dpi_x, dpi_y = round(xd * 2.54, 1), round(yd * 2.54, 1)
        elif marker in JPEG_SOF_MARKERS and len(seg) >= 6:
            height, width, components = struct.unpack(">HHB", seg[1:6])

    if width <= 0 or height <= 0:
        raise ValueError("Invalid JPEG: missing SOF dimensions.")

    return {
        "format": "JPEG",
        "width_px": width,
        "height_px": height,
        "bit_depth": 8,
        "color_type": components,
        "interlaced": False,
        "embedded_dpi_x": dpi_x,
        "embedded_dpi_y": dpi_y,
        "has_alpha_channel": False,
        "has_transparent_pixels": False,
        "transparent_pixel_pct": 0.0,
        "ink_coverage_pct": None,
        "pixel_coverage_computed": False,
        "pixels_sampled": 0,
        "decode_note": "JPEG does not support transparent alpha backgrounds; zero-dependency CLI reads geometry/DPI headers only (use PNG or the browser Canvas page for local JPEG ink coverage).",
    }


def inspect_image(
    path: str | Path, dark_threshold: int = 128, max_samples: int = 1200000
) -> Dict[str, object]:
    """Read-only inspect PNG or JPEG dimensions, embedded DPI, alpha, and PNG ink coverage."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p}")
    raw = p.read_bytes()
    if raw.startswith(PNG_SIG):
        info = _inspect_png(raw, dark_threshold=dark_threshold, max_samples=max_samples)
    elif raw.startswith(b"\xff\xd8"):
        info = _inspect_jpeg(raw)
    else:
        raise ValueError("Unsupported file format. Only PNG and JPEG images are supported.")
    info["file"] = str(p)
    info["bytes"] = len(raw)
    return info
