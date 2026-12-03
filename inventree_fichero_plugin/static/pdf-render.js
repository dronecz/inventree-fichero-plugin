(function (root) {
  "use strict";

  const base = document.currentScript ? new URL(".", document.currentScript.src) : null;

  async function renderPdf(canvas, data, pdfjsBase = new URL("node_modules/pdfjs-dist/", base), bundled = false) {
    let pdfjs;
    try {
      pdfjs = await import(new URL(bundled ? "build/pdf.js" : "build/pdf.mjs", pdfjsBase));
    } catch (error) {
      throw new Error(`Could not load PDF.js: ${error.message}`);
    }
    pdfjs.GlobalWorkerOptions.workerSrc = new URL(bundled ? "build/pdf.worker.js" : "build/pdf.worker.mjs", pdfjsBase).href;
    const loadingTask = pdfjs.getDocument({
      data: new Uint8Array(data),
      standardFontDataUrl: new URL("standard_fonts/", pdfjsBase).href,
      cMapUrl: new URL("cmaps/", pdfjsBase).href,
      cMapPacked: true,
      wasmUrl: new URL("wasm/", pdfjsBase).href,
      isEvalSupported: false
    });
    try {
      const pdf = await loadingTask.promise;
      if (pdf.numPages !== 1) throw new Error("Export exactly one label: multi-page PDFs are not supported.");
      const page = await pdf.getPage(1);
      const original = page.getViewport({ scale: 1 });
      if (!Number.isFinite(original.width) || original.width <= 0 ||
          !Number.isFinite(original.height) || original.height <= 0) {
        throw new Error("Invalid label dimensions.");
      }
      const viewport = page.getViewport({ scale: 96 / original.width });
      const height = Math.max(1, Math.ceil(viewport.height));
      if (!Number.isFinite(height) || height > 65535) throw new Error("Invalid label dimensions.");
      canvas.width = 96;
      canvas.height = height;
      canvas.style.height = `${height * 2}px`;
      await page.render({ canvasContext: canvas.getContext("2d"), viewport, background: "white" }).promise;
    } finally {
      await loadingTask.destroy();
    }
  }

  root.renderFicheroPdf = renderPdf;
})(globalThis);
