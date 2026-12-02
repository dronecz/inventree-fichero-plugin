# Fichero D11 Bluetooth Label Printer Plugin for InvenTree

A production-ready plugin for printing labels directly to Fichero D11s thermal printers over Bluetooth from InvenTree inventory management system.

## Features

- ✅ **Bluetooth Support**: Both BLE and Classic SPP connectivity
- ✅ **Easy Configuration**: Simple setup via Admin Center UI
- ✅ **Density Control**: Light, Medium, Dark print settings
- ✅ **Batch Printing**: Print multiple labels efficiently
- ✅ **Error Handling**: Device status checking and error recovery
- ✅ **Background Processing**: Non-blocking print jobs
- ✅ **Full Protocol Support**: All Fichero D11s commands implemented

## Requirements

- **InvenTree** ≥ 0.18.0 (requires modern UI)
- **Python** ≥ 3.9
- **Fichero D11s** printer with Bluetooth enabled
- **Bluetooth adapter** on host machine

## Installation

### Via pip (Recommended)

```bash
pip install inventree-fichero-plugin
```

Then enable in InvenTree Admin Center > Plugins

### From Source

```bash
git clone https://github.com/inventree/inventree-fichero-plugin.git
cd inventree-fichero-plugin
pip install -e .
```

### Manual (for InvenTree development environment)

```bash
# Copy to InvenTree plugins directory
cp -r inventree_fichero_plugin /path/to/inventree/plugins/

# Or create symlink
ln -s $(pwd)/inventree_fichero_plugin /path/to/inventree/plugins/
```

## Setup

### 1. Find Your Printer's Bluetooth Address

**Windows:**
- Settings > Devices > Bluetooth & devices
- Note the MAC address (e.g., `AA:BB:CC:DD:EE:FF`)

**Linux:**
```bash
bluetoothctl scan on
# Look for FICHERO_* or D11s_* device
```

**macOS:**
- System Settings > Bluetooth
- Find printer name and right-click for details

### 2. Pair the Printer

Pair your Fichero D11s with your computer via Bluetooth settings (before continuing).

### 3. Create Machine in InvenTree

1. Open **Admin Center > Machines**
2. Click **+ Add**
3. Fill in:
   - **Name**: "Fichero D11" (or your preference)
   - **Machine Type**: "Label Printer"
   - **Driver**: "Fichero D11 Bluetooth Printer"
4. Click **Save**
5. Click on the new machine to configure

### 4. Configure Driver Settings

In the machine detail page, fill in **Driver Settings**:

| Setting | Example | Required |
|---------|---------|----------|
| **Bluetooth Device Address** | `AA:BB:CC:DD:EE:FF` | ✅ Yes |
| **Connection Timeout** | `10` | No (default: 10s) |
| **Label Width** | `12` | No (mm) |
| **Label Height** | `30` | No (mm) |
| **Auto-disconnect** | `true` | No |

5. Click **Save**

## Usage

### From InvenTree Web UI

1. Create a **Label Template** (HTML/CSS with WeasyPrint)
2. Select items to print (e.g., Stock Items, Locations)
3. Click **Print Labels**
4. Choose **Machine**: Select your Fichero printer
5. Set **Options**:
   - **Copies**: Number of labels (1-100)
   - **Density**: Light (0), Medium (1), or Dark (2)
6. Click **Print**

### From API

```python
import inventree

# Connect to InvenTree
api = inventree.InvenTreeAPI("http://localhost:8000", token="YOUR_TOKEN")

# Get machine
machines = api.machines.list(driver="fichero-d11")
machine = machines[0]

# Get label template
labels = api.report_labels.list()
label = labels[0]

# Print labels
items = api.stock.list(limit=5)  # Get some items
machine.print_labels(label=label.pk, items=[i.pk for i in items])
```

## Label Template Example

Create a label template in `Admin Center > Label Templates`:

```html
<style>
  @page {
    width: 30mm;
    height: 12mm;
    margin: 0;
    padding: 1mm;
  }
  
  body {
    font-family: Arial, sans-serif;
    font-size: 8pt;
    margin: 0;
  }
  
  .part-name {
    font-weight: bold;
    font-size: 10pt;
  }
  
  .part-id {
    font-size: 7pt;
    color: #333;
  }
</style>

<div class="part-name">{{ part.name }}</div>
<div class="part-id">{{ part.SKU }}</div>
```

## Troubleshooting

### "Connection timeout"

- **Issue**: Plugin can't connect to printer
- **Solutions**:
  - Verify Bluetooth address is correct
  - Ensure printer is powered on and in range
  - Check printer isn't connected to another device
  - Try increasing connection timeout in settings

### "Out of paper" or "Low battery"

- **Issue**: Printer reports error state
- **Solutions**:
  - Refill paper in label printer
  - Charge printer (5V USB-C, ~1A)
  - Check battery percentage in device info

### "Image didn't print"

- **Issue**: Command sent but label doesn't print
- **Solutions**:
  - Check density setting (try Medium = 1)
  - Verify label template renders correctly (test via PDF first)
  - Try printing simple text label first
  - Check printer isn't in error state (`status` command)

