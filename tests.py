"""
Unit tests for Fichero D11 InvenTree Plugin.

Run with: pytest tests/ -v
"""

import asyncio
import importlib
import logging
import sys
from importlib.metadata import distribution
from io import BytesIO
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PIL import Image

# Note: These tests assume the plugin is installed in InvenTree environment
# Adjust imports as needed for your test setup

logger = logging.getLogger(__name__)


@pytest.mark.usefixtures("inventree_api_stubs")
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
            assert devices == [("FICHERO_5836", "AA:BB:CC:DD:EE:FF")]
    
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
        assert driver._validate_bt_address("+1:BB:CC:DD:EE:FF") is False

    @pytest.mark.asyncio
    async def test_ble_responses_arrive_by_notification(self):
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler

        handler = BluetoothHandler("AA:BB:CC:DD:EE:FF")
        handler.write_char = "write"
        handler.client = MagicMock(is_connected=True)

        async def write(_characteristic, data, response):
            assert data == b"command"
            assert response is False
            handler._on_notification(None, bytearray(b"OK"))

        handler.client.write_gatt_char = AsyncMock(side_effect=write)
        assert await handler.send_command(b"command", read_response=True) == b"OK"

    @pytest.mark.asyncio
    async def test_connection_rejects_unknown_service(self):
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler

        handler = BluetoothHandler("AA:BB:CC:DD:EE:FF")
        handler.client = MagicMock(is_connected=True)
        handler.client.services.get_service.return_value = None
        with pytest.raises(RuntimeError, match="No supported Fichero BLE service"):
            await handler._discover_service()

    @pytest.mark.asyncio
    async def test_notification_timeout_is_not_reported_as_success(self):
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler

        handler = BluetoothHandler("AA:BB:CC:DD:EE:FF")
        handler.write_char = "write"
        handler.client = MagicMock(is_connected=True)
        handler.client.write_gatt_char = AsyncMock()
        with pytest.raises(asyncio.TimeoutError):
            await handler.send_command(b"command", read_response=True, timeout=0.01)

    @pytest.mark.asyncio
    async def test_raster_is_split_to_ble_write_limit(self):
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler

        handler = BluetoothHandler("AA:BB:CC:DD:EE:FF")
        handler._chunk_size = 20
        handler.send_command = AsyncMock()
        assert await handler.send_raster_data(bytes(range(43)))
        assert [len(call.args[0]) for call in handler.send_command.await_args_list] == [20, 20, 3]

    @pytest.mark.asyncio
    async def test_stop_requires_printer_acknowledgement(self):
        from inventree_fichero_plugin.bluetooth_handler import BluetoothHandler

        handler = BluetoothHandler("AA:BB:CC:DD:EE:FF")
        handler.send_command = AsyncMock(return_value=b"unexpected")
        assert not await handler.disable_printer()
        handler.send_command.return_value = b"\xaa"
        assert await handler.disable_printer()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "platform,error_name,details,should_retry",
        [
            ("linux", "org.bluez.Error.NotAvailable", "br-connection-profile-unavailable", True),
            ("win32", "org.bluez.Error.NotAvailable", "br-connection-profile-unavailable", False),
            ("linux", "org.bluez.Error.Failed", "br-connection-profile-unavailable", False),
            ("linux", "org.bluez.Error.NotAvailable", "other", False),
        ],
    )
    async def test_only_specific_linux_connection_error_retries(
        self, monkeypatch, platform, error_name, details, should_retry
    ):
        from bleak.exc import BleakDBusError
        from inventree_fichero_plugin import bluetooth_handler

        initial = MagicMock(is_connected=False)
        initial.connect = AsyncMock(side_effect=BleakDBusError(error_name, [details]))
        recovered = MagicMock(is_connected=True)
        recovered.start_notify = AsyncMock()
        retry = AsyncMock(return_value=recovered)
        fallback = ModuleType("inventree_fichero_plugin.bluez_fallback")
        fallback.connect_le = retry
        monkeypatch.setitem(sys.modules, fallback.__name__, fallback)
        monkeypatch.setattr(bluetooth_handler.sys, "platform", platform)
        monkeypatch.setattr(bluetooth_handler, "BleakClient", lambda address: initial)
        handler = bluetooth_handler.BluetoothHandler("AA:BB:CC:DD:EE:FF")
        handler._discover_service = AsyncMock()
        assert await handler.connect() is should_retry
        assert retry.await_count == int(should_retry)
        if should_retry:
            recovered.start_notify.assert_awaited_once()


