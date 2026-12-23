# tattoo-stencil-preflight

Zero-dependency Python 3.9+ CLI and local browser preflight tool for **203 DPI and 300 DPI thermal tattoo stencil artwork**.

Check dark ink coverage before feeding carbon transfer paper, verify effective DPI at your target print size in cm or inches, detect opaque backgrounds without an alpha channel, and calculate multi-page tile grids for **US Letter**, **US Legal**, and **ISO A4** sheets with seam overlap.

- **Local Browser Diagnostics & Tiling Calculator (no login, zero uploads, zero cookies):** https://lsustc.github.io/tattoo-stencil-preflight/
- **Field Guide (203 DPI thermal stencil pixel math & ink coverage):** https://gist.github.com/lsustc/87c9fef908e3dca237c08baddd262bd4
- **License:** MIT

## Why this exists

Most wasted thermal transfer sheets come down to four preventable geometry or pixel mistakes:

1. **Over-inked solid shadows (>30% dark coverage):** 203 DPI thermal heads heat continuously across large solid black blocks, causing carbon transfer paper to smudge or blur. Healthy stencil linework typically sits around **5% to 25%** digital dark coverage.
2. **Oversized artwork squeezed with "Fit to Page":** pieces wider or taller than one printable sheet (`~194×281 mm` on A4 or `~200×263 mm` on US Letter with `8 mm` margins) shrink silently unless split into overlapping tiles.
3. **Low effective DPI at physical print size:** a crisp-looking phone screenshot can drop well below `150 DPI` once scaled up to a `24 cm` sleeve or back piece.
4. **Opaque backgrounds & double mirroring:** non-transparent exports can carry faint gray backdrops that pick up carbon speckles, while leaving printer-driver Mirror ON for pre-mirrored files flips lettering backwards.

## Features

- **Pure Python standard library (`0` third-party packages):** parses PNG (`IHDR`, `pHYs`, `PLTE`, `tRNS`, and `zlib`-compressed `IDAT` scanlines with all five PNG filters) and JPEG (`SOF`, `JFIF` DPI) read-only.
- **Ink coverage smudge alert:** flags PNG dark-pixel coverage above `30%` with non-zero exit code `1` for scripts or batch folders; labels `5%–25%` as the healthy thermal linework window.
- **Effective DPI & physical scaling:** derives print dimensions from `--width`/`--height` (cm or inches) or embedded `pHYs`/`JFIF` DPI and flags artwork below the `150 DPI` (203 DPI head) or `200 DPI` (300 DPI head) floor.
- **Multi-page tile grid calculator:** computes portrait/landscape tile counts (`cols × rows`), printable sheet area, and `10 mm` seam overlap across `US Letter (8.5×11 in)`, `US Legal (8.5×14 in)`, and `ISO A4 (210×297 mm)`.
- **Browser Canvas preflight:** runs locally in the browser for both PNG and JPEG with two built-in one-click demo samples (heavy dark-fill smudge sample vs clean linework sample) and a 100% Actual-Size plain-paper checklist.

## Quick start

```bash
# Check a local PNG at 18 cm wide on US Letter (203 DPI thermal head)
python stencil_preflight.py artwork.png --width 18 --paper letter --dpi 203

# Check an oversized piece on ISO A4 with JSON output
python stencil_preflight.py sleeve.png --width 27 --height 32 --paper a4 --json

# Pure multi-page tiling calculation without an image file
python stencil_preflight.py --width 28 --height 20 --paper a4 --overlap-mm 10

# Print thermal DPI sheet specs or the plain-paper 100% test-print checklist
python stencil_preflight.py --spec --dpi 203
python stencil_preflight.py --checklist
```

Install locally as a console script:

```bash
pip install -e .
tattoo-stencil-preflight artwork.png --width 18 --paper letter
```

## Run tests

```bash
python -m unittest discover -s tests -v
```

## Scope, read-only boundary & honest disclaimer

- **Strictly read-only:** `tattoo-stencil-preflight` only inspects pixel coverage, alpha channels, dimensions, and sheet math. It never modifies artwork, never extracts stencil contours, and never generates or exports PNG or PDF files.
- **Digital preflight only:** all metrics are digital pixel and geometric estimates. No physical thermal printer or skin transfer test is performed. Always print a 100% Actual-Size test on plain paper and measure with a physical ruler before feeding thermal transfer sheets.

If preflight flags heavy solid shadows (>30% ink coverage) or an oversized layout that needs multi-page tiling, [Carbon Studio](https://carbon.deepfundai.com/realism-portrait-tattoo-stencil?utm_source=github) runs deterministic 1-bit stencil preparation locally in your browser (zero upload, zero cookies): free **720 px watermarked previews** and **100 mm plain-paper calibration PDFs** require no account, while clean **4K transparent 1-bit PNG** and **multi-page tiled PDF** exports are **$9.90 once for 20 exports** or **$12/month**.
