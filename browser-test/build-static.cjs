"use strict";

// Regenerate the distributable plugin assets from the pinned browser-test dependencies.
const fs = require("node:fs");
const path = require("node:path");

const root = __dirname;
const target = path.join(root, "..", "inventree_fichero_plugin", "static");
const pdfjs = path.join(root, "node_modules", "pdfjs-dist");

for (const name of ["fichero.js", "inventree-api.js", "pdf-render.js"]) {
  fs.copyFileSync(path.join(root, name), path.join(target, name));
}
fs.mkdirSync(path.join(target, "pdfjs", "build"), { recursive: true });
for (const [source, dest] of [["pdf.min.mjs", "pdf.js"], ["pdf.worker.min.mjs", "pdf.worker.js"]]) {
  fs.copyFileSync(path.join(pdfjs, "build", source), path.join(target, "pdfjs", "build", dest));
}
fs.copyFileSync(path.join(pdfjs, "LICENSE"), path.join(target, "pdfjs", "LICENSE"));
for (const dir of ["standard_fonts", "cmaps", "wasm"]) {
  fs.cpSync(path.join(pdfjs, dir), path.join(target, "pdfjs", dir), { recursive: true });
}