@pytest.fixture
def bluez_fallback(monkeypatch):
    """Provide fake Linux D-Bus modules so these tests also run on Windows."""
    manager_module = ModuleType("bleak.backends.bluezdbus.manager")
    manager_module.get_global_bluez_manager = AsyncMock()
    utils = ModuleType("bleak.backends.bluezdbus.utils")
    utils.assert_reply = lambda reply: None
    dbus = ModuleType("dbus_fast")
    dbus.BusType = SimpleNamespace(SYSTEM="system")
    dbus.Message = lambda **kwargs: SimpleNamespace(**kwargs)
    dbus.Variant = lambda signature, value: SimpleNamespace(signature=signature, value=value)
    aio = ModuleType("dbus_fast.aio")
    aio.MessageBus = MagicMock()
    for module in (manager_module, utils, dbus, aio):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.delitem(sys.modules, "inventree_fichero_plugin.bluez_fallback", raising=False)
    module = importlib.import_module("inventree_fichero_plugin.bluez_fallback")
    yield module
    sys.modules.pop("inventree_fichero_plugin.bluez_fallback", None)


@pytest.mark.usefixtures("inventree_api_stubs")
class TestBluezFallback:
    @pytest.fixture
    def setup_connection(self, bluez_fallback, monkeypatch):
        module = bluez_fallback
        address = "AA:BB:CC:DD:EE:FF"
        adapter = "/org/bluez/hci0"
        path = f"{adapter}/dev_AA_BB_CC_DD_EE_FF"
        device = MagicMock(address=address, details={
            "path": path, "props": {"Adapter": adapter, "AddressType": "random"},
        })
        monkeypatch.setattr(module.BleakScanner, "find_device_by_address", AsyncMock(return_value=device))
        existing = {
            "Paired": SimpleNamespace(value=False),
            "Trusted": SimpleNamespace(value=False),
            "Connected": SimpleNamespace(value=False),
        }
        bus = MagicMock()
        bus.connect = AsyncMock()
        messages = []

        async def send(message):
            messages.append(message)
            if message.member == "GetManagedObjects":
                return SimpleNamespace(body=[{path: {"org.bluez.Device1": existing}}])
            if message.member == "ConnectDevice":
                return SimpleNamespace(body=[path])
            return SimpleNamespace(body=[])

        bus.call = AsyncMock(side_effect=send)
        module.MessageBus.return_value = bus
        manager = MagicMock()
        manager.is_connected.return_value = True
        module.get_global_bluez_manager.return_value = manager
        client = MagicMock()
        client.connect = AsyncMock()
        monkeypatch.setattr(module, "BleakClient", MagicMock(return_value=client))
        return SimpleNamespace(
            module=module, address=address, path=path, device=device, existing=existing,
            bus=bus, messages=messages, client=client,
        )

    @pytest.mark.asyncio
    async def test_reconnects_with_scanned_adapter_and_address_type(self, setup_connection):
        ctx = setup_connection
        assert await ctx.module.connect_le(ctx.address, 1) is ctx.client
        assert [msg.member for msg in ctx.messages] == [
            "GetManagedObjects", "RemoveDevice", "ConnectDevice",
        ]
        connect = ctx.messages[-1]
        assert connect.path == "/org/bluez/hci0"
        assert connect.body[0]["Address"].value == ctx.address
        assert connect.body[0]["AddressType"].value == "random"
        ctx.module.BleakClient.assert_called_once_with(ctx.device)
        ctx.client.connect.assert_awaited_once()
        ctx.bus.disconnect.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("protected", ["Paired", "Bonded", "Trusted", "Connected", "missing"])
    async def test_refuses_to_remove_protected_or_unknown_device(self, setup_connection, protected):
        ctx = setup_connection
        if protected == "missing":
            del ctx.existing["Paired"]
        else:
            ctx.existing[protected] = SimpleNamespace(value=True)
        with pytest.raises(RuntimeError, match="Refusing to remove"):
            await ctx.module.connect_le(ctx.address, 1)
        assert [msg.member for msg in ctx.messages] == ["GetManagedObjects"]
        ctx.bus.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_disconnects_if_bleak_handoff_fails(self, setup_connection):
        ctx = setup_connection
        ctx.client.connect.side_effect = RuntimeError("service discovery failed")
        with pytest.raises(RuntimeError, match="service discovery failed"):
            await ctx.module.connect_le(ctx.address, 1)
        assert ctx.messages[-1].member == "Disconnect"
        assert ctx.messages[-1].path == ctx.path
        ctx.bus.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_rejects_missing_address_type(self, setup_connection):
        ctx = setup_connection
        del ctx.device.details["props"]["AddressType"]
        with pytest.raises(RuntimeError, match="address type"):
            await ctx.module.connect_le(ctx.address, 1)
        ctx.bus.call.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_dbus_connection_error_is_not_reported_as_success(self, setup_connection):
        from bleak.exc import BleakDBusError

        ctx = setup_connection
        send = ctx.bus.call.side_effect

        async def fail_connect(message):
            if message.member == "ConnectDevice":
                raise BleakDBusError("org.freedesktop.DBus.Error.UnknownMethod", ["Not enabled"])
            return await send(message)

        ctx.bus.call.side_effect = fail_connect
        with pytest.raises(BleakDBusError, match="UnknownMethod"):
            await ctx.module.connect_le(ctx.address, 1)
        assert all(msg.member != "Disconnect" for msg in ctx.messages)
        ctx.bus.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_disconnects_if_connect_device_times_out(self, setup_connection):
        ctx = setup_connection
        send = ctx.bus.call.side_effect

        async def wait_on_connect(message):
            if message.member == "ConnectDevice":
                await asyncio.sleep(10)
            return await send(message)

        ctx.bus.call.side_effect = wait_on_connect
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(ctx.module.connect_le(ctx.address, 1), 0.05)
        assert ctx.messages[-1].member == "Disconnect"
        ctx.bus.disconnect.assert_called_once()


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
        assert raster[8:] == b"\xff" * (12 * 240)

    def test_white_and_single_black_pixel(self):
        from inventree_fichero_plugin.raster_converter import RasterConverter

        image = Image.new("1", (96, 1), color=1)
        assert RasterConverter.image_to_raster(image)[8:] == b"\x00" * 12
        image.putpixel((0, 0), 0)
        assert RasterConverter.image_to_raster(image)[8:] == b"\x80" + b"\x00" * 11
    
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


