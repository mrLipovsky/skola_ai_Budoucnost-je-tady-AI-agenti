"""checkout - the payment step of the Krkonoše Outdoor web shop. The app that breaks.

It reads two settings at the start and stops at once if one is wrong - as
many real services do. That is what makes a bad config visible: the new pods
crash, Kubernetes starts them again, and again (CrashLoopBackOff).

    PAYMENT_URL         where the payment provider is (must be http:// or https://)
    PAYMENT_TIMEOUT_MS  how long to wait for it, in milliseconds (a whole number)

    GET /health  -> 200 "ok"
    GET /        -> 200 a line about this pod
"""

import logging
import os
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s checkout: %(message)s", stream=sys.stdout)
log = logging.getLogger()
VERSION = os.environ.get("APP_VERSION", "1.0")


def settings() -> tuple[str, int]:
    url = os.environ.get("PAYMENT_URL", "")
    if not url.startswith(("http://", "https://")):
        raise SystemExit(f"PAYMENT_URL must start with http:// or https://, got {url!r}")
    raw = os.environ.get("PAYMENT_TIMEOUT_MS", "")
    try:
        timeout_ms = int(raw)
    except ValueError:
        log.error("invalid PAYMENT_TIMEOUT_MS=%r: invalid literal for int() with base 10", raw)
        raise SystemExit(1)
    return url, timeout_ms


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"ok\n" if self.path == "/health" else f"checkout {VERSION} on {os.uname().nodename}\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):  # no line per health check
        pass


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))  # PID 1 in a container ignores SIGTERM without a handler
    payment_url, timeout = settings()
    log.info("version %s, payment provider %s, timeout %d ms", VERSION, payment_url, timeout)
    ThreadingHTTPServer(("", 8080), Handler).serve_forever()
