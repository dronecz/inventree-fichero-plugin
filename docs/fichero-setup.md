# Fichero D11 machine and label setup

This guide covers the setup tested with InvenTree 1.7.2, a Fichero D11s, and
14 x 30 mm gap labels. See the [README](../README.md) for plugin installation,
Bluetooth requirements, and the optional BlueZ LE fallback.

## Before you start

- Install and enable the Fichero plugin. Both the web server and background
  worker must have the same plugin version.
- Ensure the worker can reach the host's Bluetooth adapter and BlueZ system
  D-Bus service. The printer must be powered on and within range.
- Find the printer's **BLE** address; do not use its classic Bluetooth address
  if it advertises both. Disconnect it from other computers or phones if they
  hold the connection.
- Make sure InvenTree's label rendering dependencies, including Poppler, are
  available to the worker.

## Create the machine

1. In InvenTree, open **Settings > Admin Center > Machines**.
2. Under **Machines**, click **+** and enter:
   - **Name:** for example, `Fichero D11`
   - **Machine type:** `Label Printer`
   - **Driver:** `Fichero D11 Bluetooth Printer`
3. Submit the form. In the machine details drawer, open **Driver Settings**:
   - Set **Bluetooth Device Address** to the printer's BLE address, in
     `AA:BB:CC:DD:EE:FF` format.
   - Set **Connection Timeout** as needed; 20 seconds is a useful starting
     point. The default is 10 seconds.
4. Ensure the machine is active. If required, use **Machine Actions > Restart**
   after saving the settings. An initial missing-settings error may appear
   before the address is configured.

## Add the barcode label templates

The supplied [Code 128 template](../label_templates/fichero-code128.html)
prints the part name and the object's InvenTree barcode. The same file works
for both Part and Stock Item labels, but InvenTree requires a separate
template entry for each model type.

1. Download the HTML file from the repository to the computer running your
   browser.
2. Open **Settings > Admin Center > Label Templates** and click **+**.
3. Upload the file. Name it, for example, `Fichero Part`, select model type
   **Part**, enable it, and set width to **12 mm** and height to **30 mm**.
   Leave filters blank unless you need them.
4. Add a second template using the same file, with model type **Stock Item**,
   for example `Fichero Stock Item`, and the same dimensions.

The physical stock is 14 mm wide, but the 96-dot printhead is approximately
12 mm wide at 203 dpi. The template uses a 12 x 30 mm page and rotates its
contents so the barcode runs along the longer dimension.

For best fit, use InvenTree's **Short barcodes (space optimized)** format in
the **InvenTree Barcodes** plugin settings. Typical codes look like `INV-PA123`
for a part and `INV-SI123` for a stock item. The template uses `qr_data`, the
InvenTree-generated barcode data, even though it renders a linear barcode, not
a QR code. A Part label identifies the part type; a Stock Item label identifies
the particular stock item.

Changing the short barcode prefix can make existing labels with the old prefix
unrecognizable. Consider existing labels before changing it.

## Print and scan

1. Open a Part or Stock Item, or select items of the same type in a table.
2. Choose **Print > Print Label** and select the corresponding enabled label
   template.
3. Select the **InvenTreeLabelMachine** printing plugin and your Fichero
   machine. Choose the number of copies and density, then print.
4. Print one label first and scan it using the intended scanner. In InvenTree,
   the barcode icon can be used for a quick scan; check that it opens the
   correct Part or Stock Item.

The supplied template was physically tested with short Part and Stock Item
codes and a Datalogic GFS4170 scanner. Its narrow bars are approximately one
printer dot wide, so readability is not guaranteed for every printer, scanner,
label, density, or code length. Test representative and longest expected codes
before printing a batch. Long codes may be scaled down to fit or become
unreadable; use longer labels or another barcode/printing approach if needed.
Changing paper or print density can also affect scanning.

## Customize the template

Edit a copy of the HTML file and upload it as a new template, or open an
existing template in InvenTree's template editor. Preview and print a test
after changes.

- **Name:** `{{ part.full_name }}` displays the part name for both model types.
  The `.name` CSS controls font size and placement. Long names may be clipped.
- **Barcode and printed code:** `qr_data` contains the generated code.
  `.barcode` controls the image position and height; `.code` controls the
  human-readable text. Keep the barcode tied to the correct object type rather
  than replacing it with a part name.
- **Placement:** the `.label` container is rotated by 90 degrees. Within it,
  child `left` positions move content along the label length and `top`
  positions move it across the printhead. Keep the barcode and its white margins
  inside the printable area.
- **Barcode options:** the template uses Code 128 with `module_width=0.125`
  and `quiet_zone=1.25` in the barcode generator. The `dpi=609` option controls
  the generated image, not the physical printer resolution. Increasing the
  module width or quiet zone can help readability, but also makes the barcode
  longer; the CSS `max-width` may then scale it down. Verify the printed
  result with the scanner rather than assuming a larger setting helps.
- **Different stock:** adjust the page size, rotated container dimensions and
  positions together, and set matching dimensions in InvenTree. The driver
  resizes the rendered page to 96 pixels wide, preserving its aspect ratio, so
  page dimensions affect both the barcode and the amount of label fed.

InvenTree's [label](https://docs.inventree.org/en/stable/report/labels/) and
[barcode](https://docs.inventree.org/en/stable/report/barcodes/) documentation
describes the available template fields and barcode options.
