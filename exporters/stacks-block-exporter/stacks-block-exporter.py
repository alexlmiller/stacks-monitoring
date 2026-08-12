#!/usr/bin/env python3
"""Expose an optional public Stacks block-height reference to Prometheus.

The exporter compares cleanly with the local Stacks Core metric without making
the local node, signer, or PoX exporters depend on a third-party API. It uses
only the Python standard library.

Environment variables:
  STACKS_BLOCK_EXPORTER_API_URL
      Reference API endpoint (default: Hiro mainnet latest block endpoint)
  STACKS_BLOCK_EXPORTER_PORT
      Metrics listen port (default: 9817)
  STACKS_BLOCK_EXPORTER_LISTEN_ADDRESS
      Metrics listen address (default: 127.0.0.1)
  STACKS_BLOCK_EXPORTER_TIMEOUT_SECONDS
      Reference API request timeout (default: 10)
"""

import json
import math
import os
import threading
import time
import urllib.request
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError

API_URL = os.environ.get(
    "STACKS_BLOCK_EXPORTER_API_URL",
    "https://api.hiro.so/extended/v2/blocks/latest",
)
LISTEN_PORT = int(os.environ.get("STACKS_BLOCK_EXPORTER_PORT", "9817"))
LISTEN_ADDRESS = os.environ.get("STACKS_BLOCK_EXPORTER_LISTEN_ADDRESS", "127.0.0.1")
REQUEST_TIMEOUT_SECONDS = float(
    os.environ.get("STACKS_BLOCK_EXPORTER_TIMEOUT_SECONDS", "10")
)
MAX_RESPONSE_BYTES = 1024 * 1024
UINT64_MAX = (1 << 64) - 1


class ExporterError(Exception):
    """An expected external API or response-validation failure."""


_last_good_height = None
_last_success_timestamp = None
_refresh_lock = threading.Lock()


def _is_uint(value):
    """Return true only for non-negative integers (bool is not valid here)."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= UINT64_MAX
    )


def validate_latest_block(response):
    """Return a strictly validated block height from a latest-block response."""
    if not isinstance(response, dict):
        raise ExporterError("reference API returned non-object JSON")
    height = response.get("height")
    if not _is_uint(height):
        raise ExporterError("reference API returned a block height outside uint64")
    return height


def fetch_latest_block_height():
    """Fetch and validate the configured public reference block height."""
    try:
        request = urllib.request.Request(
            API_URL,
            headers={
                "Accept": "application/json",
                "User-Agent": "stacks-monitoring-block-exporter/1",
            },
        )
        with urllib.request.urlopen(
            request, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except (HTTPError, URLError, HTTPException, OSError, TimeoutError, ValueError):
        # Deliberately do not include the configured URL in errors or logs. It
        # may contain deployment-specific credentials or query parameters.
        raise ExporterError("reference API request failed") from None

    if len(body) > MAX_RESPONSE_BYTES:
        raise ExporterError("reference API response exceeded the size limit")
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise ExporterError("reference API returned invalid JSON") from error
    return validate_latest_block(payload)


def reset_state():
    """Reset cached state. Intended for deterministic tests."""
    global _last_good_height, _last_success_timestamp
    with _refresh_lock:
        _last_good_height = None
        _last_success_timestamp = None


def generate_metrics(now=None):
    """Fetch the reference and generate Prometheus exposition text.

    A failed refresh keeps the last validated height available for continuity,
    while stacks_block_exporter_up becomes 0. Consumers must gate comparisons
    on the health metric so stale reference data cannot trigger divergence
    alerts.
    """
    global _last_good_height, _last_success_timestamp

    # A threaded HTTP server keeps /health responsive during a slow public API
    # request. Serializing /metrics refreshes avoids racing cache updates when
    # multiple collectors scrape concurrently.
    with _refresh_lock:
        timestamp = time.time() if now is None else now
        try:
            _last_good_height = fetch_latest_block_height()
            _last_success_timestamp = timestamp
            up = 1
        except ExporterError:
            up = 0

        last_good_height = _last_good_height
        last_success_timestamp = _last_success_timestamp

    lines = [
        "# HELP stacks_api_latest_block_height Latest Stacks block height from the configured public reference API",
        "# TYPE stacks_api_latest_block_height gauge",
        "# HELP stacks_block_exporter_up 1 if the reference API returned a valid latest block response",
        "# TYPE stacks_block_exporter_up gauge",
        "# HELP stacks_block_exporter_last_success_timestamp_seconds Unix timestamp of the last valid reference API response",
        "# TYPE stacks_block_exporter_last_success_timestamp_seconds gauge",
        f"stacks_block_exporter_up {up}",
    ]
    if last_good_height is not None:
        lines.append(f"stacks_api_latest_block_height {last_good_height}")
    if last_success_timestamp is not None:
        lines.append(
            "stacks_block_exporter_last_success_timestamp_seconds "
            f"{last_success_timestamp:.6f}"
        )
    return "\n".join(lines) + "\n"


class MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/metrics":
            metrics = generate_metrics()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.end_headers()
            self.wfile.write(metrics.encode("utf-8"))
        elif self.path == "/health":
            # Process health is independent of the optional external source.
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


def main():
    if not math.isfinite(REQUEST_TIMEOUT_SECONDS) or REQUEST_TIMEOUT_SECONDS <= 0:
        raise SystemExit(
            "STACKS_BLOCK_EXPORTER_TIMEOUT_SECONDS must be finite and positive"
        )
    server = ThreadingHTTPServer((LISTEN_ADDRESS, LISTEN_PORT), MetricsHandler)
    print(f"Stacks block exporter listening on {LISTEN_ADDRESS}:{LISTEN_PORT}")
    print("Fetching height from the configured public Stacks reference API")
    server.serve_forever()


if __name__ == "__main__":
    main()
