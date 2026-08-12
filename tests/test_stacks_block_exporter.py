import importlib.util
import io
import json
import threading
import unittest
from http.client import IncompleteRead
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPORTER_PATH = (
    REPO_ROOT / "exporters" / "stacks-block-exporter" / "stacks-block-exporter.py"
)
spec = importlib.util.spec_from_file_location("stacks_block_exporter", EXPORTER_PATH)
stacks_block_exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stacks_block_exporter)


def load_fixture(name):
    return json.loads((REPO_ROOT / "tests" / "fixtures" / name).read_text())


class StacksBlockExporterTests(unittest.TestCase):
    def setUp(self):
        stacks_block_exporter.reset_state()

    def test_validates_latest_block_height(self):
        self.assertEqual(
            stacks_block_exporter.validate_latest_block(
                load_fixture("hiro-latest-block.json")
            ),
            8_744_359,
        )

    def test_rejects_non_object_response(self):
        with self.assertRaises(stacks_block_exporter.ExporterError):
            stacks_block_exporter.validate_latest_block([])

    def test_rejects_missing_or_invalid_height(self):
        for value in (
            None,
            True,
            -1,
            1.5,
            "8744359",
            stacks_block_exporter.UINT64_MAX + 1,
        ):
            with self.subTest(value=value):
                with self.assertRaises(stacks_block_exporter.ExporterError):
                    stacks_block_exporter.validate_latest_block({"height": value})

    def test_fetches_and_validates_successful_response(self):
        response = mock.MagicMock()
        response.read.return_value = json.dumps(
            load_fixture("hiro-latest-block.json")
        ).encode()
        response.__enter__.return_value = response
        with mock.patch.object(
            stacks_block_exporter.urllib.request,
            "urlopen",
            return_value=response,
        ) as urlopen:
            height = stacks_block_exporter.fetch_latest_block_height()

        self.assertEqual(height, 8_744_359)
        self.assertEqual(
            urlopen.call_args.kwargs["timeout"],
            stacks_block_exporter.REQUEST_TIMEOUT_SECONDS,
        )

    def test_fetch_rejects_http_429_without_leaking_url(self):
        error = HTTPError(
            "https://secret.example/latest?token=sensitive",
            429,
            "Too Many Requests",
            {},
            io.BytesIO(),
        )
        try:
            with (
                mock.patch.object(
                    stacks_block_exporter.urllib.request,
                    "urlopen",
                    side_effect=error,
                ),
                self.assertRaisesRegex(
                    stacks_block_exporter.ExporterError,
                    "^reference API request failed$",
                ),
            ):
                stacks_block_exporter.fetch_latest_block_height()
        finally:
            error.close()

    def test_fetch_rejects_url_and_timeout_errors(self):
        for error in (URLError("DNS failed"), TimeoutError("timed out")):
            with self.subTest(error=type(error).__name__):
                with (
                    mock.patch.object(
                        stacks_block_exporter.urllib.request,
                        "urlopen",
                        side_effect=error,
                    ),
                    self.assertRaises(stacks_block_exporter.ExporterError),
                ):
                    stacks_block_exporter.fetch_latest_block_height()

    def test_fetch_rejects_malformed_secret_url_without_leaking_it(self):
        secret_url = "https://example.invalid/latest?token=super-secret\ninvalid"
        with (
            mock.patch.object(stacks_block_exporter, "API_URL", secret_url),
            self.assertRaisesRegex(
                stacks_block_exporter.ExporterError,
                "^reference API request failed$",
            ) as raised,
        ):
            stacks_block_exporter.fetch_latest_block_height()

        self.assertNotIn("super-secret", str(raised.exception))

    def test_fetch_rejects_invalid_json(self):
        response = mock.MagicMock()
        response.read.return_value = b"not-json"
        response.__enter__.return_value = response
        with (
            mock.patch.object(
                stacks_block_exporter.urllib.request,
                "urlopen",
                return_value=response,
            ),
            self.assertRaisesRegex(
                stacks_block_exporter.ExporterError,
                "reference API returned invalid JSON",
            ),
        ):
            stacks_block_exporter.fetch_latest_block_height()

    def test_fetch_rejects_recursive_json(self):
        response = mock.MagicMock()
        response.read.return_value = b"{}"
        response.__enter__.return_value = response
        with (
            mock.patch.object(
                stacks_block_exporter.urllib.request,
                "urlopen",
                return_value=response,
            ),
            mock.patch.object(
                stacks_block_exporter.json,
                "loads",
                side_effect=RecursionError("too deeply nested"),
            ),
            self.assertRaisesRegex(
                stacks_block_exporter.ExporterError,
                "reference API returned invalid JSON",
            ),
        ):
            stacks_block_exporter.fetch_latest_block_height()

    def test_fetch_rejects_incomplete_response_read(self):
        response = mock.MagicMock()
        response.read.side_effect = IncompleteRead(b'{"height":', 100)
        response.__enter__.return_value = response
        with (
            mock.patch.object(
                stacks_block_exporter.urllib.request,
                "urlopen",
                return_value=response,
            ),
            self.assertRaisesRegex(
                stacks_block_exporter.ExporterError,
                "reference API request failed",
            ),
        ):
            stacks_block_exporter.fetch_latest_block_height()

    def test_fetch_rejects_oversized_response(self):
        response = mock.MagicMock()
        response.read.return_value = b"x" * (
            stacks_block_exporter.MAX_RESPONSE_BYTES + 1
        )
        response.__enter__.return_value = response
        with (
            mock.patch.object(
                stacks_block_exporter.urllib.request,
                "urlopen",
                return_value=response,
            ),
            self.assertRaisesRegex(
                stacks_block_exporter.ExporterError,
                "reference API response exceeded the size limit",
            ),
        ):
            stacks_block_exporter.fetch_latest_block_height()

    def test_healthy_metrics_include_height_health_and_timestamp(self):
        with mock.patch.object(
            stacks_block_exporter,
            "fetch_latest_block_height",
            return_value=8_744_359,
        ):
            metrics = stacks_block_exporter.generate_metrics(now=1000.25)

        self.assertIn("stacks_block_exporter_up 1", metrics)
        self.assertIn("stacks_api_latest_block_height 8744359", metrics)
        self.assertIn(
            "stacks_block_exporter_last_success_timestamp_seconds 1000.250000",
            metrics,
        )

    def test_failure_preserves_last_good_height_and_timestamp(self):
        with mock.patch.object(
            stacks_block_exporter,
            "fetch_latest_block_height",
            return_value=8_744_359,
        ):
            stacks_block_exporter.generate_metrics(now=1000)

        with mock.patch.object(
            stacks_block_exporter,
            "fetch_latest_block_height",
            side_effect=stacks_block_exporter.ExporterError("failed"),
        ):
            metrics = stacks_block_exporter.generate_metrics(now=2000)

        self.assertIn("stacks_block_exporter_up 0", metrics)
        self.assertIn("stacks_api_latest_block_height 8744359", metrics)
        self.assertIn(
            "stacks_block_exporter_last_success_timestamp_seconds 1000.000000",
            metrics,
        )
        self.assertNotIn("2000.000000", metrics)

    def test_first_failure_withholds_unvalidated_height(self):
        with mock.patch.object(
            stacks_block_exporter,
            "fetch_latest_block_height",
            side_effect=stacks_block_exporter.ExporterError("failed"),
        ):
            metrics = stacks_block_exporter.generate_metrics(now=2000)

        self.assertIn("stacks_block_exporter_up 0", metrics)
        samples = [line for line in metrics.splitlines() if not line.startswith("#")]
        self.assertFalse(
            any(line.startswith("stacks_api_latest_block_height ") for line in samples)
        )
        self.assertFalse(
            any(
                line.startswith("stacks_block_exporter_last_success_timestamp_seconds ")
                for line in samples
            )
        )

    def test_recovery_replaces_cached_height(self):
        with mock.patch.object(
            stacks_block_exporter,
            "fetch_latest_block_height",
            side_effect=[8_744_359, 8_744_360],
        ):
            stacks_block_exporter.generate_metrics(now=1000)
            metrics = stacks_block_exporter.generate_metrics(now=1060)

        self.assertIn("stacks_block_exporter_up 1", metrics)
        self.assertIn("stacks_api_latest_block_height 8744360", metrics)
        self.assertIn(
            "stacks_block_exporter_last_success_timestamp_seconds 1060.000000",
            metrics,
        )

    def test_concurrent_metric_refreshes_are_serialized(self):
        first_fetch_started = threading.Event()
        release_first_fetch = threading.Event()
        active_fetches = 0
        maximum_active_fetches = 0
        call_count = 0
        counter_lock = threading.Lock()

        def fetch():
            nonlocal active_fetches, maximum_active_fetches, call_count
            with counter_lock:
                call_count += 1
                current_call = call_count
                active_fetches += 1
                maximum_active_fetches = max(maximum_active_fetches, active_fetches)
            if current_call == 1:
                first_fetch_started.set()
                release_first_fetch.wait(timeout=2)
            with counter_lock:
                active_fetches -= 1
            return 8_744_359 + current_call

        results = []
        with mock.patch.object(
            stacks_block_exporter, "fetch_latest_block_height", side_effect=fetch
        ):
            first = threading.Thread(
                target=lambda: results.append(
                    stacks_block_exporter.generate_metrics(now=1000)
                )
            )
            second = threading.Thread(
                target=lambda: results.append(
                    stacks_block_exporter.generate_metrics(now=1060)
                )
            )
            first.start()
            self.assertTrue(first_fetch_started.wait(timeout=1))
            second.start()
            release_first_fetch.set()
            first.join(timeout=2)
            second.join(timeout=2)

        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(maximum_active_fetches, 1)
        self.assertEqual(call_count, 2)
        self.assertEqual(len(results), 2)

    def test_health_handler_does_not_refresh_external_api(self):
        handler = stacks_block_exporter.MetricsHandler.__new__(
            stacks_block_exporter.MetricsHandler
        )
        handler.path = "/health"
        handler.send_response = mock.Mock()
        handler.send_header = mock.Mock()
        handler.end_headers = mock.Mock()
        handler.wfile = io.BytesIO()

        with mock.patch.object(stacks_block_exporter, "generate_metrics") as generate:
            handler.do_GET()

        generate.assert_not_called()
        handler.send_response.assert_called_once_with(200)
        self.assertEqual(handler.wfile.getvalue(), b'{"status":"ok"}')

    def test_main_uses_threading_http_server(self):
        server = mock.Mock()
        with (
            mock.patch.object(
                stacks_block_exporter,
                "ThreadingHTTPServer",
                return_value=server,
            ) as server_class,
            mock.patch("builtins.print"),
        ):
            stacks_block_exporter.main()

        server_class.assert_called_once_with(
            (
                stacks_block_exporter.LISTEN_ADDRESS,
                stacks_block_exporter.LISTEN_PORT,
            ),
            stacks_block_exporter.MetricsHandler,
        )
        server.serve_forever.assert_called_once_with()

    def test_main_rejects_nonpositive_or_nonfinite_timeout(self):
        for timeout in (0, -1, float("nan"), float("inf"), float("-inf")):
            with self.subTest(timeout=timeout):
                with (
                    mock.patch.object(
                        stacks_block_exporter,
                        "REQUEST_TIMEOUT_SECONDS",
                        timeout,
                    ),
                    mock.patch.object(
                        stacks_block_exporter, "ThreadingHTTPServer"
                    ) as server_class,
                    self.assertRaisesRegex(SystemExit, "must be finite and positive"),
                ):
                    stacks_block_exporter.main()
                server_class.assert_not_called()


if __name__ == "__main__":
    unittest.main()
