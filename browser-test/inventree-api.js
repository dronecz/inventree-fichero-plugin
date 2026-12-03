(function (root) {
  "use strict";

  async function responseData(response) {
    if (!response.ok) throw new Error(`InvenTree request failed (HTTP ${response.status}): ${await response.text()}`);
    try {
      return await response.json();
    } catch {
      throw new Error("InvenTree returned an invalid response. Sign in and try again.");
    }
  }

  async function templates(model, item) {
    let next = `/api/label/template/?enabled=true&model_type=${encodeURIComponent(model)}&items=${item}&limit=100`;
    const result = [];
    for (let pages = 0; next && pages < 100; pages++) {
      const url = new URL(next, window.location.origin);
      if (url.origin !== window.location.origin || url.pathname !== "/api/label/template/") {
        throw new Error("InvenTree returned an invalid template pagination link.");
      }
      const data = await responseData(await fetch(url, { credentials: "same-origin" }));
      if (Array.isArray(data)) return result.concat(data);
      if (!Array.isArray(data.results)) throw new Error("InvenTree returned an invalid template list.");
      result.push(...data.results);
      // Pagination links may use the upstream host; only the path and query are needed.
      if (data.next) {
        const nextUrl = new URL(data.next, window.location.origin);
        next = nextUrl.pathname + nextUrl.search;
      } else next = null;
    }
    if (next) throw new Error("Too many template pages.");
    return result;
  }

  async function generate(template, item) {
    const token = document.cookie.split("; ").find(cookie => cookie.startsWith("csrftoken="));
    if (!token) throw new Error("No CSRF cookie found. Sign in and try again.");
    let output = await responseData(await fetch("/api/label/print/", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": decodeURIComponent(token.slice(10)) },
      body: JSON.stringify({ template: Number(template), items: [Number(item)] })
    }));
    const deadline = Date.now() + 90000;
    while (true) {
      if (output.errors && (typeof output.errors !== "object" || Object.keys(output.errors).length)) {
        throw new Error(`Label generation failed: ${JSON.stringify(output.errors)}`);
      }
      if (output.complete) {
        if (!output.output) throw new Error("InvenTree completed the job without a PDF.");
        return output.output;
      }
      if (!Number.isInteger(output.pk) || output.pk < 1) throw new Error("Invalid InvenTree label job.");
      if (Date.now() >= deadline) throw new Error("Timed out waiting for InvenTree to generate the label.");
      await new Promise(resolve => setTimeout(resolve, 500));
      output = await responseData(await fetch(`/api/data-output/${output.pk}/`, { credentials: "same-origin" }));
    }
  }

  async function pdfBytes(output, targetOrigin) {
    if (!targetOrigin) {
      const config = await responseData(await fetch("/__fichero__/config"));
      targetOrigin = config.targetOrigin;
    }
    const url = new URL(output, window.location.origin);
    if ((url.origin !== window.location.origin && url.origin !== targetOrigin) ||
        !url.pathname.startsWith("/media/")) {
      throw new Error("InvenTree returned a PDF URL outside its local media path.");
    }
    const response = await fetch(url.pathname + url.search, { credentials: "same-origin" });
    if (!response.ok) throw new Error(`Could not download generated label (HTTP ${response.status}).`);
    return response.arrayBuffer();
  }

  root.InvenTreeBrowserLabels = { templates, generate, pdfBytes };
})(globalThis);
