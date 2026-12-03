"use strict";

const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");
const httpProxy = require("http-proxy");

const root = __dirname;
const prefix = "/__fichero__/";
const files = new Set(["direct.html", "action.js", "direct.js", "inventree-api.js", "fichero.js", "pdf-render.js"]);

function createCompanion(targetUrl) {
  const target = new URL(targetUrl);
  if (!["http:", "https:"].includes(target.protocol) || target.username || target.password ||
      target.pathname !== "/" || target.search || target.hash) {
    throw new Error("InvenTree URL must be an http(s) origin without credentials or a path.");
  }
  const proxy = httpProxy.createProxyServer({
    target: target.origin,
    changeOrigin: true,
    cookieDomainRewrite: "",
    autoRewrite: true,
    protocolRewrite: "http",
    ws: true
  });

  function rewriteRequest(proxyReq, req) {
    proxyReq.setHeader("X-Fichero-Companion", "1");
    for (const header of ["x-forwarded-host", "x-forwarded-proto", "x-forwarded-for"]) {
      proxyReq.removeHeader(header);
    }
    if (req.headers.origin) proxyReq.setHeader("Origin", target.origin);
    if (req.headers.referer) {
      const referer = new URL(req.headers.referer);
      proxyReq.setHeader("Referer", target.origin + referer.pathname + referer.search);
    }
  }
  proxy.on("proxyReq", rewriteRequest);
  proxy.on("proxyReqWs", rewriteRequest);
  proxy.on("error", (error, req, res) => {
    console.error(`InvenTree proxy error: ${error.message}`);
    if (typeof res.writeHead === "function" && !res.headersSent) {
      res.writeHead(502, { "Content-Type": "text/plain; charset=utf-8" });
      res.end("Could not reach InvenTree. Check the companion terminal.");
    } else {
      res.destroy();
    }
  });

  function allowed(req) {
    const port = server.address().port;
    const origin = `http://localhost:${port}`;
    if (req.headers.host !== `localhost:${port}`) return false;
    if (req.headers.origin && req.headers.origin !== origin) return false;
    if (["cross-site", "same-site"].includes(req.headers["sec-fetch-site"])) return false;
    if (req.headers.referer) {
      try {
        if (new URL(req.headers.referer).origin !== origin) return false;
      } catch {
        return false;
      }
    }
    return true;
  }

  function localFile(req, res, pathname) {
    if (req.method !== "GET" && req.method !== "HEAD") {
      res.writeHead(405, { Allow: "GET, HEAD" }).end();
      return;
    }
    let name = pathname.slice(prefix.length);
    if (name === "print") name = "direct.html";
    if (name === "config") {
      res.writeHead(200, { "Content-Type": "application/json", "Cache-Control": "no-store" });
      res.end(JSON.stringify({ targetOrigin: target.origin }));
      return;
    }
    if (!files.has(name) && !name.startsWith("node_modules/pdfjs-dist/")) {
      res.writeHead(404).end();
      return;
    }
    const fullPath = path.resolve(root, name);
    const allowedRoot = path.resolve(root, "node_modules", "pdfjs-dist") + path.sep;
    if (!files.has(name) && !fullPath.startsWith(allowedRoot)) {
      res.writeHead(404).end();
      return;
    }
    const types = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
      ".mjs": "text/javascript; charset=utf-8", ".wasm": "application/wasm" };
    fs.stat(fullPath, (error, info) => {
      if (error || !info.isFile()) {
        res.writeHead(404).end();
        return;
      }
      res.writeHead(200, {
        "Content-Type": types[path.extname(fullPath)] || "application/octet-stream",
        "Content-Length": info.size,
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff"
      });
      if (req.method === "HEAD") res.end();
      else {
        const stream = fs.createReadStream(fullPath);
        stream.on("error", error => { console.error(`Static file error: ${error.message}`); res.destroy(error); });
        stream.pipe(res);
      }
    });
  }

  const server = http.createServer((req, res) => {
    if (!allowed(req)) {
      res.writeHead(403, { "Content-Type": "text/plain" }).end("Only same-origin localhost requests are allowed.");
      return;
    }
    const url = new URL(req.url, "http://localhost");
    if (url.pathname.startsWith(prefix)) localFile(req, res, url.pathname);
    else proxy.web(req, res);
  });
  server.on("upgrade", (req, socket, head) => {
    if (!allowed(req)) { socket.destroy(); return; }
    proxy.ws(req, socket, head);
  });
  server.on("close", () => proxy.close());
  return server;
}

if (require.main === module) {
  if (process.argv.length !== 3) {
    console.error("Usage: node browser-test\\companion.js http://INVENTREE-HOST:PORT");
    process.exitCode = 1;
  } else {
    try {
      const server = createCompanion(process.argv[2]);
      server.on("error", error => { console.error(`Companion error: ${error.message}`); process.exitCode = 1; });
      server.listen(8765, "127.0.0.1", () => console.log("Open http://localhost:8765/ in Chrome."));
    } catch (error) {
      console.error(`Companion configuration error: ${error.message}`);
      process.exitCode = 1;
    }
  }
}

module.exports = { createCompanion };
