import socket
import unittest
from urllib.error import HTTPError

from ladderctl.probes import ProbeConfig, run_probe


OBSERVED_AT = "2026-08-15T00:00:00+00:00"


class Clock:
    def __init__(self, *values):
        self._values = iter(values)

    def __call__(self):
        return next(self._values)


class FakeConnection:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code
        self.closed = False

    def getcode(self):
        return self.status_code

    def close(self):
        self.closed = True


class ProbeTests(unittest.TestCase):
    def test_tcp_success_is_normalized_and_connection_is_closed(self):
        connection = FakeConnection()
        calls = []

        def connector(address, timeout):
            calls.append((address, timeout))
            return connection

        config = ProbeConfig(
            id="vps-tcp-443",
            kind="tcp",
            host="example.invalid",
            port=443,
        )
        result = run_probe(
            config,
            observed_at=OBSERVED_AT,
            tcp_connect=connector,
            monotonic=Clock(10.0, 10.125),
        )

        self.assertEqual(result.status, "up")
        self.assertEqual(result.last_success_at, OBSERVED_AT)
        self.assertEqual(result.latency_ms, 125.0)
        self.assertEqual(calls, [(('example.invalid', 443), 5.0)])
        self.assertTrue(connection.closed)

    def test_tcp_timeout_is_down_without_retry(self):
        calls = []

        def connector(address, timeout):
            calls.append((address, timeout))
            raise socket.timeout()

        config = ProbeConfig(
            id="vps-tcp-443",
            kind="tcp",
            host="example.invalid",
            port=443,
        )
        result = run_probe(
            config,
            observed_at=OBSERVED_AT,
            tcp_connect=connector,
            monotonic=Clock(1.0, 6.0),
        )

        self.assertEqual(result.status, "down")
        self.assertEqual(result.error_class, "tcp_timeout")
        self.assertIsNone(result.last_success_at)
        self.assertEqual(len(calls), 1)

    def test_http_expected_status_is_up_without_reading_body(self):
        response = FakeResponse(204)
        seen = []

        def opener(request, timeout):
            seen.append((request.full_url, request.get_method(), timeout))
            return response

        config = ProbeConfig(
            id="public-health-endpoint",
            kind="http",
            url="https://example.invalid/health",
            expected_statuses=(200, 204),
        )
        result = run_probe(
            config,
            observed_at=OBSERVED_AT,
            http_open=opener,
            monotonic=Clock(4.0, 4.050),
        )

        self.assertEqual(result.status, "up")
        self.assertEqual(result.details["status_code"], 204)
        self.assertEqual(seen, [("https://example.invalid/health", "GET", 5.0)])
        self.assertTrue(response.closed)

    def test_http_unexpected_status_is_down_without_body_capture(self):
        response = FakeResponse(503)

        config = ProbeConfig(
            id="public-health-endpoint",
            kind="http",
            url="https://example.invalid/health",
        )
        result = run_probe(
            config,
            observed_at=OBSERVED_AT,
            http_open=lambda request, timeout: response,
            monotonic=Clock(4.0, 4.020),
        )

        self.assertEqual(result.status, "down")
        self.assertEqual(result.error_class, "http_unexpected_status")
        self.assertEqual(result.details["status_code"], 503)
        self.assertTrue(response.closed)

    def test_http_error_status_is_classified_without_reading_error_body(self):
        config = ProbeConfig(
            id="public-health-endpoint",
            kind="http",
            url="https://example.invalid/health",
        )

        def opener(request, timeout):
            raise HTTPError(request.full_url, 503, "unavailable", hdrs=None, fp=None)

        result = run_probe(
            config,
            observed_at=OBSERVED_AT,
            http_open=opener,
            monotonic=Clock(4.0, 4.020),
        )

        self.assertEqual(result.status, "down")
        self.assertEqual(result.error_class, "http_unexpected_status")
        self.assertEqual(result.details["status_code"], 503)

    def test_probe_rejects_credentials_and_query_strings(self):
        with self.assertRaises(ValueError):
            ProbeConfig(
                id="unsafe",
                kind="http",
                url="https://user:password@example.invalid/health",
            )
        with self.assertRaises(ValueError):
            ProbeConfig(
                id="unsafe",
                kind="http",
                url="https://example.invalid/health?token=secret",
            )


if __name__ == "__main__":
    unittest.main()
