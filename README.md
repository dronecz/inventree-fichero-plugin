# Fichero D11s printer plugin for InvenTree

Experimental BLE label-printer driver, based on the
[Fichero D11s protocol](https://github.com/0xMH/fichero-printer/blob/main/docs/PROTOCOL.md).
BLE status and a test label have been verified with a Fichero D11s from Windows.
On a Raspberry Pi with BlueZ 5.66, a worker status query and test labels through
InvenTree 1.7.2 have also been verified. The integration remains experimental.

## Server-side printer requirements

- InvenTree 1.7.2 (other versions have not been verified).
- A Fichero D11s printer and a Linux Bluetooth adapter with BlueZ.
- BLE access from the InvenTree background worker. In Docker, access to the
  host's BlueZ D-Bus service and appropriate permissions are required; mapping
  the USB device alone is not sufficient. Container configuration depends on
  the host and must be checked before printing.
- InvenTree's normal label-to-PNG rendering dependencies, including Poppler.

Only BLE is implemented; classic Bluetooth SPP is not supported.
Browser-side printing has separate requirements below and does not require the
InvenTree server to have Bluetooth access.

### BlueZ LE fallback

Some older BlueZ versions can attempt a classic Bluetooth connection and fail
with `br-connection-profile-unavailable`. On Linux, this specific error triggers
an experimental LE-only retry. It requires BlueZ's experimental D-Bus API
(`Experimental = true` in the host's `/etc/bluetooth/main.conf` under
`[General]`) and permission for the worker to use it. Restarting Bluetooth
disconnects other Bluetooth devices.

The retry uses the adapter and address type from an LE scan. It may remove the
printer's unpaired, untrusted, disconnected BlueZ device entry before
reconnecting; it refuses to remove paired, bonded, trusted, connected or
unknown entries. Saved properties of that device may be lost when its entry is
removed. If an LE connection times out before BlueZ replies, it may still
complete after cleanup; check the device's connection state if that happens.
The LE fallback, status query and InvenTree label printing have been verified
on a Raspberry Pi with BlueZ 5.66.

## Installation from GitHub

After committing and pushing the desired version, use InvenTree's plugin
installer with package name `inventree-fichero-plugin` and repository path
`git+https://github.com/dronecz/inventree-fichero-plugin.git`. Alternatively, add the
following to the InvenTree plugin installation file:

```text
git+https://github.com/dronecz/inventree-fichero-plugin.git
```

Follow the [InvenTree plugin installation guide](https://docs.inventree.org/en/stable/plugins/install/).
Enable plugin support, enable the plugin in the admin UI, and ensure the web
server and background worker load the same plugin version. When dependencies
change, restart both processes. For Docker, configure plugin installation to
persist across container recreation. Enable **Check Plugins on Startup** and
ensure the shared plugin file references the desired revision. The release
updater below can update a Git commit pin for you. Containers may have separate
Python installations, so verify the installed version in both the server and
worker; a web-interface update alone may not update the worker.

### Updating from GitHub releases

For a Docker Compose deployment, the optional
[release updater](scripts/update_fichero_release.py) replaces the Fichero
commit pin with the latest published stable GitHub release and recreates the
web and worker containers at that exact commit. Run it manually when you want
to update; it does not install a scheduler. There must first be a published
GitHub release. Git tags alone are not releases.

The host needs Python 3, GitHub access, Docker Compose, and permission to manage
the containers and edit the shared plugin file. Enable **Check Plugins on
Startup** and keep exactly one entry in `plugins.txt` in this form:

```text
inventree-fichero-plugin @ git+https://github.com/dronecz/inventree-fichero-plugin.git@FULL_40_CHARACTER_COMMIT
```

From the Compose directory, run the script from a checked-out copy of this
repository, substituting the actual host path to the shared plugin file:

```bash
python3 /path/to/inventree-fichero-plugin/scripts/update_fichero_release.py \
  --project-dir . \
  --compose-file Inventree.yml \
  --compose-file compose.override.yml \
  --plugins-file /path/to/inventree/data/plugins.txt
```

Use the Compose file names for your deployment. Both services must be running,
healthy, and installed from the current pinned commit; the plugin file must be
on the shared directory mount, not a separately bind-mounted file. The updater
rejects releases that are not descendants of the current commit. It checks
container health and installed Git provenance after each recreation.

**Expect downtime:** the updater stops both services and recreates them one at
a time. InvenTree may reinstall *all* entries in `plugins.txt` on fresh
containers, so other unpinned plugins or dependencies can change too. It
attempts to restore the previous Fichero pin and recreate both services on
failure, but rollback is not guaranteed and does not restore other packages or
data. Review errors and keep backups. A concurrent edit of `plugins.txt` causes
the updater to stop rather than overwrite it. If interrupted, a
`plugins.txt.fichero-update.lock` file may remain; verify that no updater is
running before removing that lock and checking the containers.

## Configuration and use

Create a Label Printer machine using the `Fichero D11 Bluetooth Printer` driver.
Configure its **Bluetooth Device Address** using the printer's BLE address
(`AA:BB:CC:DD:EE:FF`) and optionally its **Connection Timeout** in seconds.
Printing options include copies and density. The driver uses gap labels and
disconnects after each print job.

Create an InvenTree label template and use the label printing interface to send
it to the machine. The image is resized to the 96-pixel printhead width. Try a
small test label first, with the printer nearby and powered on.

For machine setup, tested Part and Stock Item barcode templates, and template
customization, see the [setup guide](docs/fichero-setup.md).

### Print from the browser

The experimental **Print with browser** action on Part and Stock Item detail
pages sends labels to a Fichero printer connected to the client computer. It
does not require a machine, a local companion service, Node.js on the client,
or Bluetooth on the InvenTree server. It supports one item and one copy at a
time.

1. Install version 1.0.5 or later in the InvenTree web and worker processes,
   enable this plugin and **Enable Plugins Interface**, and enable the built-in
   **InvenTreeLabel** PDF plugin. Wait for plugin static files to be collected.
   If `plugins.txt` pins a commit, update the pin to the new revision, or use
   the release updater above after the release is published.
2. Open InvenTree in a supported Web Bluetooth browser, such as Chrome on
   Windows, using HTTPS. The printer must be powered on and disconnected from
   other devices.
3. Open a Part or Stock Item, select **Print with browser**, choose an enabled
   label template and click **Prepare label**. Check the preview, click
   **Select printer and print**, and select the Fichero BLE device. Keep the
   page open until the printer confirms completion.
4. Scan the result before relying on it. Browser printing through the new
   in-page modal has been simulated, but has not yet been verified on a real
   printer. The separate localhost workflow has printed and scanned a label.

InvenTree's job status reports PDF generation, not physical printing. The
modal reports the printer acknowledgement. This workflow requires readable CSRF
cookies and local `/media/` PDF output on the same origin; custom API hosts,
external media storage and subpath deployments are not supported.

Ordinary LAN HTTP is not a secure context. For personal testing only, Chrome's
`chrome://flags/#unsafely-treat-insecure-origin-as-secure` can mark an exact
HTTP origin as trustworthy on each client, after relaunching Chrome. This
weakens security protections and **does not encrypt traffic**; use HTTPS for
general deployment.

For an experimental Windows Chrome Bluetooth connection test, see the
[browser test](browser-test/README.md). It can print a sample or a single
exported InvenTree PDF from localhost. A short Part barcode was printed and
scanned successfully; test other labels and longer barcodes before batch use.
An experimental localhost companion adds a direct Part/Stock Item printing
action; one label has been printed and scanned through a live InvenTree
installation.

## Tests

```text
pip install -e ".[dev]"
python -m pytest tests.py test_release_updater.py -v
```

The regular suite uses mocked Bluetooth and InvenTree APIs. It does not prove
that InvenTree loads the plugin or that a printer can print. The two
`--integration` tests require a separately configured InvenTree environment
with this plugin installed and active:

```text
python -m pytest tests.py -v --integration
```
