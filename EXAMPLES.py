"""Legacy examples: settings and API examples may be outdated. See README.md.
Configuration and usage examples for Fichero D11 InvenTree Plugin.

This file demonstrates how to configure and use the plugin.
"""

# ============================================================================
# 1. LABEL TEMPLATE EXAMPLE
# ============================================================================
# Create this in Admin Center > Label Templates

LABEL_TEMPLATE_BASIC = """
<style>
  @page {
    width: 30mm;
    height: 12mm;
    margin: 0;
    padding: 1mm;
  }
  
  body {
    font-family: Arial, sans-serif;
    margin: 0;
    height: 100%;
    display: flex;
    flex-direction: column;
    justify-content: center;
  }
  
  .part-name {
    font-weight: bold;
    font-size: 10pt;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  
  .part-id {
    font-size: 7pt;
    color: #333;
  }
</style>

<div class="part-name">{{ part.name }}</div>
<div class="part-id">SKU: {{ part.SKU }}</div>
"""

LABEL_TEMPLATE_WITH_QR = """
<style>
  @page {
    width: 30mm;
    height: 12mm;
    margin: 0;
    padding: 0.5mm;
  }
  
  body {
    display: grid;
    grid-template-columns: 10mm 1fr;
    gap: 1mm;
    height: 100%;
    align-items: center;
  }
  
  .qr {
    width: 10mm;
    height: 10mm;
  }
  
  .info {
    font-family: Arial, sans-serif;
    display: flex;
    flex-direction: column;
    justify-content: center;
  }
  
  .part-name {
    font-weight: bold;
    font-size: 9pt;
  }
  
  .part-id {
    font-size: 6pt;
  }
</style>

{% load barcode %}
<img class="qr" src="{% qrcode part.pk %}"/>

<div class="info">
  <div class="part-name">{{ part.name|truncatewords:2 }}</div>
  <div class="part-id">{{ part.SKU }}</div>
</div>
"""

LABEL_TEMPLATE_LOCATION = """
<style>
  @page {
    width: 30mm;
    height: 12mm;
    margin: 0;
    padding: 1.5mm;
  }
  
  body {
    font-family: Arial, sans-serif;
    text-align: center;
  }
  
  .location-name {
    font-weight: bold;
    font-size: 11pt;
  }
  
  .location-id {
    font-size: 8pt;
  }
  
  .parent-location {
    font-size: 6pt;
    color: #666;
  }
</style>

<div class="location-name">{{ location.name }}</div>
<div class="location-id">ID: {{ location.id }}</div>
<div class="parent-location">{{ location.parent }}</div>
"""

# ============================================================================
# 2. PROGRAMMATIC USAGE (Python)
# ============================================================================

# Example: Print labels via InvenTree API

```python
import inventree

# Connect to InvenTree
api = inventree.InvenTreeAPI(
    "http://localhost:8000",
    token="YOUR_API_TOKEN"
)

# Get the Fichero machine
machines = api.machines.list(driver="fichero-d11")
if not machines:
    print("No Fichero machines configured!")
    exit(1)

machine = machines[0]  # Use first configured printer

# Option 1: Print specific stock items
print("Printing stock items...")
stock_items = api.stock.list(limit=5)
item_ids = [item.pk for item in stock_items]

# Get a label template
templates = api.report_labels.list()
template = templates[0]

# Print labels
machine.print_labels(
    label=template.pk,
    items=item_ids,
    printing_options={
        'copies': 1,
        'density': 1,  # Medium
    }
)

print("Print job started!")

# Option 2: Print a single item
item = api.stock.list(pk=123)[0]
machine.print_labels(
    label=template.pk,
    items=[item.pk],
    printing_options={'copies': 2}
)
```

# ============================================================================
# 3. DJANGO SHELL EXAMPLE
# ============================================================================

"""
Run with: python manage.py shell

Then:
"""

from machine.models import Machine
from report.models import LabelTemplate
from stock.models import StockItem

# Get the Fichero machine
try:
    machine = Machine.objects.get(slug__contains='fichero')
except Machine.DoesNotExist:
    print("Machine not found!")
    exit(1)

# Get a label template
template = LabelTemplate.objects.first()

# Get items to print
items = StockItem.objects.all()[:10]

# Print via machine
machine.print_labels(
    label=template,
    items=items,
    printing_options={'copies': 1, 'density': 1}
)

print("Labels printing!")

# ============================================================================
# 4. DIRECT DRIVER USAGE
# ============================================================================

"""
Lower-level access to driver (for debugging/testing)
"""

from inventree_fichero_plugin.driver import FicheroD11Driver
from inventree_fichero_plugin.raster_converter import RasterConverter
from PIL import Image

driver = FicheroD11Driver()

# Validate Bluetooth address
address = "AA:BB:CC:DD:EE:FF"
if driver._validate_bt_address(address):
    print(f"Valid address: {address}")
else:
    print(f"Invalid address: {address}")

# Create test image and convert to raster
test_image = Image.new('1', (96, 240), color=255)
raster_data = RasterConverter.image_to_raster(test_image)

