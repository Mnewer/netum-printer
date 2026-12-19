"""
macOS Bluetooth transport for Netum printers

Talks to the printer over an RFCOMM channel through Apple's IOBluetooth
framework (via PyObjC) instead of the /dev/cu.* serial port. On macOS the
/dev/cu.* port gives one connection per pairing: after it closes, later opens
never start a Bluetooth link and writes are dropped without an error. An
RFCOMM channel opened here reconnects every time.

Requires: pip install pyobjc-framework-IOBluetooth
The app that runs Python (Terminal, iTerm, ...) needs Bluetooth permission in
System Settings > Privacy & Security > Bluetooth. Without it macOS kills the
process ("Abort trap: 6"); Python cannot catch that.
"""

import time
from typing import List, Optional

import serial  # only for the exception type, so callers can catch one error class

try:
    import objc
    from Foundation import NSObject, NSRunLoop, NSDate
    import IOBluetooth
except ImportError as exc:  # pragma: no cover - depends on the machine
    raise ImportError(
        "macOS printing needs PyObjC: pip install pyobjc-framework-IOBluetooth"
    ) from exc

# Bluetooth major device class "Imaging"; printers report this class.
DEVICE_CLASS_MAJOR_IMAGING = 0x06
# Serial Port Profile UUID16, used to look up the RFCOMM channel over SDP.
SERIAL_PORT_UUID16 = 0x1101
DEFAULT_RFCOMM_CHANNEL = 1


class RFCOMMError(serial.SerialException):
    """Raised when the RFCOMM channel cannot be opened or used"""


def _pump(seconds: float) -> None:
    """Run the main run loop so IOBluetooth can deliver its callbacks"""
    end = time.time() + seconds
    while time.time() < end:
        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.05))


class _ChannelDelegate(NSObject):
    def init(self):
        self = objc.super(_ChannelDelegate, self).init()
        if self is None:
            return None
        self.rx = bytearray()
        self.closed = False
        return self

    def rfcommChannelData_data_length_(self, channel, data, length):
        # An exception raised in an Objective-C callback aborts the whole
        # process, so none may leave this method. PyObjC passes the buffer
        # as bytes.
        try:
            chunk = data if isinstance(data, (bytes, bytearray)) else data.as_buffer(length)
            self.rx += bytes(chunk[:length])
        except Exception:
            pass

    def rfcommChannelClosed_(self, channel):
        self.closed = True


def find_paired_printers() -> List[dict]:
    """
    List paired Bluetooth devices that look like printers

    Returns:
        [{'port': None, 'description': 'BlueTooth Printer', 'bt_address': '66-22-fa-2b-78-f1'}]
    """
    printers = []
    for device in IOBluetooth.IOBluetoothDevice.pairedDevices() or []:
        name = device.name() or ''
        if device.deviceClassMajor() == DEVICE_CLASS_MAJOR_IMAGING or 'printer' in name.lower():
            printers.append({
                'port': None,
                'description': name,
                'bt_address': device.addressString(),
            })
    return printers


def _rfcomm_channel_id(device) -> int:
    """Read the printer's RFCOMM channel from its SDP record, else use channel 1"""
    try:
        uuid = IOBluetooth.IOBluetoothSDPUUID.uuid16_(SERIAL_PORT_UUID16)
        record = device.getServiceRecordForUUID_(uuid)
        if record is not None:
            status, channel_id = record.getRFCOMMChannelID_(None)
            if status == 0:
                return channel_id
    except Exception:
        pass
    return DEFAULT_RFCOMM_CHANNEL


class RFCOMMConnection:
    """
    The part of the serial.Serial interface that NetumPrinter uses, over RFCOMM
    """

    def __init__(self, address: str, timeout: float = 3.0):
        self.address = address
        self.timeout = timeout
        self._device = IOBluetooth.IOBluetoothDevice.deviceWithAddressString_(address)
        if self._device is None:
            raise RFCOMMError(f"No Bluetooth device with address {address}")
        self._delegate = _ChannelDelegate.alloc().init()
        result, self._channel = self._device.openRFCOMMChannelSync_withChannelID_delegate_(
            None, _rfcomm_channel_id(self._device), self._delegate)
        if result != 0 or self._channel is None:
            self._device.closeConnection()
            raise RFCOMMError(
                f"Could not open RFCOMM channel to {address} (IOReturn 0x{result & 0xffffffff:08x})")

    @property
    def is_open(self) -> bool:
        return self._channel is not None and not self._delegate.closed

    def write(self, data: bytes) -> int:
        if not self.is_open:
            raise RFCOMMError("RFCOMM channel is closed")
        mtu = max(1, self._channel.getMTU())
        for i in range(0, len(data), mtu):
            chunk = bytes(data[i:i + mtu])
            result = self._channel.writeSync_length_(chunk, len(chunk))
            if result != 0:
                raise RFCOMMError(f"RFCOMM write failed (IOReturn 0x{result & 0xffffffff:08x})")
        return len(data)

    def flush(self) -> None:
        # writeSync returns once the data is sent; let pending callbacks run.
        _pump(0.05)

    def reset_input_buffer(self) -> None:
        _pump(0.05)
        self._delegate.rx.clear()

    def read(self, size: int = 1) -> bytes:
        deadline = time.time() + self.timeout
        while len(self._delegate.rx) < size and time.time() < deadline:
            _pump(0.05)
        out = bytes(self._delegate.rx[:size])
        del self._delegate.rx[:size]
        return out

    def close(self) -> None:
        if self._channel is not None:
            self._channel.closeChannel()
            _pump(0.3)
            self._channel = None
        self._device.closeConnection()
        _pump(0.3)
