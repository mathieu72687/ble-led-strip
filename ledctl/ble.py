"""BLE transport for the L7161 strip: discover-by-name, connect, rate-limited writes,
and reconnect-with-backoff on drops. Built on bleak (cross-platform)."""
import asyncio
import time

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

from . import device as dev

MIN_WRITE_GAP = 0.15   # seconds between writes (controller rate-limit)


class StripNotFound(Exception):
    pass


async def find_strip(name=None, address=None, service=None, timeout=12.0):
    """Resolve the strip's BLE device. Priority: explicit address > name > NUS service."""
    name = name or dev.DEVICE_NAME
    service = (service or dev.NUS_SERVICE).lower()

    if address:
        d = await BleakScanner.find_device_by_address(address, timeout=timeout)
        if d:
            return d

    def match(d, adv):
        nm = d.name or adv.local_name or ""
        if nm == name:
            return True
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        return service in uuids

    d = await BleakScanner.find_device_by_filter(match, timeout=timeout)
    if not d:
        raise StripNotFound(
            f"no device named {name!r} (or advertising {service}) found — is the strip "
            f"powered and the phone app closed?")
    return d


class Strip:
    """Async context manager wrapping a connected strip."""

    def __init__(self, name=None, address=None, service=None, timeout=12.0,
                 with_response=None, retries=3):
        self.name = name
        self.address = address
        self.service = service
        self.timeout = timeout
        self.with_response = dev.WRITE_WITH_RESPONSE if with_response is None else with_response
        self.retries = retries
        self.client = None
        self._rx = None
        self._last_write = 0.0
        self._device = None

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *exc):
        await self.disconnect()

    async def connect(self):
        last_err = None
        for attempt in range(self.retries):
            try:
                self._device = await find_strip(self.name, self.address, self.service, self.timeout)
                self.client = BleakClient(self._device)
                await self.client.connect()
                self._rx = self._find_rx()
                return
            except (BleakError, StripNotFound, asyncio.TimeoutError, OSError) as e:
                last_err = e
                await asyncio.sleep(0.6 * (attempt + 1))
        raise StripNotFound(f"could not connect after {self.retries} attempts: {last_err}")

    def _find_rx(self):
        for s in self.client.services:
            for ch in s.characteristics:
                if ch.uuid.lower() == dev.NUS_RX:
                    return ch
        raise StripNotFound(
            f"connected device has no {dev.NUS_RX} characteristic — wrong device? "
            f"(got services: {[s.uuid for s in self.client.services]})")

    @property
    def address_str(self):
        return self._device.address if self._device else "?"

    async def disconnect(self):
        if self.client and self.client.is_connected:
            try:
                await self.client.disconnect()
            except BleakError:
                pass

    async def _rate_limit(self):
        dtt = time.monotonic() - self._last_write
        if dtt < MIN_WRITE_GAP:
            await asyncio.sleep(MIN_WRITE_GAP - dtt)

    async def write(self, frame: bytes):
        """Write one frame, reconnecting once on a dropped link."""
        await self._rate_limit()
        try:
            await self.client.write_gatt_char(self._rx, frame, response=self.with_response)
        except (BleakError, OSError):
            # link may have dropped — reconnect and retry once
            await self.disconnect()
            await self.connect()
            await self._rate_limit()
            await self.client.write_gatt_char(self._rx, frame, response=self.with_response)
        self._last_write = time.monotonic()

    async def write_many(self, frames):
        for f in frames:
            await self.write(f)
