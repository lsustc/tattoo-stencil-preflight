"""Thermal tattoo stencil geometry, 203/300 DPI math, and tiling specs.

Strictly read-only diagnostic calculations. Zero external dependencies.
Digital geometry and pixel preflight only — no physical printer or skin test.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

MM_PER_INCH = 25.4

PAPER_SPECS: Dict[str, Dict[str, object]] = {
    "letter": {
        "code": "letter",
        "label": "US Letter (8.5 x 11 in)",
        "width_mm": 215.9,
        "height_mm": 279.4,
    },
    "legal": {
        "code": "legal",
        "label": "US Legal (8.5 x 14 in)",
        "width_mm": 215.9,
        "height_mm": 355.6,
    },
    "a4": {
        "code": "a4",
        "label": "ISO A4 (210 x 297 mm)",
        "width_mm": 210.0,
        "height_mm": 297.0,
    },
}

DPI_PROFILES: Dict[int, Dict[str, object]] = {
    203: {
        "dpi": 203,
        "label": "203 DPI (portable thermal head)",
        "dot_pitch_mm": round(MM_PER_INCH / 203.0, 4),
        "recommended_min_dpi": 150.0,
    },
    300: {
        "dpi": 300,
        "label": "300 DPI (high-density thermal head)",
        "dot_pitch_mm": round(MM_PER_INCH / 300.0, 4),
        "recommended_min_dpi": 200.0,
    },
}

PLAIN_PAPER_CHECKLIST: List[Dict[str, str]] = [
    {
        "id": "scale_100",
        "title": "Lock print dialog to 100% Actual Size",
        "detail": "Turn off Fit to Page, Shrink to Printable Area, and borderless scaling so physical cm match the artwork.",
    },
    {
        "id": "ruler_check",
        "title": "Measure a 100 mm test bar on plain paper first",
        "detail": "Run a plain-paper calibration check and verify both X and Y axes with a physical ruler before feeding thermal carbon sheets.",
    },
    {
        "id": "mirror_once",
        "title": "Mirror once, never twice",
        "detail": "If your exported stencil file is already mirrored for transfer, keep Mirror OFF inside the printer driver to avoid flipped lettering.",
    },
    {
        "id": "ink_window",
        "title": "Keep digital dark ink in the 5% to 25% linework window",
        "detail": "Solid dark regions above 30% heat the thermal bar continuously and tend to smudge on transfer paper; hollow solid fills or use contour lines.",
    },
    {
        "id": "battery_heat",
        "title": "Keep portable thermal battery above 50% and cool between sheets",
        "detail": "Low battery voltage causes faint dropouts mid-sheet; let the thermal head cool briefly between dense prints.",
    },
    {
        "id": "sheet_width",
        "title": "Match sheet width to your thermal feed slot",
        "detail": "Confirm whether your feed slot expects A4 (210 mm) or US Letter/Legal (215.9 mm) and align the sheet square before feeding.",
    },
    {
        "id": "tile_back_tape",
        "title": "Tape multi-page tiles on the back side only",
        "detail": "When pieces exceed one sheet, align 10 mm overlap guides on plain paper first and tape the back side so the carbon face stays clean.",
    },
]


def _tiles_along(length_mm: float, usable_mm: float, overlap_mm: float) -> int:
    if length_mm <= usable_mm + 1e-6:
        return 1
    step = usable_mm - overlap_mm
    if step <= 1.0:
        raise ValueError("Overlap must be smaller than printable sheet dimension.")
    return 1 + math.ceil((length_mm - usable_mm - 1e-9) / step)


def compute_tile_grid(
    width_mm: float,
    height_mm: float,
    paper: str = "letter",
    margin_mm: float = 8.0,
    overlap_mm: float = 10.0,
    orientation: str = "auto",
    dpi: int = 203,
) -> Dict[str, object]:
    """Calculate printable tile grid and exact target pixel grid at thermal DPI."""
    if width_mm <= 0 or height_mm <= 0:
        raise ValueError("Target width and height must be positive numbers.")
    paper_key = paper.lower()
    if paper_key not in PAPER_SPECS:
        raise ValueError(f"Unsupported paper '{paper}'. Choose from: {', '.join(PAPER_SPECS)}")
    if orientation not in ("auto", "portrait", "landscape"):
        raise ValueError("Orientation must be auto, portrait, or landscape.")
    if margin_mm < 0 or overlap_mm < 0:
        raise ValueError("Margin and overlap must be non-negative.")

    spec = PAPER_SPECS[paper_key]
    pw = float(spec["width_mm"])
    ph = float(spec["height_mm"])

    candidates = []
    orient_list = ["portrait", "landscape"] if orientation == "auto" else [orientation]
    for orient in orient_list:
        sw, sh = (pw, ph) if orient == "portrait" else (ph, pw)
        uw = round(sw - 2.0 * margin_mm, 2)
        uh = round(sh - 2.0 * margin_mm, 2)
        if uw <= 10.0 or uh <= 10.0:
            raise ValueError("Margin leaves too little printable area on sheet.")
        cols = _tiles_along(width_mm, uw, overlap_mm)
        rows = _tiles_along(height_mm, uh, overlap_mm)
        total = cols * rows
        seams = (cols - 1) + (rows - 1)
        candidates.append((total, seams, 0 if orient == "portrait" else 1, orient, sw, sh, uw, uh, cols, rows))

    candidates.sort()
    total, _, _, chosen, sw, sh, uw, uh, cols, rows = candidates[0]

    target_px_w = round((width_mm / MM_PER_INCH) * dpi)
    target_px_h = round((height_mm / MM_PER_INCH) * dpi)

    return {
        "paper": paper_key,
        "paper_label": spec["label"],
        "orientation": chosen,
        "sheet_mm": [sw, sh],
        "usable_mm": [uw, uh],
        "margin_mm": round(margin_mm, 2),
        "overlap_mm": round(overlap_mm, 2),
        "cols": cols,
        "rows": rows,
        "total_sheets": total,
        "needs_tiling": total > 1,
        "seams_vertical": max(0, cols - 1),
        "seams_horizontal": max(0, rows - 1),
        "dpi": dpi,
        "dot_pitch_mm": round(MM_PER_INCH / dpi, 4),
        "target_px": [target_px_w, target_px_h],
    }


def evaluate_ink_risk(ink_pct: Optional[float], max_ink_pct: float = 30.0) -> Dict[str, object]:
    """Classify digital dark-pixel coverage for thermal transfer readability."""
    if ink_pct is None:
        return {
            "status": "info",
            "band": "not_decoded",
            "message": "Pixel ink coverage was not decoded for this format in zero-dependency CLI mode; use PNG or the local browser preflight page.",
        }
    if ink_pct > max_ink_pct:
        return {
            "status": "fail",
            "band": "over_ink_smudge_risk",
            "message": (
                f"Dark ink coverage is {ink_pct:.1f}% (above {max_ink_pct:.0f}% limit). "
                "Solid dark fills risk carbon smudging on 203 DPI thermal sheets; hollow fills or convert shading to clean contour lines."
            ),
        }
    if ink_pct > 25.0:
        return {
            "status": "warn",
            "band": "heavy_caution",
            "message": (
                f"Dark ink coverage is {ink_pct:.1f}% (between 25% and {max_ink_pct:.0f}%). "
                "Borderline heavy for portable thermal heads; test on plain paper before feeding carbon sheets."
            ),
        }
    if ink_pct >= 5.0:
        return {
            "status": "pass",
            "band": "healthy_linework",
            "message": f"Dark ink coverage is {ink_pct:.1f}% (inside the 5% to 25% healthy thermal linework range).",
        }
    return {
        "status": "warn",
        "band": "very_sparse",
        "message": f"Dark ink coverage is {ink_pct:.1f}% (below 5%). Very fine or light strokes may drop out on 203 DPI thermal transfer paper.",
    }
