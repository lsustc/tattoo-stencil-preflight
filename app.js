/* Controller for read-only tattoo-stencil-preflight browser diagnostics. */
(function () {
  "use strict";

  const SP = window.STENCIL_PREFLIGHT;
  const CI = window.CANVAS_INSPECTOR;

  const els = {
    btnHeavy: document.getElementById("btn-demo-heavy"),
    btnClean: document.getElementById("btn-demo-clean"),
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    statusBanner: document.getElementById("status-banner"),
    thumbImg: document.getElementById("thumb-img"),
    mInk: document.getElementById("m-ink"),
    mEdpi: document.getElementById("m-edpi"),
    mPx: document.getElementById("m-px"),
    mAlpha: document.getElementById("m-alpha"),
    gaugePin: document.getElementById("gauge-pin"),
    findings: document.getElementById("findings-list"),
    inWidth: document.getElementById("in-width"),
    inHeight: document.getElementById("in-height"),
    inUnit: document.getElementById("in-unit"),
    inDpi: document.getElementById("in-dpi"),
    inPaper: document.getElementById("in-paper"),
    inOrient: document.getElementById("in-orient"),
    inMargin: document.getElementById("in-margin"),
    inOverlap: document.getElementById("in-overlap"),
    tGrid: document.getElementById("t-grid"),
    tPx: document.getElementById("t-px"),
    tUsable: document.getElementById("t-usable"),
    tOrient: document.getElementById("t-orient"),
    tileSvgWrap: document.getElementById("tile-svg-wrap"),
    handoffTitle: document.getElementById("handoff-title"),
    handoffDesc: document.getElementById("handoff-desc"),
    handoffLink: document.getElementById("handoff-link"),
    checklist: document.getElementById("checklist-list")
  };

  let currentSample = null;

  function renderChecklist() {
    els.checklist.innerHTML = SP.PLAIN_PAPER_CHECKLIST.map(function (item) {
      return (
        '<li><input type="checkbox" id="chk-' + item.id + '">' +
        '<label for="chk-' + item.id + '"><strong>' + item.title + ":</strong> " + item.detail + "</label></li>"
      );
    }).join("");
  }

  function renderTileDiagram(grid, widthMm, heightMm) {
    const pad = 16;
    const svgW = 320;
    const cellW = Math.min(72, Math.floor((svgW - pad * 2) / Math.max(1, grid.cols)));
    const ratio = grid.sheetMm[1] / grid.sheetMm[0];
    const cellH = Math.max(36, Math.min(92, Math.round(cellW * ratio)));
    const gridW = cellW * grid.cols;
    const gridH = cellH * grid.rows;
    const startX = Math.round((svgW - gridW) / 2);
    const svgH = gridH + 54;

    let rects = "";
    let n = 1;
    for (let r = 0; r < grid.rows; r++) {
      for (let c = 0; c < grid.cols; c++) {
        const x = startX + c * cellW;
        const y = 14 + r * cellH;
        rects +=
          '<rect x="' + x + '" y="' + y + '" width="' + (cellW - 4) + '" height="' + (cellH - 4) +
          '" rx="3" fill="#ffffff" stroke="#57534e" stroke-width="1.2" stroke-dasharray="4 2"/>' +
          '<text x="' + (x + (cellW - 4) / 2) + '" y="' + (y + (cellH - 4) / 2 + 4) +
          '" text-anchor="middle" font-size="11" font-family="monospace" fill="#1c1917">S' + n + "</text>";
        n += 1;
      }
    }

    const cap = (widthMm / 10).toFixed(1) + " × " + (heightMm / 10).toFixed(1) + " cm → " +
      grid.cols + "×" + grid.rows + " (" + grid.totalSheets + " sheet" + (grid.totalSheets === 1 ? "" : "s") +
      ", " + grid.overlapMm + " mm overlap)";

    els.tileSvgWrap.innerHTML =
      '<svg viewBox="0 0 ' + svgW + " " + svgH + '" role="img" aria-label="Geometric tile grid diagram">' +
      rects +
      '<text x="' + (svgW / 2) + '" y="' + (svgH - 12) +
      '" text-anchor="middle" font-size="11" font-family="sans-serif" fill="#57534e">' + cap + "</text></svg>";
  }

  function updateAll() {
    const factor = els.inUnit.value === "in" ? SP.MM_PER_INCH : 10;
    const widthMm = Math.max(10, (parseFloat(els.inWidth.value) || 18) * factor);
    const heightMm = Math.max(10, (parseFloat(els.inHeight.value) || 18) * factor);
    const grid = SP.computeTileGrid({
      widthMm: widthMm,
      heightMm: heightMm,
      paper: els.inPaper.value,
      marginMm: parseFloat(els.inMargin.value),
      overlapMm: parseFloat(els.inOverlap.value),
      orientation: els.inOrient.value,
      dpi: parseInt(els.inDpi.value, 10)
    });

    els.tGrid.textContent = grid.cols + " × " + grid.rows + " (" + grid.totalSheets + " sheet" + (grid.totalSheets === 1 ? "" : "s") + ")";
    els.tPx.textContent = grid.targetPx[0] + " × " + grid.targetPx[1] + " px";
    els.tUsable.textContent = grid.usableMm[0] + " × " + grid.usableMm[1] + " mm";
    els.tOrient.textContent = grid.orientation + " · " + grid.paper.toUpperCase();
    renderTileDiagram(grid, widthMm, heightMm);

    if (!currentSample) return;
    const effX = +(currentSample.widthPx / (widthMm / SP.MM_PER_INCH)).toFixed(1);
    const effY = +(currentSample.heightPx / (heightMm / SP.MM_PER_INCH)).toFixed(1);
    const effMin = Math.min(effX, effY);
    const inkEval = SP.evaluateInkRisk(currentSample.inkPct, 30);

    els.thumbImg.src = currentSample.thumbUrl;
    els.mInk.textContent = currentSample.inkPct.toFixed(1) + "%";
    els.mEdpi.textContent = effX + " × " + effY + " DPI";
    els.mPx.textContent = currentSample.widthPx + " × " + currentSample.heightPx + " (" + currentSample.format + ")";
    els.mAlpha.textContent = currentSample.hasTransparentPixels ? "Transparent (" + currentSample.transparentPct + "%)" : "Opaque (no alpha)";
    els.gaugePin.style.left = Math.max(0, Math.min(100, currentSample.inkPct)) + "%";

    const items = [];
    items.push({ sev: inkEval.status, text: "[" + inkEval.band + "] " + inkEval.message });

    if (effMin < grid.minDpi) {
      items.push({
        sev: "fail",
        text: "Low effective DPI (" + effMin + " DPI at " + (widthMm / 10).toFixed(1) + "×" + (heightMm / 10).toFixed(1) +
          " cm) is below the " + grid.minDpi + " DPI floor for a " + grid.dpi + " DPI thermal head."
      });
    } else {
      items.push({ sev: "pass", text: "Effective resolution (" + effMin + " DPI) clears the " + grid.minDpi + " DPI floor." });
    }

    if (!currentSample.hasTransparentPixels) {
      items.push({ sev: "warn", text: currentSample.hasAlphaNote + ". Transparent 1-bit PNGs prevent stray gray backdrop dots." });
    }
    if (grid.needsTiling) {
      items.push({
        sev: "warn",
        text: "Exceeds 1 sheet on " + grid.paperLabel + ": split into " + grid.cols + "×" + grid.rows +
          " (" + grid.totalSheets + " sheets) with " + grid.overlapMm + " mm overlap instead of Fit to Page."
      });
    }

    const hasFail = items.some(function (i) { return i.sev === "fail"; });
    const hasWarn = items.some(function (i) { return i.sev === "warn"; });
    els.statusBanner.className = "status-banner " + (hasFail ? "status-fail" : hasWarn ? "status-warn" : "status-pass");
    els.statusBanner.textContent =
      (hasFail ? "FAIL — Fix before feeding thermal transfer paper: " : hasWarn ? "WARN — Review before printing: " : "PASS — Ready for plain-paper 100% test: ") +
      currentSample.name;

    els.findings.innerHTML = items.map(function (i) {
      return '<li class="f-' + i.sev + '">' + i.text + "</li>";
    }).join("");

    const overInk = inkEval.status === "fail";
    els.handoffTitle.textContent = overInk
      ? "Detected >30% solid dark ink smudge risk — convert shadows to clean 1-bit contours"
      : grid.needsTiling
        ? "Piece spans " + grid.totalSheets + " sheets — export an exact-cm tiled PDF with overlap guides"
        : "Need deterministic 1-bit stencil export or a free 100 mm calibration PDF?";
    els.handoffLink.href = overInk ? SP.HANDOFF.portraitUrl : SP.HANDOFF.workbenchUrl;
    els.handoffDesc.textContent = "Carbon Studio runs locally in your browser with zero uploads and zero cookies. " + SP.HANDOFF.disclosure;
  }

  function loadDemo(kind) {
    const demo = CI.buildDemoSample(kind);
    els.inUnit.value = "cm";
    els.inWidth.value = demo.suggestedWidthCm;
    els.inHeight.value = demo.suggestedHeightCm;
    els.inPaper.value = demo.suggestedPaper;
    currentSample = CI.inspectCanvas(demo.canvas, demo.meta, 128);
    updateAll();
  }

  function handleFile(file) {
    if (!file) return;
    CI.loadFileToCanvas(file).then(function (loaded) {
      const ratio = loaded.canvas.height / loaded.canvas.width;
      const curW = parseFloat(els.inWidth.value) || 18;
      els.inHeight.value = +(curW * ratio).toFixed(1);
      currentSample = CI.inspectCanvas(loaded.canvas, loaded.meta, 128);
      updateAll();
    }).catch(function (err) {
      els.statusBanner.className = "status-banner status-fail";
      els.statusBanner.textContent = err.message;
    });
  }

  els.btnHeavy.addEventListener("click", function () { loadDemo("heavy"); });
  els.btnClean.addEventListener("click", function () { loadDemo("clean"); });
  els.fileInput.addEventListener("change", function (e) { handleFile(e.target.files[0]); });
  els.dropzone.addEventListener("dragover", function (e) { e.preventDefault(); els.dropzone.classList.add("dragover"); });
  els.dropzone.addEventListener("dragleave", function () { els.dropzone.classList.remove("dragover"); });
  els.dropzone.addEventListener("drop", function (e) {
    e.preventDefault();
    els.dropzone.classList.remove("dragover");
    handleFile(e.dataTransfer.files[0]);
  });

  [els.inWidth, els.inHeight, els.inUnit, els.inDpi, els.inPaper, els.inOrient, els.inMargin, els.inOverlap].forEach(function (el) {
    el.addEventListener("input", updateAll);
    el.addEventListener("change", updateAll);
  });

  renderChecklist();
  loadDemo("heavy");
})();
