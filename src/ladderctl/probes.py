"""Side-effect-limited TCP and HTTP probes.

The probe layer only opens the configured observation connection and returns a
normalized :class:`CheckResult`. It never reads response bodies, follows
credentials, runs commands, or performs repair actions.
"""

import socket
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .contracts import CheckResult


ProbeClock = Callable[[], float]
TcpConnector = Callable[..., object]
HttpOpener = Callable[..., object]


@dataclass(frozen=True)
class ProbeConfig:
    """Validated, non-secret configuration for one observation target."""

    id: str
    kind: str
    timeout_seconds: float = 5.0
    host: Optional[str] = None
    port: Optional[int] = None
    url: Optional[str] = None
    expected_statuses: Tuple[int, ...] = (200,)
    degraded_latency_ms: Optional[float] = None
    service: Optional[str] = None
    vantage: str = "local"

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("probe id must not be empty")
        if self.service is not None and (
            not isinstance(self.service, str) or not self.service.strip()
        ):
            raise ValueError("probe service must not be empty")
        if not isinstance(self.vantage, str) or self.vantage not in {
            "local",
            "external",
            "control",
        }:
            raise ValueError("probe vantage must be local, external, or control")
        if self.kind not in {"tcp", "http"}:
            raise ValueError("probe kind must be tcp or http")
        if self.timeout_seconds <= 0 or self.timeout_seconds > 60:
            raise ValueError("timeout_seconds must be greater than 0 and at most 60")
        if not self.expected_statuses:
            raise ValueError("expected_statuses must not be empty")
        if any(status < 100 or status > 599 for status in self.expected_statuses):
            raise ValueError("expected_statuses must contain HTTP status codes")
        if self.degraded_latency_ms is not None and self.degraded_latency_ms < 0:
            raise ValueError("degraded_latency_ms must be non-negative")

        if self.kind == "tcp":
            if not self.host or any(character.isspace() for character in self.host):
                raise ValueError("tcp probe host must be a non-empty hostname")
            if self.port is None or not 1 <= self.port <= 65535:
                raise ValueError("tcp probe port must be between 1 and 65535")
            if self.url is not None:
                raise ValueError("tcp probe must not define a URL")
        else:
            if not self.url:
                raise ValueError("http probe URL must not be empty")
            parts = urlsplit(self.url)
            if parts.scheme not in {"http", "https"} or not parts.hostname:
                raise ValueError("http probe URL must use http or https with a hostname")
            if parts.username or parts.password or parts.query or parts.fragment:
                raise ValueError("http probe URL must not contain credentials, query, or fragment")
            try:
                parts.port
            except ValueError as exc:
                raise ValueError("http probe URL has an invalid port") from exc
            if self.host is not None or self.port is not None:
                raise ValueError("http probe must use URL host and port")


def run_probe(
    config: ProbeConfig,
    *,
    observed_at: Optional[str] = None,
    tcp_connect: TcpConnector = socket.create_connection,
    http_open: HttpOpener = urlopen,
    monotonic: ProbeClock = time.monotonic,
) -> CheckResult:
    """Run exactly one configured read-only probe."""

    timestamp = observed_at or datetime.now(timezone.utc).isoformat()
    if config.kind == "tcp":
        return _run_tcp(config, timestamp, tcp_connect, monotonic)
    return _run_http(config, timestamp, http_open, monotonic)


def _run_tcp(
    config: ProbeConfig,
    observed_at: str,
    tcp_connect: TcpConnector,
    monotonic: ProbeClock,
) -> CheckResult:
    started = monotonic()
    try:
        connection = tcp_connect(
            (config.host, config.port),
            timeout=config.timeout_seconds,
        )
        close = getattr(connection, "close", None)
        if callable(close):
            close()
    except (socket.timeout, TimeoutError):
        return _result(
            config,
            observed_at,
            monotonic() - started,
            status="down",
            error_class="tcp_timeout",
        )
    except OSError:
        return _result(
            config,
            observed_at,
            monotonic() - started,
            status="down",
            error_class="tcp_connection_error",
        )

    latency_seconds = monotonic() - started
    status = _latency_status(config, latency_seconds)
    return _result(
        config,
        observed_at,
        latency_seconds,
        status=status,
        error_class="latency_high" if status == "degraded" else None,
    )


def _run_http(
    config: ProbeConfig,
    observed_at: str,
    http_open: HttpOpener,
    monotonic: ProbeClock,
) -> CheckResult:
    request = Request(
        config.url,
        method="GET",
        headers={"User-Agent": "cosmos-ladder-maintenance-probe/1"},
    )
    started = monotonic()
    try:
        response = http_open(request, timeout=config.timeout_seconds)
        try:
            status_code = response.getcode()
        finally:
            close = getattr(response, "close", None)
            if callable(close):
                close()
    except (socket.timeout, TimeoutError):
        return _result(
            config,
            observed_at,
            monotonic() - started,
            status="down",
            error_class="http_timeout",
        )
    except HTTPError as error:
        return _result(
            config,
            observed_at,
            monotonic() - started,
            status="down",
            error_class="http_unexpected_status",
            details={"status_code": error.code},
        )
    except (URLError, OSError):
        return _result(
            config,
            observed_at,
            monotonic() - started,
            status="down",
            error_class="http_network_error",
        )

    latency_seconds = monotonic() - started
    if status_code not in config.expected_statuses:
        return _result(
            config,
            observed_at,
            latency_seconds,
            status="down",
            error_class="http_unexpected_status",
            details={"status_code": status_code},
        )

    status = _latency_status(config, latency_seconds)
    return _result(
        config,
        observed_at,
        latency_seconds,
        status=status,
        error_class="latency_high" if status == "degraded" else None,
        details={"status_code": status_code},
    )


def _latency_status(config: ProbeConfig, latency_seconds: float) -> str:
    if (
        config.degraded_latency_ms is not None
        and latency_seconds * 1000 >= config.degraded_latency_ms
    ):
        return "degraded"
    return "up"


def _result(
    config: ProbeConfig,
    observed_at: str,
    latency_seconds: float,
    *,
    status: str,
    error_class: Optional[str],
    details: Optional[dict] = None,
) -> CheckResult:
    return CheckResult(
        target=config.id,
        status=status,
        observed_at=observed_at,
        latency_ms=round(max(0.0, latency_seconds * 1000), 3),
        last_success_at=observed_at if status != "down" else None,
        error_class=error_class,
        details={"probe_kind": config.kind, **(details or {})},
    )