### "Bluetooth connection drops"

- **Issue**: Connection lost mid-print
- **Solutions**:
  - Use BLE (more reliable than SPP) if available
  - Reduce distance to printer
  - Check for Bluetooth interference (WiFi, microwaves)
  - Try moving closer to Bluetooth adapter

### "Plugin not loading"

- **Issue**: Plugin doesn't appear in Admin > Plugins
- **Solutions**:
  - Verify InvenTree version ≥ 0.18.0
  - Check plugin directory location
  - Review InvenTree logs for errors
  - Restart InvenTree server

## Configuration Reference

### Machine Settings

```python
MACHINE_SETTINGS = {
    'BLUETOOTH_ADDRESS': {
        'name': 'Bluetooth Device Address',
        'description': 'MAC address (XX:XX:XX:XX:XX:XX)',
        'required': True,
    },
    'CONNECTION_TIMEOUT': {
        'name': 'Connection Timeout (seconds)',
        'description': 'How long to wait for connection',
        'default': '10',
    },
    'LABEL_WIDTH_MM': {
        'name': 'Label Width (mm)',
        'default': '12',  # Standard Fichero label
    },
    'LABEL_HEIGHT_MM': {
        'name': 'Label Height (mm)',
        'default': '30',  # Standard Fichero label
    },
    'AUTO_DISCONNECT': {
        'name': 'Auto-disconnect',
        'description': 'Disconnect after each job',
        'default': 'true',
    },
}
```

### Printing Options

Users can customize:
- **Copies**: 1-100 labels
- **Density**: 0 (light), 1 (medium), 2 (dark)

## Technical Details

### Protocol

- **Command Format**: Binary protocol (ESC/POS compatible)
- **Print Format**: 1-bit raster images (96px wide)
- **Connectivity**: BLE/SPP over Bluetooth
- **Communication**: Async using `bleak` library

### Image Processing

1. **PDF Rendering**: WeasyPrint converts HTML template to PDF
2. **PDF to Image**: Converts to PIL Image (96×240px)
3. **Rasterization**: Converts to 1-bit black & white
4. **Formatting**: Wraps in GS v 0 header
5. **Transmission**: Sends via Bluetooth to printer

### Architecture

```
InvenTree Web UI
       ↓
Label Template (HTML/CSS)
       ↓
WeasyPrint → PDF
       ↓
PDF → PIL Image (96×240px)
       ↓
Rasterization (1-bit)
       ↓
GS v 0 Header + Raster Data
       ↓
Bluetooth (BLE/SPP)
       ↓
Fichero D11s Printer
       ↓
Thermal Label (12mm × 30mm)
```

## Development

### Running Tests

```bash
# Install test dependencies
pip install -e ".[dev]"

# Run tests
pytest tests.py -v

# With integration tests
pytest tests.py -v --integration
```

### Code Structure

```
inventree_fichero_plugin/
├── __init__.py              # Plugin entry point
├── plugin.py                # Main plugin class
├── driver.py                # LabelPrinterBaseDriver implementation
├── bluetooth_handler.py     # Bluetooth communication
├── raster_converter.py      # Image processing
├── tests.py                 # Unit tests
├── setup.py                 # Package configuration
└── README.md               # This file
```

### Adding Features

To extend the plugin:

1. **New printer models**: Modify `bluetooth_handler.py` command constants
2. **Custom printing options**: Add fields to `PrintingOptionsSerializer`
3. **Advanced image processing**: Extend `RasterConverter` class
4. **API endpoints**: Add methods to driver class

## Logging

Enable debug logging to troubleshoot issues:

```python
# In Django settings.py
LOGGING = {
    'loggers': {
        'inventree_fichero': {
            'level': 'DEBUG',
        },
    },
}
```

Then check logs:
```bash
# Docker
docker-compose logs -f inventree

# Or log file
tail -f inventree.log | grep fichero
```

## Performance

### Typical Print Times

- **Single label**: 2-3 seconds (including connection)
- **10 labels**: 20-25 seconds
- **Connection overhead**: ~1 second (cached)
- **Image processing**: <500ms

### Optimization Tips

- **Reuse connection** for batch jobs (auto-managed)
- **Simple label templates** print faster
- **Lower density** reduces print time
- **Keep labels small** (< 100mm height)

## License

MIT License - See LICENSE file

## Contributing

Contributions welcome! Please:

1. Fork repository
2. Create feature branch
3. Write tests
4. Submit pull request

## Support

- **Issues**: https://github.com/inventree/inventree-fichero-plugin/issues
- **Discussions**: https://github.com/inventree/InvenTree/discussions
- **Discord**: https://discord.gg/inventree

## Changelog

### Version 1.0.0 (2024-12-02)

- ✅ Initial release
- ✅ Full BLE/SPP support
- ✅ Density control
- ✅ Batch printing
- ✅ Error handling
- ✅ Comprehensive tests
- ✅ Documentation

---

**Made with ❤️ for InvenTree community**