@pytest.mark.usefixtures("inventree_api_stubs")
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


@pytest.mark.usefixtures("inventree_api_stubs")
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
    
    def test_get_printing_options_serializer(self):
        """Test get_printing_options_serializer returns correct class."""
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        driver = FicheroD11Driver()
        request = MagicMock()
        
        serializer = driver.get_printing_options_serializer(request)
        
        assert serializer.__class__.__name__ == 'PrintingOptionsSerializer'

    @pytest.mark.parametrize("item_count", [0, 2])
    @pytest.mark.parametrize("as_queryset", [False, True])
    def test_batch_print_accepts_lists_and_querysets(self, item_count, as_queryset):
        from django.db.models import QuerySet
        from inventree_fichero_plugin.driver import FicheroD11Driver

        driver = FicheroD11Driver()
        driver.print_label = MagicMock()
        machine, label = MagicMock(), MagicMock()
        items = [MagicMock() for _ in range(item_count)]
        if as_queryset:
            batch = MagicMock(spec=QuerySet)
            batch.__len__.return_value = len(items)
            batch.__iter__.return_value = iter(items)
        else:
            batch = items
        driver.print_labels(machine, label, batch, printing_options={"copies": 1})
        assert [call.args for call in driver.print_label.call_args_list] == [
            (machine, label, item) for item in items
        ]
        assert all(
            call.kwargs == {"printing_options": {"copies": 1}}
            for call in driver.print_label.call_args_list
        )

    @pytest.mark.asyncio
    async def test_print_sequence_repeats_per_copy(self, monkeypatch):
        from inventree_fichero_plugin.driver import FicheroD11Driver

        handler = MagicMock()
        for name in ("connect", "set_density", "wakeup", "enable_printer",
                     "send_raster_data", "form_feed", "disable_printer", "disconnect"):
            setattr(handler, name, AsyncMock(return_value=True))
        handler.set_paper_type = AsyncMock()
        handler.get_device_info = AsyncMock(return_value={"status_readable": "ready"})
        calls = []
        for name in ("set_paper_type", "wakeup", "enable_printer",
                     "send_raster_data", "form_feed", "disable_printer"):
            getattr(handler, name).side_effect = lambda *args, name=name: calls.append(name) or True
        monkeypatch.setattr("inventree_fichero_plugin.driver.BluetoothHandler", lambda *args, **kwargs: handler)
        monkeypatch.setattr("inventree_fichero_plugin.driver.asyncio.sleep", AsyncMock())
        await FicheroD11Driver()._async_print(
            bt_address="AA:BB:CC:DD:EE:FF", timeout=10,
            image=Image.new("1", (96, 1), color=1), density=1, copies=2, machine=MagicMock()
        )
        assert calls == ["set_paper_type", "wakeup", "enable_printer", "send_raster_data",
                         "form_feed", "disable_printer"] * 2
        handler.disconnect.assert_awaited_once()

    def test_driver_settings_use_driver_scope(self, monkeypatch):
        from inventree_fichero_plugin.driver import FicheroD11Driver

        driver = FicheroD11Driver()
        machine = MagicMock()
        machine.get_setting.side_effect = lambda key, scope: {
            "BLUETOOTH_ADDRESS": "AA:BB:CC:DD:EE:FF", "CONNECTION_TIMEOUT": 10
        }[key] if scope == "D" else None
        driver.render_to_png = MagicMock(return_value=Image.new("1", (96, 1)))
        driver._print_to_device = MagicMock()
        driver.print_label(machine, MagicMock(), MagicMock())
        assert [call.args for call in machine.get_setting.call_args_list] == [
            ("BLUETOOTH_ADDRESS", "D"), ("CONNECTION_TIMEOUT", "D")
        ]

    def test_failed_render_does_not_send_a_blank_label(self):
        from inventree_fichero_plugin.driver import FicheroD11Driver

        driver = FicheroD11Driver()
        driver.render_to_png = MagicMock(return_value=None)
        driver._print_to_device = MagicMock()
        with pytest.raises(ValueError, match="Failed to convert"):
            driver.print_label(MagicMock(), MagicMock(), MagicMock())
        driver._print_to_device.assert_not_called()


