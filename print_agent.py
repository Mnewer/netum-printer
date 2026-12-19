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
WIDTH = 32  # characters per line on 58 mm paper

# ESC/POS: initialise, then select code page 16 (WPC1252) so æ, ø and å
# print. Text is encoded to cp1252 to match; characters outside it print '?'.
ESC_INIT = b"\x1b@"
SELECT_CP1252 = b"\x1bt\x10"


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
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            return json.loads(response.read() or b"{}")


def format_text_job(job: dict) -> bytes:
    """Header, then the message wrapped to the paper width"""
    sender = job.get("name") or "Anonymous"
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(job["createdAt"] / 1000))
    lines = ["-" * WIDTH, f"From: {sender}"[:WIDTH], stamp, "-" * WIDTH]
    for paragraph in job["text"].split("\n"):
        lines.extend(textwrap.wrap(paragraph, WIDTH) or [""])
    body = "\n".join(lines) + "\n\n\n\n"
    return ESC_INIT + SELECT_CP1252 + body.encode("cp1252", errors="replace")


class Agent:
    def __init__(self, api: Api):
        self.api = api
        self.printer: Optional[NetumPrinter] = None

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

    def print_job(self, job: dict) -> bool:
        if job.get("type") != "text":
            log("job_skipped", key=job["key"], reason=f"unknown type {job.get('type')}")
            return False
        if not self.printer.print_text(format_text_job(job)):
            return False
        # Only a status reply after the job proves it reached the printer.
        return self.printer.is_online()

    def run_once(self) -> int:
        online = self.printer_online()
        reply = self.api.post("/api/print/agent/poll", {"printerOnline": online})
        if not online:
            return OFFLINE_RETRY_SECONDS
        for job in reply.get("jobs", []):
            if self.print_job(job):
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
