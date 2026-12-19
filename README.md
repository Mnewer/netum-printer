# Netum Bluetooth Printer

Easy-to-use Python library for Netum Bluetooth thermal printers (NT-1809D and compatible models).

## Features

- ✅ **Auto-discovery** - Automatically finds your Netum printer
- ✅ **Simple API** - Clean, easy-to-use interface
- ✅ **Windows support** - Optimized for Windows Bluetooth COM ports
- ✅ **macOS support** - Uses the `/dev/cu.*` Bluetooth serial port, with a status check on connect
- ✅ **No drivers needed** - Uses standard Bluetooth serial connection
- ✅ **Multiple printers** - Support for multiple connected printers

## Quick Start

### 1. Install Requirements
```bash
pip install pyserial
```

### 2. Setup Your Printer
1. Turn on your Netum printer
2. Pair it with your computer via Bluetooth settings (PIN: `1234`)
3. On Windows, make sure it's connected (not just paired)

On macOS the printer shows up as **BlueTooth Printer** and its port is
`/dev/cu.BlueToothPrinter`. See [macOS setup](#macos-setup) below, including
the known limitation.

### 3. Test Connection
```bash
python netum_printer.py
```

### 4. Start Coding
```bash
python main.py
```

## Usage Examples

### Auto-Discovery (Recommended)
```python
from netum_printer import NetumPrinter

# Automatically finds and connects to your Netum printer
with NetumPrinter() as printer:
    if printer.is_connected:
        printer.print_line("Hello World!")
        printer.feed_lines(2)
```

### Manual Port Specification
```python
from netum_printer import NetumPrinter

# Connect to specific COM port
with NetumPrinter(port="COM8") as printer:
    if printer.is_connected:
        printer.print_line("Hello from COM8!")
        printer.feed_lines(2)
```

### List Available Printers
```python
from netum_printer import list_available_printers

printers = list_available_printers()
# Shows all detected Netum printers with their ports and Bluetooth addresses
```

### Receipt-Style Printing
```python
from netum_printer import NetumPrinter

with NetumPrinter() as printer:
    if printer.is_connected:
        printer.print_line("=" * 32)
        printer.print_line("        SAMPLE RECEIPT")
        printer.print_line("=" * 32)
        printer.print_line("")
        printer.print_line("Item 1........................$10.00")
        printer.print_line("Item 2........................$15.50")
        printer.print_line("-" * 32)
        printer.print_line("Total.........................$25.50")
        printer.print_line("=" * 32)
        printer.feed_lines(3)
```

## API Reference

### NetumPrinter Class

#### Constructor
```python
NetumPrinter(port=None, baudrate=9600, auto_discover=True, check_status=None)
```
- `port`: Specific port (e.g., "COM8" or "/dev/cu.BlueToothPrinter") or None for auto-discovery
- `baudrate`: Connection speed (default: 9600)
- `auto_discover`: Automatically find the first available printer
- `check_status`: Ask the printer for its status on connect, and fail if it does not answer. Default: on for macOS, off elsewhere

#### Methods
- `connect()` - Connect to printer (returns True/False)
- `get_status()` - Real-time status byte (ESC/POS `DLE EOT 1`), or None if the printer does not answer
- `is_online()` - True if the printer answers and reports itself online
- `disconnect()` - Disconnect from printer
- `print_text(text)` - Print raw text or bytes
- `print_line(text)` - Print text with newline
- `feed_lines(count)` - Print blank lines for spacing

#### Context Manager
```python
with NetumPrinter() as printer:
    # Automatically connects and disconnects
    if printer.is_connected:
        printer.print_line("Hello!")
```

### Utility Functions
- `discover_netum_printers()` - Returns list of available printers
- `list_available_printers()` - Prints and returns available printers

## Troubleshooting

### No Printers Found
1. Make sure your Netum printer is powered on
2. Check Bluetooth settings - on Windows the printer should be "Paired" AND "Connected"; on macOS it should be paired and `/dev/cu.BlueToothPrinter` should exist
3. Try unpairing and re-pairing the printer
4. Restart the printer and try again

### Platform Support
- ✅ **Windows**: Full support with COM port auto-discovery
- ⚠️ **macOS**: Prints through the `/dev/cu.*` Bluetooth serial port (tested with the NT-1809D), but only one connection per pairing. See [Known limitation](#known-limitation-one-connection-per-pairing-macos)
- ❌ **iOS**: Not supported
- ❓ **Linux**: May work but untested

## macOS Setup

1. Pair the printer in System Settings → Bluetooth. The PIN is `1234`; `0000` is rejected.
2. Check that the port exists: `ls /dev/cu.BlueToothPrinter`
3. Run `python netum_printer.py` to print a test page.

If System Settings shows the printer under Nearby Devices with no Connect
button, pair it from the terminal with [blueutil](https://github.com/toy/blueutil).
Your terminal app needs Bluetooth permission (System Settings → Privacy & Security → Bluetooth):

```bash
brew install blueutil
blueutil --pair <printer-address> 1234
```

Get the address with `blueutil --paired` or `system_profiler SPBluetoothDataType`.

### Known limitation: one connection per pairing (macOS)

Observed on macOS 27.2 with the NT-1809D (2026-12-19). After the printer is
paired, the first open of the port makes a Bluetooth link and printing works.
Once that connection closes, later opens never start a link: the port still
opens and accepts writes without an error, but nothing reaches the printer.

That is why `connect()` asks the printer for its status on macOS and fails if
it gets no answer, so a print never silently goes nowhere.

What was tried:

- Turning the printer off and on: no effect
- Turning Bluetooth off and on: no effect
- Connect in System Settings: no effect
- Removing the printer and pairing it again: works, for one more connection

The cause is not known yet. Until it is, keep one connection open for a whole
session of printing (one `with NetumPrinter() as printer:` block) and re-pair
when `connect()` reports no answer:

```bash
blueutil --unpair <printer-address>
blueutil --pair <printer-address> 1234
```

To see whether a link opened, read the Bluetooth log:

```bash
log show --last 5m --predicate 'process == "bluetoothd" AND eventMessage CONTAINS "RFCOMM Connection Successful"'
```

### Connection Failed
1. Close any other applications using the printer
2. Make sure the printer isn't in use by Windows print spooler
3. Try a different COM port if multiple are available
4. Check if the printer needs to be "connected" in Bluetooth settings

### Print Issues
1. Make sure paper is loaded correctly
2. Check if printer needs charging
3. Try feeding some paper manually to test printer hardware

## Compatible Printers

This library has been tested with:
- Netum NT-1809D
- Other Netum Bluetooth thermal printers should work

## Project Structure

```
├── netum_printer.py    # Core printer interface module
├── main.py            # Development/testing script
└── README.md          # This documentation
```