"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function apiWith(fetch) {
  const context = {
    window: { location: { origin: "http://localhost:8765" } },
    document: { cookie: "csrftoken=token" },
    fetch, URL, Date, Promise, setTimeout: fn => fn()
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "inventree-api.js"), "utf8"), context);
  return context.InvenTreeBrowserLabels;
}

function response(data, ok = true) {
  return {
    ok, status: ok ? 200 : 403,
    json: async () => data,
    text: async () => String(data),
    arrayBuffer: async () => new Uint8Array([37, 80, 68, 70]).buffer
  };
}

test("generates one label, polls the job and fetches its local PDF", async () => {
  const calls = [];
  const api = apiWith(async (url, options) => {
    calls.push([String(url), options]);
    if (String(url).startsWith("/api/label/print/")) return response({ pk: 12, complete: false });
    if (String(url).startsWith("/api/data-output/")) return response({ complete: true, output: "http://inventree:8080/media/label.pdf" });
    if (String(url) === "/__fichero__/config") return response({ targetOrigin: "http://inventree:8080" });
    if (String(url) === "/media/label.pdf") return response({});
    throw new Error(`Unexpected request: ${url}`);
  });
  const output = await api.generate("3", "11");
  assert.equal(output, "http://inventree:8080/media/label.pdf");
  assert.equal(calls[0][1].headers["X-CSRFToken"], "token");
  assert.deepEqual(JSON.parse(calls[0][1].body), { template: 3, items: [11] });
  assert.equal((await api.pdfBytes(output)).byteLength, 4);
  assert.equal(calls[3][0], "/media/label.pdf");
});

test("rejects failed jobs and external output URLs", async () => {
  const api = apiWith(async url => {
    if (String(url) === "/api/label/print/") return response({ errors: { error: "render failed" } });
    if (String(url) === "/__fichero__/config") return response({ targetOrigin: "http://inventree:8080" });
    throw new Error(`Unexpected request: ${url}`);
  });
  await assert.rejects(api.generate(3, 11), /render failed/);
  await assert.rejects(api.pdfBytes("https://elsewhere.example/media/label.pdf"), /outside/);
});

test("downloads same-origin PDFs directly without a companion", async () => {
  const calls = [];
  const api = apiWith(async url => {
    calls.push(String(url));
    if (String(url) === "/media/label.pdf") return response({});
    throw new Error(`Unexpected request: ${url}`);
  });
  assert.equal((await api.pdfBytes("/media/label.pdf", "http://localhost:8765")).byteLength, 4);
  assert.deepEqual(calls, ["/media/label.pdf"]);
  await assert.rejects(api.pdfBytes("https://elsewhere.example/media/label.pdf", "http://localhost:8765"), /outside/);
  await assert.rejects(api.pdfBytes("/other/label.pdf", "http://localhost:8765"), /outside/);
});

test("follows template pagination through the companion", async () => {
  const calls = [];
  const api = apiWith(async url => {
    calls.push(String(url));
    if (calls.length === 1) return response({ results: [{ pk: 1 }], next: "http://inventree:8080/api/label/template/?page=2" });
    return response({ results: [{ pk: 2 }], next: null });
  });
  const templates = await api.templates("part", 11);
  assert.equal(templates.length, 2);
  assert.equal(calls[1], "http://localhost:8765/api/label/template/?page=2");
});