# Validate raster
if RasterConverter.validate_raster_data(raster_data):
    print("Raster data valid!")
    print(f"Size: {len(raster_data)} bytes")

# ============================================================================
# 5. DEBUGGING BLUETOOTH CONNECTION
# ============================================================================

"""
Troubleshoot Bluetooth issues
"""

import asyncio
from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler

async def debug_connection():
    # Discover devices
    print("Scanning for Fichero devices...")
    devices = await BluetoothHandler.discover_devices()
    
    for name, address in devices:
        print(f"  Found: {name} at {address}")
    
    if not devices:
        print("  No devices found!")
        return
    
    # Try connecting to first device
    name, address = devices[0]
    print(f"\nConnecting to {name} ({address})...")
    
    handler = BluetoothHandler(address)
    if await handler.connect():
        # Get device info
        info = await handler.get_device_info()
        print(f"  Model: {info.get('model')}")
        print(f"  Firmware: {info.get('firmware')}")
        print(f"  Battery: {info.get('battery_percent')}%")
        print(f"  Status: {info.get('status_readable')}")
        
        await handler.disconnect()
    else:
        print("  Connection failed!")

# Run debug
asyncio.run(debug_connection())

# ============================================================================
# 6. TESTING PRINT SEQUENCE
# ============================================================================

"""
Test printing without label template
"""

import asyncio
from PIL import Image, ImageDraw
from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler
from inventree_fichero_plugin.raster_converter import RasterConverter

async def test_print(bt_address: str):
    # Create test image with text
    image = Image.new('RGB', (96, 240), color='white')
    draw = ImageDraw.Draw(image)
    
    # Draw some text
    draw.text((10, 10), "TEST LABEL", fill='black')
    draw.text((10, 30), "Device: Fichero D11", fill='black')
    
    # Convert to raster
    raster = RasterConverter.image_to_raster(image)
    
    # Connect and print
    handler = BluetoothHandler(bt_address)
    
    try:
        if not await handler.connect():
            print("Connection failed!")
            return False
        
        # Wake up
        await handler.wakeup()
        
        # Set density
        await handler.set_density(1)
        
        # Enable
        if not await handler.enable_printer():
            print("Enable failed!")
            return False
        
        # Send raster
        await handler.send_raster_data(raster)
        
        # Form feed
        await handler.form_feed()
        
        # Disable
        await handler.disable_printer()
        
        print("Print test successful!")
        return True
        
    except Exception as e:
        print(f"Print test failed: {e}")
        return False
    
    finally:
        await handler.disconnect()

# Run test
# asyncio.run(test_print("AA:BB:CC:DD:EE:FF"))

# ============================================================================
# 7. BATCH PRINTING EXAMPLE
# ============================================================================

"""
Print labels for all items in a location
"""

from machine.models import Machine
from report.models import LabelTemplate
from stock.models import StockItem, StockLocation

# Get machine
machine = Machine.objects.get(slug__contains='fichero')
template = LabelTemplate.objects.first()

# Get all items in a location
location = StockLocation.objects.get(name='Main Bin')
items = location.stock_items.all()

print(f"Printing {items.count()} items from {location}...")

# Print all at once
machine.print_labels(
    label=template,
    items=items,
    printing_options={
        'copies': 1,
        'density': 2,  # Dark for better visibility
    }
)

print("Batch print job submitted!")

# ============================================================================
# 8. SETTINGS CONFIGURATION REFERENCE
# ============================================================================

"""
Example settings for different use cases
"""

# Simple label printer setup
SIMPLE_SETUP = {
    'BLUETOOTH_ADDRESS': 'AA:BB:CC:DD:EE:FF',
    'CONNECTION_TIMEOUT': '10',
    'LABEL_WIDTH_MM': '12',
    'LABEL_HEIGHT_MM': '30',
    'AUTO_DISCONNECT': 'true',
}

# Multi-printer setup
PRINTER_1 = {
    'BLUETOOTH_ADDRESS': 'AA:BB:CC:DD:EE:FF',
    'CONNECTION_TIMEOUT': '10',
}

PRINTER_2 = {
    'BLUETOOTH_ADDRESS': 'AA:BB:CC:DD:EE:00',
    'CONNECTION_TIMEOUT': '10',
}

# Fast printing (no disconnect between jobs)
FAST_PRINTING = {
    'BLUETOOTH_ADDRESS': 'AA:BB:CC:DD:EE:FF',
    'CONNECTION_TIMEOUT': '5',
    'AUTO_DISCONNECT': 'false',
}

# Reliable printing (longer timeouts)
RELIABLE_PRINTING = {
    'BLUETOOTH_ADDRESS': 'AA:BB:CC:DD:EE:FF',
    'CONNECTION_TIMEOUT': '30',
    'AUTO_DISCONNECT': 'true',
}

"""
More examples and advanced usage available in:
- README.md - Setup and configuration
- driver.py - Driver implementation details
- tests.py - Testing examples
"""
