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

## Installation from GitHub

After committing and pushing the desired version, use InvenTree's plugin
installer with package name `inventree-fichero-plugin` and repository path
`https://github.com/dronecz/inventree-fichero-plugin`. Alternatively, add the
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