@pytest.mark.usefixtures("inventree_api_stubs")
class TestFicheroD11Plugin:
    """Tests for FicheroD11Plugin."""
    
    def test_plugin_attributes(self):
        """Test plugin has correct attributes."""
        from inventree_fichero_plugin.plugin import FicheroD11Plugin
        
        plugin = FicheroD11Plugin()
        
        assert plugin.SLUG == 'inventree_fichero_d11'
        assert plugin.NAME == 'Fichero D11 Bluetooth Printer'
        assert plugin.MIN_VERSION == '1.7.2'
    
    def test_plugin_registers_driver(self):
        """Test that plugin registers the driver."""
        from inventree_fichero_plugin.plugin import FicheroD11Plugin
        from inventree_fichero_plugin.driver import FicheroD11Driver
        
        plugin = FicheroD11Plugin()
        
        assert plugin.get_machine_drivers() == [FicheroD11Driver]

    def test_browser_action_is_limited_to_supported_items(self):
        from inventree_fichero_plugin.plugin import FicheroD11Plugin

        plugin = FicheroD11Plugin()
        plugin.plugin_static_file = lambda name: f'/static/plugins/inventree_fichero_d11/{name}'
        request = SimpleNamespace(headers={})
        context = {'target_model': 'part', 'target_id': '11'}
        assert plugin.get_ui_primary_actions(request, context)[0]['source'] == (
            '/static/plugins/inventree_fichero_d11/browser-action.js:openPrinter'
        )
        request.headers['X-Fichero-Companion'] = '1'
        action = plugin.get_ui_primary_actions(request, context)
        assert len(action) == 1
        assert action[0]['context'] == {'model': 'part', 'item_id': 11}
        assert action[0]['source'] == '/__fichero__/action.js:openPrinter'
        for invalid in (
            {'target_model': 'company', 'target_id': '11'},
            {'target_model': 'stockitem', 'target_id': '-1'},
            {'target_model': 'part', 'target_id': None},
            {'target_model': 'part', 'target_id': '²'},
        ):
            assert plugin.get_ui_primary_actions(request, invalid) == []
        assert plugin.get_ui_primary_actions(
            request, {'target_model': 'stockitem', 'target_id': 3}
        )[0]['context'] == {'model': 'stockitem', 'item_id': 3}

    def test_installed_entry_point_loads_plugin(self):
        from inventree_fichero_plugin.plugin import FicheroD11Plugin

        entries = [
            entry for entry in distribution("inventree-fichero-plugin").entry_points
            if entry.group == "inventree_plugins" and entry.name == "fichero_d11"
        ]
        assert len(entries) == 1
        assert next(iter(entries)).load() is FicheroD11Plugin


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

class TestIntegration:
    """Integration tests with real InvenTree environment."""

    @pytest.fixture(autouse=True)
    def require_integration(self, request):
        if not request.config.getoption("--integration"):
            pytest.skip("Integration tests disabled by default")
    
    def test_plugin_loads_in_inventree(self):
        """Test that plugin loads correctly in InvenTree."""
        from plugin import registry as plg_registry
        plugin = plg_registry.get_plugin('inventree_fichero_d11')
        assert plugin is not None
    
    def test_driver_registered(self):
        """Test that driver is registered as label printer."""
        from plugin import registry as plg_registry
        plugin = plg_registry.get_plugin('inventree_fichero_d11')
        assert plugin.get_machine_drivers()


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
