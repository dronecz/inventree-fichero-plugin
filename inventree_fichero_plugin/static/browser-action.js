import "./fichero.js";
import "./inventree-api.js";
import "./pdf-render.js";

export function openPrinter({ serverContext }) {
  const { model, item_id: item } = serverContext;
  if (!["part", "stockitem"].includes(model) || !Number.isSafeInteger(item) || item < 1) {
    throw new Error("Invalid InvenTree item for browser printing.");
  }
  if (document.getElementById("fichero-browser-dialog")) return;

  const dialog = document.createElement("dialog");
  dialog.id = "fichero-browser-dialog";
  dialog.style.cssText = "max-width: min(32rem, 90vw); max-height: 90vh; overflow: auto; padding: 1.5rem; border: 1px solid #888; border-radius: .5rem; font: 16px system-ui, sans-serif;";

  const title = document.createElement("h2");
  title.textContent = "Print with browser";
  const itemText = document.createElement("p");
  itemText.textContent = `${model === "part" ? "Part" : "Stock Item"} #${item}`;
  const label = document.createElement("label");
  label.textContent = "Label template: ";
  const template = document.createElement("select");
  template.disabled = true;
  label.append(template);
  const prepare = document.createElement("button");
  prepare.type = "button";
  prepare.textContent = "Prepare label";
  prepare.disabled = true;
  const canvas = document.createElement("canvas");
  canvas.width = 96;
  canvas.height = 240;
  canvas.setAttribute("aria-label", "Label preview");
  canvas.style.cssText = "display: block; border: 1px solid #999; image-rendering: pixelated; width: 192px; max-width: 100%;";
  const print = document.createElement("button");
  print.type = "button";
  print.textContent = "Select printer and print";
  print.disabled = true;
  const close = document.createElement("button");
  close.type = "button";
  close.textContent = "Close";
  const status = document.createElement("pre");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  status.style.cssText = "white-space: pre-wrap; overflow-wrap: anywhere;";
  const report = message => { status.textContent += `${message}\n`; };
  const paragraph = element => {
    const wrapper = document.createElement("p");
    wrapper.append(element);
    return wrapper;
  };
  dialog.append(title, itemText, paragraph(label), paragraph(prepare), canvas,
    paragraph(print), status, close);
  document.body.append(dialog);
  let printing = false;
  dialog.addEventListener("cancel", event => { if (printing) event.preventDefault(); });
  dialog.addEventListener("close", () => dialog.remove());
  close.addEventListener("click", () => dialog.close());
  dialog.showModal();

  template.addEventListener("change", () => { print.disabled = true; });
  prepare.addEventListener("click", async () => {
    prepare.disabled = true;
    template.disabled = true;
    print.disabled = true;
    status.textContent = "";
    try {
      report("Generating label in InvenTree...");
      const output = await InvenTreeBrowserLabels.generate(template.value, item);
      const pdf = await InvenTreeBrowserLabels.pdfBytes(output, window.location.origin);
      await renderFicheroPdf(canvas, pdf, new URL("pdfjs/", import.meta.url), true);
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
      report("Web Bluetooth is unavailable. Use a supported browser with HTTPS or a trusted localhost origin.");
      return;
    }
    printing = true;
    print.disabled = true;
    prepare.disabled = true;
    template.disabled = true;
    close.disabled = true;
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
      printing = false;
      print.disabled = false;
      prepare.disabled = false;
      template.disabled = false;
      close.disabled = false;
    }
  });

  InvenTreeBrowserLabels.templates(model, item).then(templates => {
    if (!templates.length) throw new Error("No enabled label templates match this item.");
    for (const entry of templates) {
      if (!Number.isInteger(entry.pk) || !entry.name) throw new Error("Invalid template returned by InvenTree.");
      template.add(new Option(entry.name, entry.pk));
    }
    template.disabled = false;
    prepare.disabled = false;
    report("Select a template and prepare the label.");
  }).catch(error => report(`Could not load templates: ${error.message || error}`));
}
