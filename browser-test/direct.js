"use strict";

const params = new URLSearchParams(location.search);
const model = params.get("model");
const item = params.get("item");
const template = document.getElementById("template");
const prepare = document.getElementById("prepare");
const print = document.getElementById("print");
const canvas = document.getElementById("label");
const status = document.getElementById("status");
const report = message => { status.textContent += `${message}\n`; };

async function loadTemplates() {
  if (!["part", "stockitem"].includes(model) || !/^[1-9]\d*$/.test(item || "")) {
    throw new Error("Open this page using the Print with browser action on a Part or Stock Item.");
  }
  document.getElementById("item").textContent = `${model === "part" ? "Part" : "Stock Item"} #${item}`;
  document.getElementById("back").href = model === "part" ? `/web/part/${item}/` : `/web/stock/item/${item}/`;
  const templates = await InvenTreeBrowserLabels.templates(model, item);
  if (!templates.length) throw new Error("No enabled label templates match this item.");
  for (const entry of templates) {
    if (!Number.isInteger(entry.pk) || !entry.name) throw new Error("Invalid template returned by InvenTree.");
    template.add(new Option(entry.name, entry.pk));
  }
  template.disabled = false;
  prepare.disabled = false;
  report("Select a template and prepare the label.");
}

template.addEventListener("change", () => { print.disabled = true; });
prepare.addEventListener("click", async () => {
  prepare.disabled = true;
  template.disabled = true;
  print.disabled = true;
  status.textContent = "";
  try {
    report("Generating label in InvenTree...");
    const output = await InvenTreeBrowserLabels.generate(template.value, item);
    await renderFicheroPdf(canvas, await InvenTreeBrowserLabels.pdfBytes(output));
    report("Label ready. Check the preview before printing.");
    print.disabled = false;
  } catch (error) {
    report(`Could not prepare label: ${error.message || error}`);
  } finally {
    prepare.disabled = false;
    template.disabled = false;
  }
});

print.addEventListener("click", async () => {
  if (!window.isSecureContext || !navigator.bluetooth) {
    report("Web Bluetooth is unavailable. Use Chrome with the localhost companion.");
    return;
  }
  print.disabled = true;
  prepare.disabled = true;
  template.disabled = true;
  let printer;
  try {
    const device = await navigator.bluetooth.requestDevice({
      acceptAllDevices: true,
      optionalServices: FicheroTest.SERVICES.map(service => service[0])
    });
    printer = new FicheroTest.Printer(device);
    report(`Connecting to ${device.name || "selected device"}...`);
    await printer.connect();
    const image = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height);
    await printer.print(FicheroTest.rasterFromImageData(image), report);
    report("Printer confirmed the label job.");
  } catch (error) {
    report(`Printing failed: ${error.message || error}`);
  } finally {
    if (printer) printer.disconnect();
    print.disabled = false;
    prepare.disabled = false;
    template.disabled = false;
  }
});

loadTemplates().catch(error => report(`Could not load templates: ${error.message || error}`));
