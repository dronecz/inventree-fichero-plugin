"""
Bluetooth communication handler for Fichero D11s printer.

Handles BLE communication with the printer.
"""

import asyncio
import logging
import sys
from typing import Optional, Tuple

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakDBusError

logger = logging.getLogger('inventree_fichero.bluetooth')

# BLE Service and Characteristics (using standard UART service)
FICHERO_BLE_SERVICE = "0000ff00-0000-1000-8000-00805f9b34fb"
FICHERO_WRITE_CHAR = "ff02"
FICHERO_READ_CHAR = "ff01"

# Fallback services if primary doesn't work
FICHERO_SERVICES = [
    ("0000ff00-0000-1000-8000-00805f9b34fb", "ff02", "ff01"),
    ("000018f0-0000-1000-8000-00805f9b34fb", "2af1", "2af0"),
]

# Protocol Command Constants
class FicheroCommands:
    """Fichero D11s protocol commands."""
    
    # Info commands
    GET_MODEL = bytes([0x10, 0xFF, 0x20, 0xF0])
    GET_FIRMWARE = bytes([0x10, 0xFF, 0x20, 0xF1])
    GET_SERIAL = bytes([0x10, 0xFF, 0x20, 0xF2])
    GET_BATTERY = bytes([0x10, 0xFF, 0x50, 0xF1])
    GET_STATUS = bytes([0x10, 0xFF, 0x40])
    GET_ALL_INFO = bytes([0x10, 0xFF, 0x70])
    
    # Config commands
    SET_DENSITY_BASE = bytes([0x10, 0xFF, 0x10, 0x00])
    SET_PAPER_TYPE = bytes([0x10, 0xFF, 0x84, 0x00])
    
    # Print control (AiYin D11s specific)
    PRINTER_ENABLE = bytes([0x10, 0xFF, 0xFE, 0x01])
    PRINTER_DISABLE = bytes([0x10, 0xFF, 0xFE, 0x45])
    
    # Wakeup and feed
    WAKEUP = bytes([0x00] * 12)
    FORM_FEED = bytes([0x1D, 0x0C])


