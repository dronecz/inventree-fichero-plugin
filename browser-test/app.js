"use strict";

const canvas = document.getElementById("label");
const context = canvas.getContext("2d");
context.fillStyle = "white";
context.fillRect(0, 0, canvas.width, canvas.height);
context.translate(96, 0);
context.rotate(Math.PI / 2);
context.fillStyle = "black";
context.font = "bold 22px sans-serif";
context.fillText("FICHERO", 20, 33);
context.font = "16px sans-serif";
context.fillText("Web Bluetooth test", 20, 59);
context.fillRect(20, 70, 200, 3);

const button = document.getElementById("print");
const pdfInput = document.getElementById("pdf");
const previewLabel = document.getElementById("preview-label");
const status = document.getElementById("status");
function report(message) {
  status.textContent += `${message}\n`;
}

pdfInput.addEventListener("change", async () => {
  const file = pdfInput.files[0];
  if (!file) return;
  button.disabled = true;
  pdfInput.disabled = true;
  status.textContent = "";
  previewLabel.textContent = "No label ready";
  try {
    await renderFicheroPdf(canvas, await file.arrayBuffer());
    previewLabel.textContent = `Ready: ${file.name}`;
    canvas.setAttribute("aria-label", "Imported label preview");
    report("PDF loaded. Check the preview before printing.");
    button.disabled = false;
  } catch (error) {
    report(`Could not load PDF: ${error.message || error}`);
  } finally {
    pdfInput.disabled = false;
  }
});

button.addEventListener("click", async () => {
  status.textContent = "";
  if (!window.isSecureContext || !navigator.bluetooth) {
    report("Web Bluetooth is unavailable. Open this page in Chrome using a localhost URL.");
    return;
  }
  button.disabled = true;
  pdfInput.disabled = true;
  let printer;
  try {
    const device = await navigator.bluetooth.requestDevice({
      acceptAllDevices: true,
      optionalServices: FicheroTest.SERVICES.map(service => service[0])
    });
    printer = new FicheroTest.Printer(device);
    report(`Connecting to ${device.name || "selected device"}...`);
    await printer.connect();
    const image = context.getImageData(0, 0, canvas.width, canvas.height);
    await printer.print(FicheroTest.rasterFromImageData(image), report);
    report("Printer confirmed the test job.");
  } catch (error) {
    report(`Test failed: ${error.message || error}`);
  } finally {
    if (printer) printer.disconnect();
    button.disabled = false;
    pdfInput.disabled = false;
  }
});
