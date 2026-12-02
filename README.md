# Fichero D11s printer plugin for InvenTree

Experimental BLE label-printer driver, based on the
[Fichero D11s protocol](https://github.com/0xMH/fichero-printer/blob/main/docs/PROTOCOL.md).
BLE status and a test label have been verified with a Fichero D11s from Windows.
The plugin has not yet been verified in a running InvenTree server; do not use
it for production labels until the complete integration has been tested.

## Requirements

- InvenTree 1.7.2 (other versions have not been verified).
- A Fichero D11s printer and a Linux Bluetooth adapter with BlueZ.
- BLE access from the InvenTree background worker. In Docker, access to the
  host's BlueZ D-Bus service and appropriate permissions are required; mapping
  the USB device alone is not sufficient. Container configuration depends on
  the host and must be checked before printing.
- InvenTree's normal label-to-PNG rendering dependencies, including Poppler.

Only BLE is implemented; classic Bluetooth SPP is not supported.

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
The LE fallback and a status query have been verified on a Raspberry Pi with
BlueZ 5.66; InvenTree label printing has not yet been verified.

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
persist across container recreation.

## Configuration and use

Create a Label Printer machine using the `Fichero D11 Bluetooth Printer` driver.
Configure its **Bluetooth Device Address** using the printer's BLE address
(`AA:BB:CC:DD:EE:FF`) and optionally its **Connection Timeout** in seconds.
Printing options include copies and density. The driver uses gap labels and
disconnects after each print job.

Create an InvenTree label template and use the label printing interface to send
it to the machine. The image is resized to the 96-pixel printhead width. Try a
small test label first, with the printer nearby and powered on.

## Tests

```text
pip install -e ".[dev]"
python -m pytest tests.py -v
```

The regular suite uses mocked Bluetooth and InvenTree APIs. It does not prove
that InvenTree loads the plugin or that a printer can print. The two
`--integration` tests require a separately configured InvenTree environment
with this plugin installed and active:

```text
python -m pytest tests.py -v --integration
```