class BluetoothHandler:
    """Handle Bluetooth communication with Fichero D11s printer."""
    
    def __init__(self, bt_address: str, timeout: float = 10.0):
        """
        Initialize Bluetooth handler.
        
        Args:
            bt_address: Bluetooth MAC address (XX:XX:XX:XX:XX:XX)
            timeout: Connection timeout in seconds
        """
        self.bt_address = bt_address
        self.timeout = timeout
        self.client: Optional[BleakClient] = None
        self.write_char: Optional[str] = None
        self.read_char: Optional[str] = None
        self._chunk_size = 20
        self._response = bytearray()
        self._response_event = asyncio.Event()
        self._command_lock = asyncio.Lock()

    def _on_notification(self, _sender, data: bytearray) -> None:
        self._response.extend(data)
        self._response_event.set()
    
    async def connect(self) -> bool:
        """
        Connect to Fichero device via BLE.
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            self.client = BleakClient(self.bt_address)
            try:
                await asyncio.wait_for(self.client.connect(), timeout=self.timeout)
            except BleakDBusError as exc:
                if not (
                    sys.platform == "linux"
                    and exc.dbus_error == "org.bluez.Error.NotAvailable"
                    and exc.dbus_error_details == "br-connection-profile-unavailable"
                ):
                    raise
                logger.warning("BlueZ selected BR/EDR; trying an experimental LE connection")
                from .bluez_fallback import connect_le

                self.client = await asyncio.wait_for(
                    connect_le(self.bt_address, self.timeout), timeout=self.timeout * 2
                )
            logger.info(f"Connected to Fichero at {self.bt_address}")
            
            # Try to find the right service and characteristics
            await self._discover_service()
            await self.client.start_notify(self.read_char, self._on_notification)
            return True
            
        except asyncio.TimeoutError:
            logger.error(f"Connection timeout to {self.bt_address}")
            await self.disconnect()
            return False
        except Exception as e:
            logger.error(f"Connection error: {e}")
            await self.disconnect()
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from device."""
        if self.client and self.client.is_connected:
            try:
                await self.client.disconnect()
                logger.info(f"Disconnected from {self.bt_address}")
            except Exception as e:
                logger.warning(f"Disconnect error: {e}")
    
    async def _discover_service(self) -> bool:
        """
        Discover correct service and characteristics.
        
        Returns:
            True if service found, False otherwise
        """
        if not self.client or not self.client.is_connected:
            raise RuntimeError("Not connected to device")

        for service_uuid, write_char, read_char in FICHERO_SERVICES:
            service = self.client.services.get_service(service_uuid)
            if service:
                write_uuid = f"0000{write_char}-0000-1000-8000-00805f9b34fb"
                read_uuid = f"0000{read_char}-0000-1000-8000-00805f9b34fb"
                write_characteristic = service.get_characteristic(write_uuid)
                if write_characteristic and service.get_characteristic(read_uuid):
                    self.write_char = write_uuid
                    self.read_char = read_uuid
                    self._chunk_size = min(200, write_characteristic.max_write_without_response_size)
                    if self._chunk_size < 1:
                        raise RuntimeError("Invalid BLE write size")
                    logger.info("Found service: %s", service_uuid)
                    return True
        raise RuntimeError("No supported Fichero BLE service found")
    
    async def send_command(self, cmd: bytes, read_response: bool = False, timeout: float = 2.0) -> Optional[bytes]:
        """
        Send command to printer and optionally read response.
        
        Args:
            cmd: Command bytes to send
            read_response: Whether to wait for and read response
            
        Returns:
            Response bytes if read_response=True, None otherwise
        """
        if not self.client or not self.client.is_connected:
            raise RuntimeError("Not connected to device")
        
        if not self.write_char:
            raise RuntimeError("Service not discovered")
        
        async with self._command_lock:
            if read_response:
                self._response.clear()
                self._response_event.clear()
            await self.client.write_gatt_char(self.write_char, cmd, response=False)
            if read_response:
                await asyncio.wait_for(self._response_event.wait(), timeout=timeout)
                await asyncio.sleep(0.05)
                return bytes(self._response)
            return None
    
    async def get_device_info(self) -> dict:
        """
        Query device information and status.
        
        Returns:
            Dictionary with device info
        """
        info = {
            'model': None,
            'firmware': None,
            'serial': None,
            'battery_percent': None,
            'battery_status': None,
            'status': None,
            'status_readable': None,
        }
        
        response = await self.send_command(FicheroCommands.GET_STATUS, read_response=True)
        if not response:
            raise RuntimeError("Printer returned an empty status response")
        info['status'] = response[-1]
        info['status_readable'] = self._decode_status(response[-1])
        
        return info
    
    async def set_density(self, density: int) -> bool:
        """
        Set print density.
        
        Args:
            density: 0=light, 1=medium, 2=dark
            
        Returns:
            True if successful
        """
        if density not in (0, 1, 2):
            raise ValueError(f"Invalid density: {density}")
        
        cmd = FicheroCommands.SET_DENSITY_BASE + bytes([density])
        
        try:
            response = await self.send_command(cmd, read_response=True)
            if response != b"OK":
                raise RuntimeError(f"Unexpected density response: {response!r}")
            logger.info(f"Set density to {density}")
            return True
        except Exception as e:
            logger.error(f"Failed to set density: {e}")
            return False
    
    async def enable_printer(self) -> bool:
        """Enable printer (AiYin D11s specific)."""
        try:
            await self.send_command(FicheroCommands.PRINTER_ENABLE)
            logger.info("Printer enabled")
            return True
        except Exception as e:
            logger.error(f"Failed to enable printer: {e}")
            return False

    async def set_paper_type(self) -> None:
        response = await self.send_command(FicheroCommands.SET_PAPER_TYPE, read_response=True)
        if response != b"OK":
            raise RuntimeError(f"Unexpected paper type response: {response!r}")
    
    async def disable_printer(self) -> bool:
        """Disable printer and wait for completion."""
        try:
            response = await self.send_command(
                FicheroCommands.PRINTER_DISABLE, read_response=True, timeout=60.0
            )
            if not response or not (response.startswith(b"OK") or response[0] == 0xAA):
                raise RuntimeError(f"Unexpected stop response: {response!r}")
            logger.info("Printer disabled")
            return True
        except Exception as e:
            logger.error(f"Failed to disable printer: {e}")
            return False
    
    async def send_raster_data(self, raster_data: bytes) -> bool:
        """
        Send raster image data to printer.
        
        Args:
            raster_data: Raster data with GS v 0 header
            
        Returns:
            True if successful
        """
        try:
            # May need to split large data into chunks
            chunk_size = self._chunk_size
            for i in range(0, len(raster_data), chunk_size):
                chunk = raster_data[i:i + chunk_size]
                await self.send_command(chunk)
                await asyncio.sleep(0.02)
            
            logger.info(f"Sent {len(raster_data)} bytes of raster data")
            return True
        except Exception as e:
            logger.error(f"Failed to send raster data: {e}")
            return False
    
    async def form_feed(self) -> bool:
        """Send form feed command."""
        try:
            await self.send_command(FicheroCommands.FORM_FEED)
            logger.debug("Form feed sent")
            return True
        except Exception as e:
            logger.error(f"Form feed error: {e}")
            return False
    
    async def wakeup(self) -> bool:
        """Send wakeup command."""
        try:
            await self.send_command(FicheroCommands.WAKEUP)
            await asyncio.sleep(0.5)  # Allow device to wake
            logger.debug("Wakeup sent")
            return True
        except Exception as e:
            logger.error(f"Wakeup error: {e}")
            return False
    
    @staticmethod
    def _decode_status(status_byte: int) -> str:
        """Decode status byte bitmask."""
        status_flags = []
        
        if status_byte & 0x01:
            status_flags.append("printing")
        if status_byte & 0x02:
            status_flags.append("cover_open")
        if status_byte & 0x04:
            status_flags.append("out_of_paper")
        if status_byte & 0x08:
            status_flags.append("low_battery")
        if status_byte & (0x10 | 0x40):
            status_flags.append("overheated")
        if status_byte & 0x20:
            status_flags.append("charging")
        
        if not status_flags:
            return "ready"
        
        return ", ".join(status_flags)
    
    @staticmethod
    async def discover_devices() -> list[Tuple[str, str]]:
        """
        Discover Fichero devices via BLE.
        
        Returns:
            List of (name, address) tuples
        """
        try:
            scanner = BleakScanner()
            devices = await scanner.discover()
            
            fichero_devices = []
            for device in devices:
                if device.name and ('FICHERO' in device.name or 'D11' in device.name):
                    fichero_devices.append((device.name, device.address))
                    logger.info(f"Found: {device.name} at {device.address}")
            
            return fichero_devices
            
        except Exception as e:
            logger.error(f"Discovery error: {e}")
            return []
