#!/usr/bin/env python3
"""Read-only CLI preflight for 203/300 DPI thermal tattoo stencil artwork.

Checks PNG/JPEG dimensions, effective DPI at target cm/in print size,
alpha/transparency presence, PNG dark-ink coverage smudge risk (>30%),
and US Letter / US Legal / A4 multi-page tile grids with overlap.

Strictly read-only: never modifies images, never generates linework, and
never exports stencils or PDFs. Zero third-party Python dependencies.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from image_probe import inspect_image
from stencil_specs import (
    DPI_PROFILES,
    MM_PER_INCH,
    PAPER_SPECS,
    PLAIN_PAPER_CHECKLIST,
    compute_tile_grid,
    evaluate_ink_risk,
)

HANDOFF_PORTRAIT_URL = "https://carbon.deepfundai.com/realism-portrait-tattoo-stencil?utm_source=github"
HANDOFF_WORKBENCH_URL = "https://carbon.deepfundai.com/?utm_source=github"


def _resolve_target_mm(
    width_val: Optional[float],
    height_val: Optional[float],
    unit: str,
    img: Optional[Dict[str, Any]],
) -> tuple[float, float, str]:
    factor = 10.0 if unit == "cm" else MM_PER_INCH
    w_mm = width_val * factor if width_val is not None else None
    h_mm = height_val * factor if height_val is not None else None

    if img is None:
        if w_mm is None or h_mm is None:
            raise ValueError("Provide an image path, or specify both --width and --height.")
        return round(w_mm, 2), round(h_mm, 2), "explicit"

    pw, ph = int(img["width_px"]), int(img["height_px"])
    if w_mm is not None and h_mm is not None:
        return round(w_mm, 2), round(h_mm, 2), "explicit"
    if w_mm is not None:
        return round(w_mm, 2), round(w_mm * (ph / pw), 2), "explicit_width_aspect"
    if h_mm is not None:
        return round(h_mm * (pw / ph), 2), round(h_mm, 2), "explicit_height_aspect"
    if img.get("embedded_dpi_x") and img.get("embedded_dpi_y"):
        ew = (pw / float(img["embedded_dpi_x"])) * MM_PER_INCH
        eh = (ph / float(img["embedded_dpi_y"])) * MM_PER_INCH
        return round(ew, 2), round(eh, 2), "embedded_dpi"
    default_w = 180.0
    return default_w, round(default_w * (ph / pw), 2), "default_18cm_width"


def run_preflight(
    image_path: Optional[str],
    width: Optional[float] = None,
    height: Optional[float] = None,
    unit: str = "cm",
    paper: str = "letter",
    dpi: int = 203,
    margin_mm: float = 8.0,
    overlap_mm: float = 10.0,
    orientation: str = "auto",
    dark_threshold: int = 128,
    max_ink_pct: float = 30.0,
    min_dpi: Optional[float] = None,
) -> Dict[str, Any]:
    img = inspect_image(image_path, dark_threshold=dark_threshold) if image_path else None
    target_w_mm, target_h_mm, size_source = _resolve_target_mm(width, height, unit, img)
    tiling = compute_tile_grid(
        width_mm=target_w_mm,
        height_mm=target_h_mm,
        paper=paper,
        margin_mm=margin_mm,
        overlap_mm=overlap_mm,
        orientation=orientation,
        dpi=dpi,
    )

    min_dpi_limit = float(min_dpi) if min_dpi is not None else float(DPI_PROFILES.get(dpi, {"recommended_min_dpi": 150.0})["recommended_min_dpi"])
    issues: List[Dict[str, str]] = []
    effective_dpi_x: Optional[float] = None
    effective_dpi_y: Optional[float] = None
    ink_eval: Optional[Dict[str, Any]] = None

    if img is not None:
        effective_dpi_x = round(int(img["width_px"]) / (target_w_mm / MM_PER_INCH), 1)
        effective_dpi_y = round(int(img["height_px"]) / (target_h_mm / MM_PER_INCH), 1)
        eff_min = min(effective_dpi_x, effective_dpi_y)
        if eff_min < min_dpi_limit:
            issues.append({
                "severity": "fail",
                "code": "low_effective_dpi",
                "message": (
                    f"Effective resolution is {effective_dpi_x:.1f} x {effective_dpi_y:.1f} DPI at "
                    f"{target_w_mm / 10:.1f} x {target_h_mm / 10:.1f} cm (below {min_dpi_limit:.0f} DPI floor for {dpi} DPI thermal heads)."
                ),
            })

        ink_eval = evaluate_ink_risk(img.get("ink_coverage_pct"), max_ink_pct=max_ink_pct)
        if ink_eval["status"] in ("fail", "warn"):
            issues.append({
                "severity": str(ink_eval["status"]),
                "code": str(ink_eval["band"]),
                "message": str(ink_eval["message"]),
            })

        if not img.get("has_alpha_channel"):
            issues.append({
                "severity": "warn",
                "code": "no_alpha_channel",
                "message": "Image has no alpha channel (opaque background). Fine for clean white backgrounds, but transparent 1-bit PNGs avoid accidental gray backdrop carbon noise.",
            })

    if tiling["needs_tiling"]:
        issues.append({
            "severity": "warn",
            "code": "multi_page_tiling_required",
            "message": (
                f"Target size ({target_w_mm / 10:.1f} x {target_h_mm / 10:.1f} cm) exceeds single-sheet printable area "
                f"({tiling['usable_mm'][0]:.1f} x {tiling['usable_mm'][1]:.1f} mm). Requires a {tiling['cols']}x{tiling['rows']} "
                f"({tiling['total_sheets']} sheets) tiled layout with {tiling['overlap_mm']:.0f} mm seam overlap."
            ),
        })

    has_fail = any(item["severity"] == "fail" for item in issues)
    has_warn = any(item["severity"] == "warn" for item in issues)
    overall = "fail" if has_fail else ("warn" if has_warn else "pass")

    handoff = None
    if has_fail or tiling["needs_tiling"] or (img is not None and not img.get("has_alpha_channel")):
        over_ink = any(i["code"] == "over_ink_smudge_risk" for i in issues)
        handoff = {
            "url": HANDOFF_PORTRAIT_URL if over_ink else HANDOFF_WORKBENCH_URL,
            "note": (
                "Need deterministic 1-bit line extraction, solid-fill hollowing, or multi-page overlapping tiled PDFs? "
                "Carbon Studio runs locally in your browser (free 720 px watermarked preview and 100 mm calibration PDF with no signup; "
                "clean 4K transparent 1-bit PNG and multi-page tiled PDF exports are $9.90 once for 20 exports or $12/month)."
            ),
        }

    return {
        "status": overall,
        "exit_code": 1 if has_fail else 0,
        "scope": "Digital pixel and geometry preflight only — no physical thermal printer or skin transfer test performed.",
        "target_mm": [target_w_mm, target_h_mm],
        "target_cm": [round(target_w_mm / 10.0, 2), round(target_h_mm / 10.0, 2)],
        "size_source": size_source,
        "effective_dpi": [effective_dpi_x, effective_dpi_y] if img else None,
        "image": img,
        "ink_evaluation": ink_eval,
        "tiling": tiling,
        "issues": issues,
        "handoff": handoff,
    }


def _print_spec(dpi: int) -> None:
    prof = DPI_PROFILES.get(dpi, DPI_PROFILES[203])
    print(f"Thermal Stencil Preflight Reference ({prof['label']})")
    print(f"Dot pitch: {prof['dot_pitch_mm']:.4f} mm/dot | Recommended floor: {prof['recommended_min_dpi']:.0f} effective DPI")
    print("Digital ink coverage zones: <5% faint/dropout risk | 5%-25% healthy linework | 25%-30% heavy | >30% carbon smudge risk")
    print("\nPaper sheet printable areas (with 8 mm safe margin per side):")
    for spec in PAPER_SPECS.values():
        uw = float(spec["width_mm"]) - 16.0
        uh = float(spec["height_mm"]) - 16.0
        px_w = round((uw / MM_PER_INCH) * dpi)
        px_h = round((uh / MM_PER_INCH) * dpi)
        print(
            f"  - {spec['label']}: {spec['width_mm']:.1f} x {spec['height_mm']:.1f} mm "
            f"| printable {uw:.1f} x {uh:.1f} mm ({px_w} x {px_h} px @ {dpi} DPI)"
        )


def _print_checklist() -> None:
    print("100% Actual-Size Plain-Paper Test-Print Checklist (Digital preflight only; verify on paper first):")
    for idx, item in enumerate(PLAIN_PAPER_CHECKLIST, 1):
        print(f"  {idx}. {item['title']}")
        print(f"     {item['detail']}")


def _print_report(report: Dict[str, Any]) -> None:
    print(f"STATUS: {report['status'].upper()} (exit={report['exit_code']})")
    print(f"Scope:  {report['scope']}")
    w_cm, h_cm = report["target_cm"]
    t = report["tiling"]
    print(f"Target: {w_cm:.2f} x {h_cm:.2f} cm ({report['target_mm'][0]:.1f} x {report['target_mm'][1]:.1f} mm) [{report['size_source']}]")
    print(
        f"Grid:   {t['cols']} x {t['rows']} ({t['total_sheets']} sheet{'s' if t['total_sheets'] != 1 else ''}) on "
        f"{t['paper_label']} ({t['orientation']}, usable {t['usable_mm'][0]:.1f}x{t['usable_mm'][1]:.1f} mm, {t['overlap_mm']:.0f} mm overlap)"
    )
    print(f"Head:   {t['dpi']} DPI ({t['dot_pitch_mm']:.4f} mm dot pitch) -> target raster {t['target_px'][0]} x {t['target_px'][1]} px")

    img = report.get("image")
    if img:
        edpi = report["effective_dpi"]
        ink_str = f"{img['ink_coverage_pct']:.1f}%" if img["ink_coverage_pct"] is not None else "n/a (header-only)"
        alpha_str = "yes" if img["has_alpha_channel"] else "no (opaque)"
        if img["has_alpha_channel"] and img["transparent_pixel_pct"] is not None:
            alpha_str += f" ({img['transparent_pixel_pct']:.1f}% transparent px)"
        print(f"Image:  {img['format']} {img['width_px']} x {img['height_px']} px | effective {edpi[0]:.1f} x {edpi[1]:.1f} DPI")
        print(f"Ink:    {ink_str} dark coverage | alpha: {alpha_str}")
        if img.get("decode_note"):
            print(f"Note:   {img['decode_note']}")

    if report["issues"]:
        print("\nFindings:")
        for item in report["issues"]:
            print(f"  [{item['severity'].upper()}] {item['code']}: {item['message']}")
    else:
        print("\nFindings: All read-only pixel and geometry checks passed.")

    if report.get("handoff"):
        print(f"\nNext step: {report['handoff']['note']}")
        print(f"  {report['handoff']['url']}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tattoo-stencil-preflight",
        description="Read-only 203/300 DPI thermal tattoo stencil ink coverage, resolution, and tiling preflight.",
    )
    p.add_argument("image", nargs="?", help="Path to a local PNG or JPEG artwork file (read-only).")
    p.add_argument("--width", "--width-cm", dest="width", type=float, default=None, help="Target physical print width (cm by default, or in with --unit in).")
    p.add_argument("--height", "--height-cm", dest="height", type=float, default=None, help="Target physical print height (cm by default, or in with --unit in).")
    p.add_argument("--unit", choices=["cm", "in"], default="cm", help="Physical unit for --width/--height (default: cm).")
    p.add_argument("--paper", choices=["letter", "legal", "a4"], default="letter", help="Thermal sheet size (default: letter).")
    p.add_argument("--dpi", type=int, choices=[203, 300], default=203, help="Thermal print head DPI (default: 203).")
    p.add_argument("--margin-mm", type=float, default=8.0, help="Non-printable safe margin per side in mm (default: 8).")
    p.add_argument("--overlap-mm", type=float, default=10.0, help="Multi-page tile seam overlap in mm (default: 10).")
    p.add_argument("--orientation", choices=["auto", "portrait", "landscape"], default="auto", help="Sheet orientation (default: auto).")
    p.add_argument("--dark-threshold", type=int, default=128, help="Luminance cutoff (0-255) counted as dark ink (default: 128).")
    p.add_argument("--max-ink-pct", type=float, default=30.0, help="Fail threshold for dark ink smudge risk percentage (default: 30).")
    p.add_argument("--min-dpi", type=float, default=None, help="Override minimum acceptable effective DPI.")
    p.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    p.add_argument("--spec", action="store_true", help="Print 203/300 DPI and sheet printable-area reference table.")
    p.add_argument("--checklist", action="store_true", help="Print 100% Actual-Size plain-paper test-print checklist.")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.spec:
        _print_spec(args.dpi)
        return 0
    if args.checklist:
        _print_checklist()
        return 0
    if not args.image and (args.width is None or args.height is None):
        parser.print_usage(sys.stderr)
        print("error: provide an image file, or both --width and --height (or --spec / --checklist).", file=sys.stderr)
        return 2

    try:
        report = run_preflight(
            image_path=args.image,
            width=args.width,
            height=args.height,
            unit=args.unit,
            paper=args.paper,
            dpi=args.dpi,
            margin_mm=args.margin_mm,
            overlap_mm=args.overlap_mm,
            orientation=args.orientation,
            dark_threshold=args.dark_threshold,
            max_ink_pct=args.max_ink_pct,
            min_dpi=args.min_dpi,
        )
    except Exception as exc:
        if args.json:
            print(json.dumps({"status": "error", "exit_code": 2, "error": str(exc)}, indent=2))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_report(report)
    return int(report["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
