# Browser Bluetooth test

The plugin now also offers an experimental in-page browser-printing modal
without a localhost service. See [browser printing setup](../README.md#print-from-the-browser).

This standalone experiment prints a sample or a single-label PDF exported
from InvenTree, using Chrome on Windows. It does not connect to InvenTree or
change the existing Pi printer. The PDF stays in the browser.

For direct printing from InvenTree, see [the localhost companion](#direct-printing-from-inventree).

On the Windows computer with the printer nearby, install Node.js 22.13 or
newer and Python. Open PowerShell in this repository and run:

```powershell
npm.cmd ci --prefix browser-test --omit=optional
python -m http.server 8765 --bind 127.0.0.1 --directory browser-test
```

Keep the terminal open, then open <http://localhost:8765/> in Chrome.

To try an InvenTree label:

1. In InvenTree, open a Part or Stock Item and choose **Print > Print Label**.
   Select the existing Fichero template and the built-in **InvenTreeLabel**
   PDF printer, not the Fichero machine. Export just one label and download
   the PDF.
2. Select that PDF on the localhost page. Check the preview. Only one-page
   PDFs are supported for this experiment.
3. Turn on the printer and disconnect it from other devices. Click **Select
   printer and print label**, and select the Fichero BLE device. The page
   shows progress and errors.
4. Check the printed label and scan its barcode before relying on it. One
   exported Part label with a short InvenTree barcode has been printed and
   scanned successfully. Browser rasterization differs from the Pi driver, so
   test other labels and longer barcodes before printing a batch.

Stop the server with Ctrl+C afterward. To print the original sample, reload
the page without selecting a PDF.

`localhost` is a secure context for Web Bluetooth even though the URL uses
HTTP. A normal LAN HTTP URL is not. This test serves only static files on
localhost and does not require an InvenTree login or API token.

For automated checks, run `node --test browser-test\fichero.test.js`. The
checks use a simulated printer and do not replace a real Bluetooth print.

To regenerate the plugin's bundled browser files after changing the shared
JavaScript or pinned PDF.js dependency, run:

```powershell
npm.cmd ci --prefix browser-test --omit=optional
npm.cmd run build:plugin --prefix browser-test
```

Commit the updated files under `inventree_fichero_plugin/static/` with the source.

## Direct printing from InvenTree

The experimental companion opens InvenTree through a local reverse proxy and
adds a **Print with browser** action to Part and Stock Item detail pages. It
generates the PDF using InvenTree's built-in PDF printer, renders it locally,
and sends it to the Fichero over Chrome's Bluetooth connection. The Pi-based
machine remains unchanged. This first version prints one item and one copy at
a time, and requires the standard local `/media/` output path.

The direct workflow has printed and scanned one label through a live
InvenTree 1.7.2 installation using Chrome on Windows. The separate PDF-import
workflow above has printed and scanned one Part label.

### Setup

1. Commit and push this plugin version, then update the InvenTree web and
   worker installations to version 1.0.4. If `plugins.txt` pins a Git commit,
   update that pin too, so both containers retain the new version after
   recreation. Follow the [installation notes](../README.md#installation-from-github).
2. Enable **Enable Plugins Interface** in InvenTree's global plugin settings.
   The Fichero plugin must also be active.
3. On the Windows PC, install Node.js 22.13 or newer. In PowerShell, from the
   repository folder, install the local dependencies:

   ```powershell
   npm.cmd ci --prefix browser-test --omit=optional
   ```

4. Stop the standalone test server if it is using port 8765. Start the
   companion, replacing the example URL with your actual InvenTree LAN URL:

   ```powershell
   node browser-test\companion.js http://192.168.1.10:1337
   ```

   Use the URL origin only, without a path, username, or password.
5. Keep the terminal open and visit <http://localhost:8765/> in Chrome. Sign
   in to InvenTree there. On a Part or Stock Item detail page, select **Print
   with browser**, choose the label template and click **Prepare label**.
   Check the preview, then select the printer and print. The printer must be
   disconnected from the Pi or another device.

The completion status in InvenTree is for generating the PDF; only the browser
page reports the printer's acknowledgement. Scan test labels before use.

### Security and limitations

The companion listens only on `127.0.0.1`, requires the `localhost:8765` host,
and rejects cross-site browser requests. Use it only on a trusted PC: localhost
cookies can be shared across ports with other local applications. Log out of
InvenTree when finished and stop the companion with Ctrl+C. It does not store
credentials, but it forwards your normal InvenTree session. If the configured
InvenTree URL is HTTP, that traffic, including sign-in details, remains
unencrypted on the LAN. HTTPS to the server is preferable where available.

Custom InvenTree frontend/API hosts, external media storage, subpath
deployments, or authentication redirects to other origins may not work through
the companion. If the action is missing, verify plugin version and the global
interface setting, and make sure the page is opened through localhost.

Run the local automated checks with:

```powershell
node --test browser-test\fichero.test.js browser-test\companion.test.js browser-test\inventree-api.test.js browser-test\browser-action.test.js
```
