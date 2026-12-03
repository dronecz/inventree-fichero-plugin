"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const http = require("node:http");
const { once } = require("node:events");
const { createCompanion } = require("./companion.js");

function request(port, pathname, headers = {}, method = "GET") {
  return new Promise((resolve, reject) => {
    const req = http.request({
      host: "127.0.0.1", port, path: pathname, method,
      headers: { Host: `localhost:${port}`, ...headers }
    }, response => {
      const body = [];
      response.on("data", chunk => body.push(chunk));
      response.on("end", () => resolve({
        status: response.statusCode, headers: response.headers, body: Buffer.concat(body).toString()
      }));
    });
    req.on("error", reject);
    req.end();
  });
}

test("proxy preserves session flow and rejects cross-origin and rebinding requests", async () => {
  let upstreamHeaders;
  const upstream = http.createServer((req, res) => {
    upstreamHeaders = req.headers;
    res.setHeader("Set-Cookie", "session=abc; Domain=example.com; Path=/; HttpOnly");
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ ok: true }));
  });
  upstream.listen(0, "127.0.0.1");
  await once(upstream, "listening");
  const target = `http://127.0.0.1:${upstream.address().port}`;
  const companion = createCompanion(target);
  companion.listen(0, "127.0.0.1");
  await once(companion, "listening");
  const port = companion.address().port;
  try {
    const response = await request(port, "/api/test/", {
      Origin: `http://localhost:${port}`,
      Referer: `http://localhost:${port}/web/part/11/`,
      Cookie: "session=abc",
      "X-Fichero-Companion": "fake",
      "Sec-Fetch-Site": "same-origin"
    }, "POST");
    assert.equal(response.status, 200);
    assert.equal(upstreamHeaders.origin, target);
    assert.equal(upstreamHeaders.referer, `${target}/web/part/11/`);
    assert.equal(upstreamHeaders["x-fichero-companion"], "1");
    assert.equal(upstreamHeaders.cookie, "session=abc");
    assert.doesNotMatch(response.headers["set-cookie"][0], /domain=/i);
    assert.equal((await request(port, "/api/test/", { Origin: "https://evil.example" }, "POST")).status, 403);
    assert.equal((await request(port, "/api/test/", { "Sec-Fetch-Site": "cross-site" })).status, 403);
    assert.equal((await request(port, "/api/test/", { "Sec-Fetch-Site": "same-site" })).status, 403);
    assert.equal((await request(port, "/api/test/", { Host: `evil.example:${port}` })).status, 403);
    assert.equal((await request(port, "/__fichero__/print")).status, 200);
    assert.equal((await request(port, "/__fichero__/companion.js")).status, 404);
    assert.equal((await request(port, "/__fichero__/config", {}, "POST")).status, 405);
  } finally {
    companion.close();
    upstream.close();
  }
});

test("rejects unsafe target URLs", () => {
  for (const url of ["file:///tmp/test", "http://user:pass@example.com/", "http://example.com/subpath"]) {
    assert.throws(() => createCompanion(url), /origin/);
  }
});
