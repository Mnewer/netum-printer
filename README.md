# Netum Bluetooth Printer

Easy-to-use Python library for Netum Bluetooth thermal printers (NT-1809D and compatible models).

## Features

- ✅ **Auto-discovery** - Automatically finds your Netum printer
- ✅ **Simple API** - Clean, easy-to-use interface
- ✅ **Windows support** - Optimized for Windows Bluetooth COM ports
- ✅ **macOS support** - Connects over Bluetooth RFCOMM through IOBluetooth, with a status check on connect
- ✅ **No drivers needed** - Uses standard Bluetooth serial connection
- ✅ **Multiple printers** - Support for multiple connected printers

## Quick Start

### 1. Install Requirements
```bash
pip install pyserial
```

On macOS, also:
```bash
pip install pyobjc-framework-IOBluetooth
```

If you install into a virtual environment (`python3 -m venv .venv`), run the
scripts with `.venv/bin/python`, or `source .venv/bin/activate` first.

### 2. Setup Your Printer
1. Turn on your Netum printer
2. Pair it with your computer via Bluetooth settings (PIN: `1234`)
3. On Windows, make sure it's connected (not just paired)

On macOS the printer shows up as **BlueTooth Printer**. See
[macOS setup](#macos-setup) below.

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

### Connect by Bluetooth Address (macOS)
```python
from netum_printer import NetumPrinter

with NetumPrinter(address="66-22-fa-2b-78-f1") as printer:
    if printer.is_connected:
        printer.print_line("Hello from macOS!")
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
58 mm paper holds 32 characters per line in the default font; longer lines wrap.
`main.py` has a receipt example that builds its lines to that width.

```python
from netum_printer import NetumPrinter

with NetumPrinter() as printer:
    if printer.is_connected:
        printer.print_line("=" * 32)
        printer.print_line("SAMPLE RECEIPT".center(32))
        printer.print_line("=" * 32)
        printer.print_line("")
        printer.print_line("Item 1....................$10.00")
        printer.print_line("Item 2....................$15.50")
        printer.print_line("-" * 32)
        printer.print_line("Total.....................$25.50")
        printer.print_line("=" * 32)
        printer.feed_lines(3)
```

## API Reference

### NetumPrinter Class

#### Constructor
```python
NetumPrinter(port=None, baudrate=9600, auto_discover=True, check_status=None, address=None)
```
- `port`: Specific serial port (e.g., "COM8") or None for auto-discovery
- `address`: macOS only. Bluetooth address (e.g., "66-22-fa-2b-78-f1"); connects over RFCOMM
- `baudrate`: Connection speed (default: 9600)
- `auto_discover`: Automatically find the first available printer
- `check_status`: Ask the printer for its status on connect, and fail unless `is_online()` is true. Default: on for macOS, off elsewhere

#### Methods
- `connect()` - Connect to printer (returns True/False)
- `get_status()` - Real-time status byte (ESC/POS `DLE EOT 1`), or None if the printer does not answer
- `is_online()` - True if the printer answers online. With no answer, true only on an open macOS RFCOMM channel (see below); a serial port with no answer is offline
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
2. Check Bluetooth settings - on Windows the printer should be "Paired" AND "Connected"; on macOS it only needs to be paired (it shows under My Devices)
3. Try unpairing and re-pairing the printer
4. Restart the printer and try again

### Platform Support
- ✅ **Windows**: Full support with COM port auto-discovery
- ✅ **macOS**: Connects over RFCOMM through IOBluetooth (tested with the NT-1809D on macOS 27.2)
- ❌ **iOS**: Not supported
- ❓ **Linux**: May work but untested

## macOS Setup

1. Pair the printer in System Settings → Bluetooth. The PIN is `1234`; `0000` is rejected.
2. Give the app you run Python from (Terminal, iTerm, ...) Bluetooth permission:
   System Settings → Privacy & Security → Bluetooth. Without it macOS kills
   Python with "Abort trap: 6" and Python cannot catch it.
3. Run `python netum_printer.py` to print a test page.

Auto-discovery picks the first paired Bluetooth device whose class is
"Imaging" or whose name contains "printer". You do not need to press Connect:
the library opens the Bluetooth connection itself and closes it afterwards.

If System Settings shows the printer under Nearby Devices with no Connect
button, pair it from the terminal with [blueutil](https://github.com/toy/blueutil):

```bash
brew install blueutil
blueutil --pair <printer-address> 1234
```

Get the address with `blueutil --paired` or `system_profiler SPBluetoothDataType`.

### Why not the /dev/cu.* serial port?

macOS also creates a serial port for the printer (`/dev/cu.BlueToothPrinter`),
but it gives one connection per pairing (observed on macOS 27.2, 2026-12-19).
After the first connection closes, later opens never start a Bluetooth link:
the port still opens and accepts writes without an error, but nothing reaches
the printer. Turning the printer or Bluetooth off and on does not help; only
pairing again does, for one more connection.

An RFCOMM channel opened through IOBluetooth (`macos_rfcomm.py`) does not have
this problem: it reconnects every time. You can still pass
`port="/dev/cu.BlueToothPrinter"`; `connect()` then asks the printer for its
status and fails if it gets no answer, so a print never silently goes nowhere.

### Connection Failed
1. Close any other applications using the printer
2. Make sure the printer isn't in use by Windows print spooler
3. Try a different COM port if multiple are available
4. Check if the printer needs to be "connected" in Bluetooth settings

### Printer stops answering status after a picture
After printing a raster picture (`GS v 0`), the NT-1809D stops answering
every status request (`DLE EOT 1` to `4`) until it is switched off. It still
prints. `ESC @` does not bring the answers back. On macOS, `is_online()`
therefore counts an open RFCOMM channel as online when no answer comes, and
prints a note once. While the printer is quiet, a paper-out state cannot be
seen. To see the raw answers, stop anything else using the printer and run:

```bash
.venv/bin/python status_probe.py          # status answers only
.venv/bin/python status_probe.py --print  # print one line first, no status check
```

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
├── macos_rfcomm.py     # macOS Bluetooth transport (IOBluetooth RFCOMM)
├── main.py            # Development/testing script
├── print_agent.py     # Prints jobs from the JOCodes /printer page (see its docstring)
├── status_probe.py    # Shows the printer's raw status answers
└── README.md          # This documentation
```