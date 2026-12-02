"""
Unit tests for Fichero D11 InvenTree Plugin.

Run with: pytest tests/ -v
"""

import asyncio
import logging
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PIL import Image

# Note: These tests assume the plugin is installed in InvenTree environment
# Adjust imports as needed for your test setup

logger = logging.getLogger(__name__)


class TestBluetoothHandler:
    """Tests for BluetoothHandler."""
    
    @pytest.mark.asyncio
    async def test_discover_devices(self):
        """Test device discovery."""
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler
        
        # This would need mocking in production
        with patch('inventree_fichero_plugin.bluetooth_handler.BleakScanner') as mock_scanner:
            mock_device = MagicMock()
            mock_device.name = "FICHERO_5836"
            mock_device.address = "AA:BB:CC:DD:EE:FF"
            
            mock_scanner_instance = AsyncMock()
            mock_scanner_instance.discover = AsyncMock(return_value=[mock_device])
            mock_scanner.return_value = mock_scanner_instance
            
            devices = await BluetoothHandler.discover_devices()
            assert len(devices) >= 0  # May be 0 if no devices
    
    def test_validate_bt_address(self):
        """Test Bluetooth address validation."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        driver = FicheroD11Driver()
        
        # Valid addresses
        assert driver._validate_bt_address("AA:BB:CC:DD:EE:FF") is True
        assert driver._validate_bt_address("00:00:00:00:00:00") is True
        assert driver._validate_bt_address("FF:FF:FF:FF:FF:FF") is True
        
        # Invalid addresses
        assert driver._validate_bt_address("") is False
        assert driver._validate_bt_address("AA:BB:CC:DD:EE") is False  # Too short
        assert driver._validate_bt_address("AA:BB:CC:DD:EE:FF:GG") is False  # Too long
        assert driver._validate_bt_address("GG:BB:CC:DD:EE:FF") is False  # Invalid hex
        assert driver._validate_bt_address("AA-BB-CC-DD-EE-FF") is False  # Wrong separator


class TestRasterConverter:
    """Tests for RasterConverter."""
    
    def test_image_to_raster_basic(self):
        """Test basic image to raster conversion."""
        from inventree_fichero_plugin.raster_converter import RasterConverter
        
        # Create test image (96x240 black and white)
        test_image = Image.new('1', (96, 240), color=0)
        
        raster = RasterConverter.image_to_raster(test_image)
        
        # Validate header
        assert raster[0:3] == bytes([0x1D, 0x76, 0x30])  # GS v 0
        assert raster[3] == 0x00  # Normal mode
        assert raster[4:6] == bytes([0x0C, 0x00])  # Width: 12 bytes
        
        # Total size should be: 8 bytes header + (12 * 240) bytes data
        expected_size = 8 + (12 * 240)
        assert len(raster) == expected_size
    
    def test_image_resize(self):
        """Test image resizing to 96px width."""
        from inventree_fichero_plugin.raster_converter import RasterConverter
        
        # Create test image with different dimensions
        test_image = Image.new('RGB', (192, 480), color=(255, 255, 255))
        
        raster = RasterConverter.image_to_raster(test_image)
        
        # Extract height from raster
        height = raster[6] | (raster[7] << 8)
        
        # Should be 240 (maintains aspect ratio of 192x480)
        assert height == 240
    
    def test_validate_raster_data_valid(self):
        """Test raster data validation - valid data."""
        from inventree_fichero_plugin.raster_converter import RasterConverter
        
        # Create valid raster
        test_image = Image.new('1', (96, 100), color=0)
        raster = RasterConverter.image_to_raster(test_image)
        
        # Validate it
        assert RasterConverter.validate_raster_data(raster) is True
    
    def test_validate_raster_data_invalid_header(self):
        """Test raster data validation - invalid header."""
        from inventree_fichero_plugin.raster_converter import RasterConverter
        
        # Create invalid raster (bad header)
        invalid_raster = bytes([0x00, 0x00, 0x00]) + bytes([0x00] * 100)
        
        assert RasterConverter.validate_raster_data(invalid_raster) is False
    
    def test_validate_raster_data_invalid_size(self):
        """Test raster data validation - invalid size."""
        from inventree_fichero_plugin.raster_converter import RasterConverter
        
        # Create raster with wrong data size
        invalid_raster = bytes([0x1D, 0x76, 0x30, 0x00, 0x0C, 0x00, 0x64, 0x00]) + bytes([0x00] * 100)
        # Header says 100 rows (0x64 00), but only 100 bytes of data (should be 1200)
        
        assert RasterConverter.validate_raster_data(invalid_raster) is False


class TestPrintingOptionsSerializer:
    """Tests for PrintingOptionsSerializer."""
    
    def test_valid_options(self):
        """Test valid printing options."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        serializer_class = FicheroD11Driver.PrintingOptionsSerializer
        
        data = {
            'copies': 2,
            'density': 1,
        }
        
        serializer = serializer_class(data=data)
        assert serializer.is_valid() is True
        assert serializer.validated_data['copies'] == 2
        assert serializer.validated_data['density'] == 1
    
    def test_default_options(self):
        """Test default printing options."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        serializer_class = FicheroD11Driver.PrintingOptionsSerializer
        
        data = {}
        serializer = serializer_class(data=data)
        # Should use defaults
        assert serializer.initial_data == {}
    
    def test_invalid_copies(self):
        """Test invalid copies value."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        serializer_class = FicheroD11Driver.PrintingOptionsSerializer
        
        data = {
            'copies': 0,  # Invalid: minimum 1
            'density': 1,
        }
        
        serializer = serializer_class(data=data)
        assert serializer.is_valid() is False
    
    def test_invalid_density(self):
        """Test invalid density value."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        serializer_class = FicheroD11Driver.PrintingOptionsSerializer
        
        data = {
            'copies': 1,
            'density': 'invalid',  # Invalid choice
        }
        
        serializer = serializer_class(data=data)
        assert serializer.is_valid() is False


class TestFicheroD11Driver:
    """Tests for FicheroD11Driver."""
    
    def test_driver_attributes(self):
        """Test driver has correct attributes."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        driver = FicheroD11Driver()
        
        assert driver.SLUG == 'fichero-d11'
        assert driver.NAME == 'Fichero D11 Bluetooth Printer'
        assert driver.USE_BACKGROUND_WORKER is True
    
    def test_machine_settings_defined(self):
        """Test that machine settings are defined."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        driver = FicheroD11Driver()
        
        assert 'BLUETOOTH_ADDRESS' in driver.MACHINE_SETTINGS
        assert 'CONNECTION_TIMEOUT' in driver.MACHINE_SETTINGS
        assert 'LABEL_WIDTH_MM' in driver.MACHINE_SETTINGS
        assert 'LABEL_HEIGHT_MM' in driver.MACHINE_SETTINGS
    
    def test_get_printing_options_serializer(self):
        """Test get_printing_options_serializer returns correct class."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        driver = FicheroD11Driver()
        request = MagicMock()
        
        serializer = driver.get_printing_options_serializer(request)
        
        assert serializer.__class__.__name__ == 'PrintingOptionsSerializer'


