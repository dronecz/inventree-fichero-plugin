(function (root) {
  "use strict";

  const base = new URL(".", document.currentScript.src);

  async function renderPdf(canvas, data) {
    let pdfjs;
    try {
      pdfjs = await import(new URL("node_modules/pdfjs-dist/build/pdf.mjs", base));
    } catch (error) {
      throw new Error(`Could not load PDF.js. Install the browser-test dependencies: ${error.message}`);
    }
    pdfjs.GlobalWorkerOptions.workerSrc = new URL("node_modules/pdfjs-dist/build/pdf.worker.mjs", base).href;
    const loadingTask = pdfjs.getDocument({
      data: new Uint8Array(data),
      standardFontDataUrl: new URL("node_modules/pdfjs-dist/standard_fonts/", base).href,
      cMapUrl: new URL("node_modules/pdfjs-dist/cmaps/", base).href,
      cMapPacked: true,
      wasmUrl: new URL("node_modules/pdfjs-dist/wasm/", base).href,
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
