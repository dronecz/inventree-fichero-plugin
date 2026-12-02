"""Experimental BlueZ LE-only connection for the BR/EDR profile error."""

import asyncio
import logging

from bleak import BleakClient, BleakScanner
from bleak.backends.bluezdbus.manager import get_global_bluez_manager
from bleak.backends.bluezdbus.utils import assert_reply
from bleak.exc import BleakDBusError
from dbus_fast import BusType, Message, Variant
from dbus_fast.aio import MessageBus

logger = logging.getLogger('inventree_fichero.bluetooth')


async def connect_le(address: str, timeout: float) -> BleakClient:
    """Reconnect using the adapter and address type observed in an LE scan."""
    device = await BleakScanner.find_device_by_address(address, timeout=timeout)
    if device is None:
        raise RuntimeError(f"Could not rediscover {address} for the LE fallback")

    details = device.details
    path = details.get("path")
    props = details.get("props", {})
    address_type = props.get("AddressType")
    adapter = props.get("Adapter")
    if (
        not isinstance(path, str)
        or not isinstance(adapter, str)
        or path != f"{adapter}/dev_{address.upper().replace(':', '_')}"
        or address_type not in ("public", "random")
    ):
        raise RuntimeError("BlueZ scan did not provide a valid adapter, device path and LE address type")

    bus = MessageBus(bus_type=BusType.SYSTEM)
    connection_attempted = False
    connection_confirmed = False
    handed_off = False
    try:
        await bus.connect()

        async def call(path, interface, member, signature="", body=None):
            reply = await bus.call(Message(
                destination="org.bluez", path=path, interface=interface,
                member=member, signature=signature, body=body or [],
            ))
            assert_reply(reply)
            return reply

        reply = await call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        existing = reply.body[0].get(path, {}).get("org.bluez.Device1")
        if existing is not None:
            # RemoveDevice also removes bonding, trust, and other saved properties.
            if (
                any(key not in existing for key in ("Paired", "Trusted", "Connected"))
                or existing["Paired"].value
                or existing["Trusted"].value
                or existing["Connected"].value
                or ("Bonded" in existing and existing["Bonded"].value)
            ):
                raise RuntimeError("Refusing to remove a paired, bonded, trusted, connected or unknown BlueZ device")
            await call(adapter, "org.bluez.Adapter1", "RemoveDevice", "o", [path])

        connection_attempted = True
        try:
            reply = await call(adapter, "org.bluez.Adapter1", "ConnectDevice", "a{sv}", [{
                "Address": Variant("s", address),
                "AddressType": Variant("s", address_type),
            }])
        except BleakDBusError:
            connection_attempted = False
            raise

        connection_confirmed = True
        if reply.body != [path]:
            raise RuntimeError(f"BlueZ returned an unexpected LE device path: {reply.body!r}")

        manager = await get_global_bluez_manager()
        while not manager.is_connected(path):
            await asyncio.sleep(0.05)

        client = BleakClient(device)
        await client.connect()
        handed_off = True
        return client
    finally:
        if connection_attempted and not handed_off:
            if not connection_confirmed:
                logger.warning(
                    "BlueZ LE connection was interrupted before its reply; "
                    "it may complete after cleanup"
                )
            try:
                await asyncio.wait_for(
                    call(path, "org.bluez.Device1", "Disconnect"), timeout=5
                )
            except BleakDBusError as exc:
                if exc.dbus_error not in (
                    "org.bluez.Error.NotConnected",
                    "org.freedesktop.DBus.Error.UnknownObject",
                ):
                    logger.warning("Failed to clean up BlueZ LE connection: %s", exc)
            except Exception as exc:
                logger.warning("Failed to clean up BlueZ LE connection: %s", exc)
        bus.disconnect()
