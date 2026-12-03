"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { Printer, SERVICES, rasterFromImageData } = require("./fichero.js");

function fakeDevice({ status = [0], density = [0x4f, 0x4b], complete = [0x4f, 0x4b], fallback = false } = {}) {
  const writes = [];
  let notification;
  const read = {
    addEventListener(name, callback) { notification = callback; },
    removeEventListener() {},
    async startNotifications() {}
  };
  const write = {
    async writeValueWithoutResponse(data) {
      const bytes = Array.from(data);
      writes.push(bytes);
      let response;
      if (bytes.join() === "16,255,64") response = status;
      if (bytes.join() === "16,255,16,0,1") response = density;
      if (bytes.join() === "16,255,132,0") response = [0x4f, 0x4b];
      if (bytes.join() === "16,255,254,69") response = complete;
      if (response) {
        queueMicrotask(() => notification({ target: { value: new DataView(Uint8Array.from(response).buffer) } }));
      }
    }
  };
  const device = {
    addEventListener() {},
    removeEventListener() {},
    gatt: {
      connected: false,
      async connect() {
        this.connected = true;
        return {
          async getPrimaryService(id) {
            if (fallback && id === SERVICES[0][0]) {
              const error = new Error("not found");
              error.name = "NotFoundError";
              throw error;
            }
            return { async getCharacteristic(id) { return id === SERVICES[fallback ? 1 : 0][1] ? write : read; } };
          }
        };
      },
      disconnect() { this.connected = false; }
    }
  };
  return { device, writes };
}

test("raster encodes black pixels MSB first and white transparency", () => {
  const data = new Uint8ClampedArray(96 * 4).fill(255);
  data.set([0, 0, 0, 255], 0);
  data.set([0, 0, 0, 255], 7 * 4);
  data.set([0, 0, 0, 255], 8 * 4);
  data.set([0, 0, 0, 0], 9 * 4);
  const raster = rasterFromImageData({ width: 96, height: 1, data });
  assert.deepEqual(Array.from(raster.slice(0, 10)), [29, 118, 48, 0, 12, 0, 1, 0, 0x81, 0x80]);
  assert.throws(() => rasterFromImageData({ width: 95, height: 1, data }), /96 pixels/);
});

test("prints and waits for completion using the fallback service and 20-byte chunks", async () => {
  const { device, writes } = fakeDevice({ fallback: true, complete: [0xaa] });
  const printer = new Printer(device);
  await printer.connect();
  await printer.print(new Uint8Array(43).fill(0x99), () => {});
  assert.deepEqual(writes.slice(0, 5), [
    [16, 255, 64], [16, 255, 16, 0, 1], [16, 255, 132, 0],
    Array(12).fill(0), [16, 255, 254, 1]
  ]);
  assert.deepEqual(writes.slice(5, 8).map(chunk => chunk.length), [20, 20, 3]);
  assert.deepEqual(writes.slice(8), [[29, 12], [16, 255, 254, 69]]);
  printer.disconnect();
  assert.equal(device.gatt.connected, false);
});

test("stops when printer reports out of paper", async () => {
  const { device, writes } = fakeDevice({ status: [4] });
  const printer = new Printer(device);
  await printer.connect();
  await assert.rejects(printer.print(new Uint8Array(8), () => {}), /out of paper/);
  assert.equal(writes.length, 1);
  printer.disconnect();
});

test("rejects a missing or unexpected acknowledgement", async () => {
  const { device } = fakeDevice({ density: [0x45] });
  const printer = new Printer(device);
  await printer.connect();
  await assert.rejects(printer.print(new Uint8Array(8), () => {}), /density/);
  await assert.rejects(printer.command([42], 10), /timed out/);
  printer.disconnect();
});
