#!/usr/bin/env python3
"""
Netum Printer - Development Script

Add your printer tests and functionality here.
"""

import sys
import time

from netum_printer import NetumPrinter

# 58 mm paper holds 32 characters per line in the default font.
WIDTH = 32


def line_item(name: str, amount: float) -> str:
    """Name on the left, amount on the right, dots between, WIDTH wide"""
    price = f"{amount:.2f}"
    return name + "." * (WIDTH - len(name) - len(price)) + price


def main() -> bool:
    """Print a sample receipt. Returns False if the printer did not connect."""
    items = [("Coffee", 39.00), ("Cinnamon bun", 45.00), ("Water", 25.00)]

    with NetumPrinter() as printer:
        if not printer.is_connected:
            return False
        printer.print_line("=" * WIDTH)
        printer.print_line("SAMPLE RECEIPT".center(WIDTH))
        printer.print_line(time.strftime("%Y-%m-%d %H:%M").center(WIDTH))
        printer.print_line("=" * WIDTH)
        for name, amount in items:
            printer.print_line(line_item(name, amount))
        printer.print_line("-" * WIDTH)
        printer.print_line(line_item("TOTAL NOK", sum(a for _, a in items)))
        printer.print_line("=" * WIDTH)
        printer.print_line("Thank you!".center(WIDTH))
        printer.feed_lines(3)
    return True


if __name__ == "__main__":
    sys.exit(0 if main() else 1)