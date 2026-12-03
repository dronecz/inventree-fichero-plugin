(function (root) {
  "use strict";

  const SERVICES = [
    ["0000ff00-0000-1000-8000-00805f9b34fb", "0000ff02-0000-1000-8000-00805f9b34fb", "0000ff01-0000-1000-8000-00805f9b34fb"],
    ["000018f0-0000-1000-8000-00805f9b34fb", "00002af1-0000-1000-8000-00805f9b34fb", "00002af0-0000-1000-8000-00805f9b34fb"]
  ];
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

  function rasterFromImageData(image) {
    if (image.width !== 96 || image.height < 1 || image.height > 65535) {
      throw new Error("The test image must be 96 pixels wide and 1-65535 pixels high.");
    }
    const bytes = new Uint8Array(8 + 12 * image.height);
    bytes.set([0x1d, 0x76, 0x30, 0, 12, 0, image.height & 255, image.height >> 8]);
    for (let y = 0; y < image.height; y++) {
      for (let x = 0; x < 96; x++) {
        const pixel = (y * 96 + x) * 4;
        const alpha = image.data[pixel + 3] / 255;
        const luminance = (image.data[pixel] * 0.299 + image.data[pixel + 1] * 0.587 + image.data[pixel + 2] * 0.114) * alpha + 255 * (1 - alpha);
        if (luminance < 128) bytes[8 + y * 12 + (x >> 3)] |= 0x80 >> (x & 7);
      }
    }
    return bytes;
  }

  class Printer {
    constructor(device) {
      this.device = device;
      this.pending = null;
      this.onNotification = event => {
        if (!this.pending) return;
        const value = event.target.value;
        for (let i = 0; i < value.byteLength; i++) this.pending.data.push(value.getUint8(i));
        this.pending.resolve();
      };
      this.onDisconnect = () => {
        if (this.pending) this.pending.reject(new Error("Printer disconnected."));
      };
    }

    async connect() {
      this.device.addEventListener("gattserverdisconnected", this.onDisconnect);
      const server = await this.device.gatt.connect();
      for (const [serviceId, writeId, readId] of SERVICES) {
        let service;
        try {
          service = await server.getPrimaryService(serviceId);
        } catch (error) {
          if (error.name === "NotFoundError") continue;
          throw error;
        }
        try {
          this.write = await service.getCharacteristic(writeId);
          this.read = await service.getCharacteristic(readId);
        } catch (error) {
          if (error.name === "NotFoundError") continue;
          throw error;
        }
        this.read.addEventListener("characteristicvaluechanged", this.onNotification);
        await this.read.startNotifications();
        return;
      }
      throw new Error("No supported Fichero Bluetooth service and characteristics found.");
    }

    async command(bytes, timeout = 0) {
      if (!timeout) {
        await this.write.writeValueWithoutResponse(new Uint8Array(bytes));
        return;
      }
      let timer;
      const response = new Promise((resolve, reject) => {
        this.pending = { data: [], resolve, reject };
        timer = setTimeout(() => reject(new Error("Printer response timed out.")), timeout);
      });
      try {
        // Observe the response promise immediately, including when a write fails.
        const write = this.write.writeValueWithoutResponse(new Uint8Array(bytes));
        await Promise.all([write, response]);
        await sleep(50);
        return new Uint8Array(this.pending.data);
      } finally {
        clearTimeout(timer);
        this.pending = null;
      }
    }

    async print(raster, report) {
      report("Checking printer status...");
      const status = await this.command([0x10, 0xff, 0x40], 2000);
      if (!status.length) throw new Error("Printer returned an empty status response.");
      const flags = status[status.length - 1];
      if (flags & (0x02 | 0x04 | 0x10 | 0x40)) {
        throw new Error(`Printer reports cover open, out of paper, or overheating (status 0x${flags.toString(16)}).`);
      }
      if (flags & 0x08) report("Warning: printer battery is low.");
      const density = await this.command([0x10, 0xff, 0x10, 0, 1], 2000);
      if (density.length !== 2 || density[0] !== 0x4f || density[1] !== 0x4b) {
        throw new Error("Printer did not acknowledge density.");
      }
      await sleep(100);
      const paper = await this.command([0x10, 0xff, 0x84, 0], 2000);
      if (paper.length !== 2 || paper[0] !== 0x4f || paper[1] !== 0x4b) {
        throw new Error("Printer did not acknowledge paper type.");
      }
      await this.command(new Uint8Array(12));
      await sleep(500);
      await this.command([0x10, 0xff, 0xfe, 1]);
      report("Sending label...");
      for (let offset = 0; offset < raster.length; offset += 20) {
        await this.command(raster.slice(offset, offset + 20));
        await sleep(20);
      }
      await sleep(500);
      await this.command([0x1d, 0x0c]);
      await sleep(300);
      report("Waiting for printer completion...");
      const complete = await this.command([0x10, 0xff, 0xfe, 0x45], 60000);
      if (!complete.length || !(complete[0] === 0xaa || (complete[0] === 0x4f && complete[1] === 0x4b))) {
        throw new Error("Printer did not confirm completion.");
      }
    }

    disconnect() {
      if (this.read) this.read.removeEventListener("characteristicvaluechanged", this.onNotification);
      this.device.removeEventListener("gattserverdisconnected", this.onDisconnect);
      if (this.device.gatt.connected) this.device.gatt.disconnect();
    }
  }

  const api = { SERVICES, Printer, rasterFromImageData };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.FicheroTest = api;
})(globalThis);
