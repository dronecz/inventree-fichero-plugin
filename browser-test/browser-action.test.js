"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
const path = require("node:path");

test("in-page action prepares and prints a label, and disables stale previews", async () => {
  const elements = [];
  class Element {
    constructor(tag) {
      this.tag = tag;
      this.children = [];
      this.handlers = {};
      this.style = {};
      this.textContent = "";
      this.value = "";
      elements.push(this);
    }
    append(...children) { this.children.push(...children); }
    add(option) { this.children.push(option); if (!this.value) this.value = String(option.value); }
    setAttribute() {}
    addEventListener(name, handler) { this.handlers[name] = handler; }
    async fire(name) { return this.handlers[name](); }
    getContext() { return { getImageData: () => ({ width: 96, height: 1, data: new Uint8Array(384) }) }; }
    showModal() { this.open = true; }
    close() { this.open = false; this.handlers.close(); }
    remove() { this.removed = true; }
  }
  global.document = {
    currentScript: null,
    body: new Element("body"),
    createElement: tag => new Element(tag),
    getElementById: id => elements.find(el => el.id === id && !el.removed)
  };
  global.window = { location: { origin: "https://inventree.example" }, isSecureContext: true };
  global.Option = class { constructor(text, value) { this.text = text; this.value = value; } };
  const calls = [];
  Object.defineProperty(global, "navigator", { configurable: true, value: {
    bluetooth: { async requestDevice() { calls.push("select"); return { name: "Fichero" }; } }
  } });
  const source = pathToFileURL(path.join(__dirname, "..", "inventree_fichero_plugin", "static", "browser-action.js"));
  const { openPrinter } = await import(source);
  global.InvenTreeBrowserLabels = {
    async templates(model, item) { calls.push(["templates", model, item]); return [{ pk: 3, name: "Label" }]; },
    async generate(template, item) { calls.push(["generate", template, item]); return "/media/label.pdf"; },
    async pdfBytes(output, origin) { calls.push(["pdf", output, origin]); return new ArrayBuffer(4); }
  };
  global.renderFicheroPdf = async () => { calls.push("render"); };
  global.FicheroTest = {
    SERVICES: [["service"]],
    rasterFromImageData: () => "raster",
    Printer: class {
      async connect() { calls.push("connect"); }
      async print(raster) { calls.push(["print", raster]); }
      disconnect() { calls.push("disconnect"); }
    }
  };

  openPrinter({ serverContext: { model: "part", item_id: 11 } });
  await new Promise(resolve => setImmediate(resolve));
  const button = name => elements.find(el => el.tag === "button" && el.textContent === name);
  const select = elements.find(el => el.tag === "select");
  const status = elements.find(el => el.tag === "pre");
  assert.equal(button("Prepare label").disabled, false);
  await button("Prepare label").fire("click");
  assert.equal(button("Select printer and print").disabled, false);
  await button("Select printer and print").fire("click");
  assert.match(status.textContent, /Printer confirmed the label job/);
  assert.deepEqual(calls, [
    ["templates", "part", 11], ["generate", "3", 11],
    ["pdf", "/media/label.pdf", "https://inventree.example"], "render",
    "select", "connect", ["print", "raster"], "disconnect"
  ]);
  select.value = "4";
  await select.fire("change");
  assert.equal(button("Select printer and print").disabled, true);
  global.InvenTreeBrowserLabels.generate = async () => { throw new Error("render failed"); };
  await button("Prepare label").fire("click");
  assert.match(status.textContent, /Could not prepare label: render failed/);
  assert.equal(button("Select printer and print").disabled, true);
  await button("Close").fire("click");
  assert.equal(document.getElementById("fichero-browser-dialog"), undefined);
});
