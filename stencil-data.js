/* Read-only thermal stencil geometry specs, tiling math, and plain-paper checklist. */
(function (global) {
  "use strict";

  const MM_PER_INCH = 25.4;

  const PAPER_SPECS = {
    letter: { code: "letter", label: "US Letter (8.5 x 11 in)", widthMm: 215.9, heightMm: 279.4 },
    legal: { code: "legal", label: "US Legal (8.5 x 14 in)", widthMm: 215.9, heightMm: 355.6 },
    a4: { code: "a4", label: "ISO A4 (210 x 297 mm)", widthMm: 210.0, heightMm: 297.0 }
  };

  const DPI_PROFILES = {
    203: { dpi: 203, label: "203 DPI (portable thermal head)", dotPitchMm: 0.1251, minDpi: 150 },
    300: { dpi: 300, label: "300 DPI (high-density thermal head)", dotPitchMm: 0.0847, minDpi: 200 }
  };

  const PLAIN_PAPER_CHECKLIST = [
    {
      id: "scale_100",
      title: "Lock print dialog to 100% Actual Size",
      detail: "Disable Fit to Page and Shrink to Printable Area so printed cm match your physical measurement."
    },
    {
      id: "ruler_check",
      title: "Measure a 100 mm bar on plain paper first",
      detail: "Verify both horizontal and vertical axes with a physical ruler before feeding thermal transfer sheets."
    },
    {
      id: "mirror_once",
      title: "Mirror once, never twice",
      detail: "If your stencil file is already mirrored for skin transfer, keep Mirror OFF inside the printer driver."
    },
    {
      id: "ink_window",
      title: "Target 5% to 25% digital dark ink coverage",
      detail: "Solid fills above 30% keep the thermal bar hot continuously and tend to smudge; hollow dark blocks or use clean contour lines."
    },
    {
      id: "battery_heat",
      title: "Keep portable battery above 50% and cool between sheets",
      detail: "Low battery voltage causes faint mid-sheet dropouts; allow short cool-down breaks on dense stencils."
    },
    {
      id: "sheet_width",
      title: "Match sheet format to your feed slot",
      detail: "Confirm whether your feed guides match ISO A4 (210 mm) or US Letter/Legal (215.9 mm) and feed square."
    },
    {
      id: "tile_back_tape",
      title: "Tape multi-page tiles on the back side only",
      detail: "Verify 10 mm overlap registration on plain paper first, then tape seams on the reverse side so carbon stays clean."
    }
  ];

  const HANDOFF = {
    portraitUrl: "https://carbon.deepfundai.com/realism-portrait-tattoo-stencil?utm_source=github",
    workbenchUrl: "https://carbon.deepfundai.com/?utm_source=github",
    disclosure: "Free 720 px watermarked previews and 100 mm calibration PDFs need no account. Clean 4K transparent 1-bit PNG and multi-page tiled PDF exports are $9.90 once (20 exports) or $12/month."
  };

  function tilesAlong(lengthMm, usableMm, overlapMm) {
    if (lengthMm <= usableMm + 1e-6) return 1;
    const step = usableMm - overlapMm;
    if (step <= 1) return 99;
    return 1 + Math.ceil((lengthMm - usableMm - 1e-9) / step);
  }

  function computeTileGrid(opts) {
    const widthMm = Math.max(1, Number(opts.widthMm) || 180);
    const heightMm = Math.max(1, Number(opts.heightMm) || 180);
    const paperKey = PAPER_SPECS[opts.paper] ? opts.paper : "letter";
    const marginMm = Math.max(0, Math.min(30, Number(opts.marginMm) || 8));
    const overlapMm = Math.max(0, Math.min(30, Number(opts.overlapMm) || 10));
    const orientation = opts.orientation || "auto";
    const dpi = DPI_PROFILES[opts.dpi] ? Number(opts.dpi) : 203;
    const spec = PAPER_SPECS[paperKey];

    const list = orientation === "auto" ? ["portrait", "landscape"] : [orientation];
    const candidates = list.map(function (orient) {
      const sw = orient === "portrait" ? spec.widthMm : spec.heightMm;
      const sh = orient === "portrait" ? spec.heightMm : spec.widthMm;
      const uw = Math.max(20, +(sw - 2 * marginMm).toFixed(1));
      const uh = Math.max(20, +(sh - 2 * marginMm).toFixed(1));
      const cols = tilesAlong(widthMm, uw, overlapMm);
      const rows = tilesAlong(heightMm, uh, overlapMm);
      const total = cols * rows;
      const seams = (cols - 1) + (rows - 1);
      return { orient, sw, sh, uw, uh, cols, rows, total, seams };
    });

    candidates.sort(function (a, b) {
      if (a.total !== b.total) return a.total - b.total;
      if (a.seams !== b.seams) return a.seams - b.seams;
      return a.orient === "portrait" ? -1 : 1;
    });

    const best = candidates[0];
    return {
      paper: paperKey,
      paperLabel: spec.label,
      orientation: best.orient,
      sheetMm: [best.sw, best.sh],
      usableMm: [best.uw, best.uh],
      marginMm: marginMm,
      overlapMm: overlapMm,
      cols: best.cols,
      rows: best.rows,
      totalSheets: best.total,
      needsTiling: best.total > 1,
      dpi: dpi,
      dotPitchMm: DPI_PROFILES[dpi].dotPitchMm,
      minDpi: DPI_PROFILES[dpi].minDpi,
      targetPx: [
        Math.round((widthMm / MM_PER_INCH) * dpi),
        Math.round((heightMm / MM_PER_INCH) * dpi)
      ]
    };
  }

  function evaluateInkRisk(inkPct, maxInkPct) {
    const limit = Number(maxInkPct) || 30;
    if (inkPct > limit) {
      return {
        status: "fail",
        band: "Smudge risk (>30% solid dark)",
        message: "Dark ink coverage is " + inkPct.toFixed(1) + "% (above " + limit + "%). Solid dark fills overheat 203 DPI thermal heads and risk carbon smudging."
      };
    }
    if (inkPct > 25) {
      return {
        status: "warn",
        band: "Heavy (25%–30%)",
        message: "Dark ink coverage is " + inkPct.toFixed(1) + "%. Borderline heavy — test on plain paper and hollow dense shadows if lines blur."
      };
    }
    if (inkPct >= 5) {
      return {
        status: "pass",
        band: "Healthy linework (5%–25%)",
        message: "Dark ink coverage is " + inkPct.toFixed(1) + "%, inside the 5%–25% thermal linework target range."
      };
    }
    return {
      status: "warn",
      band: "Very sparse (<5%)",
      message: "Dark ink coverage is " + inkPct.toFixed(1) + "%. Very light or hairline strokes may drop out on 203 DPI transfer paper."
    };
  }

  global.STENCIL_PREFLIGHT = {
    MM_PER_INCH: MM_PER_INCH,
    PAPER_SPECS: PAPER_SPECS,
    DPI_PROFILES: DPI_PROFILES,
    PLAIN_PAPER_CHECKLIST: PLAIN_PAPER_CHECKLIST,
    HANDOFF: HANDOFF,
    computeTileGrid: computeTileGrid,
    evaluateInkRisk: evaluateInkRisk
  };
})(window);
