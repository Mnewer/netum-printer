#!/usr/bin/env python3
"""
Print agent for the JOCodes /printer page

Polls the site for print jobs and prints them on the Netum printer. Every
poll also reports whether the printer answers, and the page shows the
printer as online only while those reports keep coming.

The agent only makes outgoing HTTPS requests; nothing on this machine is
reachable from the internet.

Configuration (environment variables):
    PRINT_API_URL      Site base URL, e.g. https://jocodes.netlify.app
    PRINT_AGENT_TOKEN  Shared secret; must match PRINT_AGENT_TOKEN on Netlify

Run:
    PRINT_API_URL=... PRINT_AGENT_TOKEN=... .venv/bin/python print_agent.py
"""

import base64
import json
import os
import sys
import textwrap
import time
import urllib.error
import urllib.request
from typing import Optional

from netum_printer import NetumPrinter

POLL_SECONDS = 3
# While the printer does not answer, try to reconnect less often: an RFCOMM
# open to a printer that is off blocks for several seconds.
OFFLINE_RETRY_SECONDS = 15
HTTP_TIMEOUT = 10
# jocodes.com sits behind Cloudflare, which refuses Python's default
# User-Agent ("Python-urllib/...") with 403, error code 1010.
USER_AGENT = "netum-print-agent/1.0"
WIDTH = 32  # characters per line on 58 mm paper

# ESC/POS: initialise, then select code page 16 (WPC1252) so æ, ø and å
# print. Text is encoded to cp1252 to match; characters outside it print '?'.
ESC_INIT = b"\x1b@"
SELECT_CP1252 = b"\x1bt\x10"

# Images come from the site as a packed 1-bit bitmap, 384 dots wide (48 bytes
# a row, 1 = black, most significant bit first): the format GS v 0 takes.
IMAGE_ROW_BYTES = 48
MAX_IMAGE_ROWS = 800
# GS v 0 per band of rows, so one command never holds the whole picture.
RASTER_BAND_ROWS = 64
# Bluetooth delivers faster than the head prints, and the printer drops what
# its buffer cannot hold. A lost byte leaves it inside a GS v 0 command,
# eating later bytes (status queries too) as dots until it is switched off.
# So pause after each band for about as long as the band takes to print.
# Assumed speed, set low on purpose: 200 dot rows (25 mm) a second.
RASTER_ROWS_PER_SECOND = 200
# A job that fails this many times is dropped so it cannot block the queue.
MAX_JOB_ATTEMPTS = 2


def log(event: str, **fields) -> None:
    print(json.dumps({"t": time.strftime("%H:%M:%S"), "event": event, **fields}), flush=True)


class Api:
    def __init__(self, base_url: str, token: str):
        self.base_url = base_url.rstrip("/")
        self.token = token

    def post(self, path: str, body: dict) -> dict:
        request = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(body).encode(),
            headers={
                "authorization": f"Bearer {self.token}",
                "content-type": "application/json",
                "user-agent": USER_AGENT,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            return json.loads(response.read() or b"{}")


def header_lines(job: dict) -> list:
    sender = job.get("name") or "Anonymous"
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(job["createdAt"] / 1000))
    return ["-" * WIDTH, f"From: {sender}"[:WIDTH], stamp, "-" * WIDTH]


def encode_text(text: str) -> bytes:
    return text.encode("cp1252", errors="replace")


def format_text_job(job: dict) -> bytes:
    """Header, then the message wrapped to the paper width"""
    lines = header_lines(job)
    for paragraph in job["text"].split("\n"):
        lines.extend(textwrap.wrap(paragraph, WIDTH) or [""])
    body = "\n".join(lines) + "\n\n\n\n"
    return ESC_INIT + SELECT_CP1252 + encode_text(body)


