/* Strictly read-only browser Canvas inspector + built-in demo generators.
 * Zero uploads, zero linework extraction, zero file exports.
 */
(function (global) {
  "use strict";

  function inspectCanvas(sourceCanvas, meta, darkThreshold) {
    const srcW = sourceCanvas.width;
    const srcH = sourceCanvas.height;
    const maxDim = 900;
    const scale = Math.min(1, maxDim / Math.max(srcW, srcH));
    const w = Math.max(1, Math.round(srcW * scale));
    const h = Math.max(1, Math.round(srcH * scale));

    const work = document.createElement("canvas");
    work.width = w;
    work.height = h;
    const ctx = work.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(sourceCanvas, 0, 0, w, h);

    const pixels = ctx.getImageData(0, 0, w, h).data;
    const total = w * h;
    const cutoff = Number(darkThreshold) || 128;
    let darkCount = 0;
    let transparentCount = 0;

    for (let i = 0; i < pixels.length; i += 4) {
      const r = pixels[i];
      const g = pixels[i + 1];
      const b = pixels[i + 2];
      const a = pixels[i + 3];
      if (a < 250) transparentCount += 1;
      const alphaNorm = a / 255;
      const luma = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      const effLuma = luma * alphaNorm + 255 * (1 - alphaNorm);
      if (effLuma < cutoff) darkCount += 1;
    }

    const thumb = document.createElement("canvas");
    const tScale = Math.min(1, 220 / Math.max(srcW, srcH));
    thumb.width = Math.max(1, Math.round(srcW * tScale));
    thumb.height = Math.max(1, Math.round(srcH * tScale));
    const tCtx = thumb.getContext("2d");
    tCtx.drawImage(sourceCanvas, 0, 0, thumb.width, thumb.height);

    const inkPct = +(darkCount / total * 100).toFixed(1);
    const transPct = +(transparentCount / total * 100).toFixed(1);
    const isJpeg = /jpe?g/i.test(meta.format || meta.name || "");

    return {
      name: meta.name || "Local artwork",
      format: isJpeg ? "JPEG" : "PNG",
      widthPx: srcW,
      heightPx: srcH,
      inkPct: inkPct,
      transparentPct: transPct,
      hasTransparentPixels: transPct >= 0.5,
      hasAlphaNote: isJpeg
        ? "No alpha channel (JPEG opaque background)"
        : transPct >= 0.5
          ? "Transparent background (" + transPct.toFixed(1) + "% alpha)"
          : "Opaque background (0% transparent pixels)",
      thumbUrl: thumb.toDataURL("image/png"),
      sourceCanvas: sourceCanvas
    };
  }

  function buildDemoSample(kind) {
    const c = document.createElement("canvas");
    if (kind === "heavy") {
      c.width = 1200;
      c.height = 1500;
      const ctx = c.getContext("2d");
      // Opaque light-gray backdrop + heavy solid dark shading blocks (~44% ink)
      ctx.fillStyle = "#ece9e2";
      ctx.fillRect(0, 0, c.width, c.height);

      ctx.fillStyle = "#111111";
      ctx.beginPath();
      ctx.ellipse(600, 560, 390, 460, 0, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = "#262626";
      ctx.fillRect(180, 960, 840, 340);

      // Subtle lighter highlight pockets inside dark silhouette
      ctx.fillStyle = "#d8d3c8";
      ctx.beginPath();
      ctx.ellipse(490, 470, 95, 60, -0.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.ellipse(720, 480, 80, 55, 0.2, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = "#181818";
      ctx.beginPath();
      ctx.arc(490, 470, 34, 0, Math.PI * 2);
      ctx.arc(720, 480, 30, 0, Math.PI * 2);
      ctx.fill();

      return {
        canvas: c,
        meta: { name: "built-in-heavy-dark-portrait.jpg", format: "JPEG" },
        suggestedWidthCm: 26,
        suggestedHeightCm: 32.5,
        suggestedPaper: "a4"
      };
    }

    // Clean transparent PNG linework sample (~11% dark coverage)
    c.width = 1200;
    c.height = 1200;
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.strokeStyle = "#111111";
    ctx.lineWidth = 18;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    // Outer geometric ring & botanical diamond linework
    ctx.beginPath();
    ctx.arc(600, 600, 470, 0, Math.PI * 2);
    ctx.stroke();

    ctx.lineWidth = 14;
    ctx.beginPath();
    ctx.arc(600, 600, 390, 0, Math.PI * 2);
    ctx.stroke();

    // Petals around center
    for (let i = 0; i < 12; i++) {
      const ang = (Math.PI * 2 * i) / 12;
      ctx.save();
      ctx.translate(600, 600);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.moveTo(0, -105);
      ctx.quadraticCurveTo(95, -245, 0, -380);
      ctx.quadraticCurveTo(-95, -245, 0, -105);
      ctx.stroke();
      ctx.restore();
    }

    ctx.beginPath();
    ctx.arc(600, 600, 105, 0, Math.PI * 2);
    ctx.stroke();

    // Inner crosshairs
    ctx.lineWidth = 12;
    for (let i = 0; i < 4; i++) {
      const ang = (Math.PI * i) / 2;
      ctx.save();
      ctx.translate(600, 600);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.moveTo(0, -470);
      ctx.lineTo(0, -540);
      ctx.stroke();
      ctx.restore();
    }

    return {
      canvas: c,
      meta: { name: "built-in-clean-linework.png", format: "PNG" },
      suggestedWidthCm: 14,
      suggestedHeightCm: 14,
      suggestedPaper: "letter"
    };
  }

  function loadFileToCanvas(file) {
    return new Promise(function (resolve, reject) {
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = function () {
        URL.revokeObjectURL(url);
        const c = document.createElement("canvas");
        c.width = img.naturalWidth || img.width;
        c.height = img.naturalHeight || img.height;
        const ctx = c.getContext("2d");
        ctx.drawImage(img, 0, 0);
        resolve({
          canvas: c,
          meta: { name: file.name, format: file.type || file.name }
        });
      };
      img.onerror = function () {
        URL.revokeObjectURL(url);
        reject(new Error("Could not decode image file. Choose a valid PNG or JPEG."));
      };
      img.src = url;
    });
  }

  global.CANVAS_INSPECTOR = {
    inspectCanvas: inspectCanvas,
    buildDemoSample: buildDemoSample,
    loadFileToCanvas: loadFileToCanvas
  };
})(window);