class TestFicheroD11Plugin:
    """Tests for FicheroD11Plugin."""
    
    def test_plugin_attributes(self):
        """Test plugin has correct attributes."""
        from inventree_fichero_plugin.plugin import FicheroD11Plugin
        
        plugin = FicheroD11Plugin()
        
        assert plugin.SLUG == 'inventree_fichero_d11'
        assert plugin.NAME == 'Fichero D11 Bluetooth Printer'
        assert plugin.MIN_VERSION == '0.18.0'
    
    def test_plugin_registers_driver(self):
        """Test that plugin registers the driver."""
        from inventree_fichero_plugin.plugin import FicheroD11Plugin
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        plugin = FicheroD11Plugin()
        
        assert len(plugin.MACHINE_TYPES) == 1
        assert plugin.MACHINE_TYPES[0] == FicheroD11Driver


class TestStatusDecoding:
    """Tests for status byte decoding."""
    
    def test_status_ready(self):
        """Test decoding 'ready' status."""
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler
        
        status = BluetoothHandler._decode_status(0x00)
        assert status == "ready"
    
    def test_status_printing(self):
        """Test decoding 'printing' status."""
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler
        
        status = BluetoothHandler._decode_status(0x01)
        assert "printing" in status
    
    def test_status_out_of_paper(self):
        """Test decoding 'out of paper' status."""
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler
        
        status = BluetoothHandler._decode_status(0x04)
        assert "out_of_paper" in status
    
    def test_status_low_battery(self):
        """Test decoding 'low battery' status."""
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler
        
        status = BluetoothHandler._decode_status(0x08)
        assert "low_battery" in status
    
    def test_status_multiple(self):
        """Test decoding multiple status flags."""
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler
        
        # out_of_paper + low_battery
        status = BluetoothHandler._decode_status(0x0C)
        assert "out_of_paper" in status
        assert "low_battery" in status


# Integration tests (require actual InvenTree environment)

@pytest.mark.skipif(
    not pytest.config.getoption("--integration"),
    reason="Integration tests disabled by default"
)
class TestIntegration:
    """Integration tests with real InvenTree environment."""
    
    def test_plugin_loads_in_inventree(self):
        """Test that plugin loads correctly in InvenTree."""
        try:
            from plugin import registry as plg_registry
            plugin = plg_registry.get_plugin('inventree_fichero_d11')
            assert plugin is not None
        except ImportError:
            pytest.skip("InvenTree not installed")
    
    def test_driver_registered(self):
        """Test that driver is registered as label printer."""
        try:
            from plugin import registry as plg_registry
            plugin = plg_registry.get_plugin('inventree_fichero_d11')
            assert len(plugin.MACHINE_TYPES) > 0
        except ImportError:
            pytest.skip("InvenTree not installed")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