def format_image_job(job: dict) -> Optional[list]:
    """Header, then one GS v 0 command per band of rows; None if malformed.
    Returns the parts separately so they can be sent with pauses."""
    rows = job.get("rows")
    try:
        bitmap = base64.b64decode(job.get("bitmap", ""), validate=True)
    except ValueError:
        return None
    if not isinstance(rows, int) or not 0 < rows <= MAX_IMAGE_ROWS:
        return None
    if len(bitmap) != rows * IMAGE_ROW_BYTES:
        return None
    out = [ESC_INIT + SELECT_CP1252 + encode_text("\n".join(header_lines(job)) + "\n")]
    for top in range(0, rows, RASTER_BAND_ROWS):
        band = min(RASTER_BAND_ROWS, rows - top)
        out.append(
            b"\x1dv0\x00"
            + bytes([IMAGE_ROW_BYTES & 0xFF, IMAGE_ROW_BYTES >> 8, band & 0xFF, band >> 8])
            + bitmap[top * IMAGE_ROW_BYTES:(top + band) * IMAGE_ROW_BYTES]
        )
    out.append(b"\n\n\n\n")
    return out


class Agent:
    def __init__(self, api: Api):
        self.api = api
        self.printer: Optional[NetumPrinter] = None
        self.attempts: dict = {}

    def printer_online(self) -> bool:
        """Answer from the printer itself, reconnecting if the link dropped"""
        if self.printer and self.printer.is_connected and self.printer.is_online():
            return True
        self.drop_printer()
        printer = NetumPrinter(check_status=True)
        if printer.connect():
            self.printer = printer
            log("printer_connected")
            return True
        return False

    def drop_printer(self) -> None:
        if self.printer:
            self.printer.disconnect()
            self.printer = None

    def print_job(self, job: dict) -> Optional[bool]:
        """True: printed. False: the printer failed. None: the job can never
        print (unknown type or malformed), so it is dropped."""
        if job.get("type") == "text":
            text = format_text_job(job)
            parts = [text] if text else None
        elif job.get("type") == "image":
            parts = format_image_job(job)
        else:
            parts = None
        if parts is None:
            log("job_skipped", key=job["key"], reason=f"bad job of type {job.get('type')}")
            return None
        for part in parts:
            if not self.printer.print_text(part):
                return False
            if part.startswith(b"\x1dv0"):
                band_rows = part[6] | (part[7] << 8)
                time.sleep(band_rows / RASTER_ROWS_PER_SECOND)
        # Only a status reply after the job proves it reached the printer.
        return self.printer.is_online()

    def run_once(self) -> int:
        online = self.printer_online()
        reply = self.api.post("/api/print/agent/poll", {"printerOnline": online})
        if not online:
            return OFFLINE_RETRY_SECONDS
        for job in reply.get("jobs", []):
            outcome = self.print_job(job)
            if outcome is False:
                self.attempts[job["key"]] = self.attempts.get(job["key"], 0) + 1
                if self.attempts[job["key"]] >= MAX_JOB_ATTEMPTS:
                    log("job_dropped", key=job["key"], attempts=self.attempts.pop(job["key"]))
                    outcome = None
            if outcome is None:
                # Acked so it does not block the queue on every poll.
                self.api.post("/api/print/agent/ack", {"key": job["key"]})
            elif outcome:
                self.api.post("/api/print/agent/ack", {"key": job["key"]})
                log("job_printed", key=job["key"])
            else:
                log("job_failed", key=job["key"])
                self.drop_printer()
                break
        return POLL_SECONDS

    def run(self) -> None:
        log("agent_started", api=self.api.base_url)
        try:
            while True:
                try:
                    delay = self.run_once()
                except urllib.error.HTTPError as exc:
                    log("api_error", status=exc.code)
                    delay = OFFLINE_RETRY_SECONDS
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    log("api_unreachable", error=type(exc).__name__)
                    delay = OFFLINE_RETRY_SECONDS
                time.sleep(delay)
        except KeyboardInterrupt:
            log("agent_stopped")
        finally:
            self.drop_printer()


def main() -> int:
    base_url = os.environ.get("PRINT_API_URL")
    token = os.environ.get("PRINT_AGENT_TOKEN")
    if not base_url or not token:
        print("Set PRINT_API_URL and PRINT_AGENT_TOKEN. See the docstring.", file=sys.stderr)
        return 2
    Agent(Api(base_url, token)).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
