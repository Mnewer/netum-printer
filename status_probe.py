#!/usr/bin/env python3
"""Ask the printer all four ESC/POS real-time status questions and print the
raw replies. Run with the print agent stopped. Prints nothing to paper,
unless run with --print: then it first sends one line of text with no status
check, to see whether the printer still prints when it does not answer."""
import sys
import time

from macos_rfcomm import RFCOMMConnection, find_paired_printers

QUESTIONS = {
    1: "printer (bit 3 = offline)",
    2: "offline cause (bit 2 cover open, bit 3 feed button, bit 5 paper end, bit 6 error)",
    3: "error cause (bit 3 cutter, bit 5 unrecoverable, bit 6 auto-recoverable e.g. head too hot)",
    4: "paper sensor (bits 2-3 paper near end, bits 5-6 paper end)",
}


def main() -> int:
    printers = find_paired_printers()
    if not printers:
        print("No paired printer found")
        return 1
    conn = RFCOMMConnection(printers[0]["bt_address"])
    try:
        if "--print" in sys.argv:
            conn.write(b"\x1b@status probe: can you read this?\n\n\n")
            conn.flush()
            print("sent one line of text; check the paper")
            time.sleep(2)
        for rounds in range(3):
            for n, meaning in QUESTIONS.items():
                conn.reset_input_buffer()
                conn.write(bytes([0x10, 0x04, n]))
                conn.flush()
                reply = conn.read(1)
                shown = f"0x{reply[0]:02x} = {reply[0]:08b}" if reply else "no reply"
                print(f"round {rounds + 1}  DLE EOT {n}: {shown}   [{meaning}]")
            time.sleep(5)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
