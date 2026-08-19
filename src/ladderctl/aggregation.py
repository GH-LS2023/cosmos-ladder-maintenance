"""Pure multi-vantage health consensus.

One failing observation must never authorize a repair. This module collapses
independent local/external observations into one service-level CheckResult that
the existing state machine can safely consume.
"""

from dataclasses import dataclass
from typing import Dict, Mapping, Sequence

from .contracts import CheckResult
from .probes import ProbeConfig


@dataclass(frozen=True)
class ConsensusPolicy:
    """Minimum independent evidence required to call a service down."""

    min_sources: int = 2
    min_external_sources: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.min_sources, int) or isinstance(self.min_sources, bool):
            raise ValueError("min_sources must be an integer")
        if not isinstance(self.min_external_sources, int) or isinstance(
            self.min_external_sources, bool
        ):
            raise ValueError("min_external_sources must be an integer")
        if self.min_sources < 1:
            raise ValueError("min_sources must be at least 1")
        if self.min_external_sources < 0:
            raise ValueError("min_external_sources must be non-negative")
        if self.min_external_sources > self.min_sources:
            raise ValueError("min_external_sources cannot exceed min_sources")


def aggregate_observations(
    configs: Sequence[ProbeConfig],
    observations: Mapping[str, CheckResult],
    policy: ConsensusPolicy,
    *,
    observed_at: str,
) -> Dict[str, CheckResult]:
    """Aggregate probe results by ``service`` without copying endpoint data."""

    grouped = {}
    for config in configs:
        if config.id not in observations:
            raise ValueError(f"missing observation for probe {config.id}")
        service = config.service or config.id
        grouped.setdefault(service, []).append((config, observations[config.id]))

    assessments = {}
    for service, sources in grouped.items():
        down = [(config, result) for config, result in sources if result.status == "down"]
        external_down = [
            (config, result) for config, result in down if config.vantage == "external"
        ]
        all_up = all(result.status == "up" for _, result in sources)
        quorum = (
            len(down) >= policy.min_sources
            and len(external_down) >= policy.min_external_sources
        )

        if quorum:
            status = "down"
            error_class = "failure_consensus_reached"
        elif all_up:
            status = "up"
            error_class = None
        elif down:
            status = "degraded"
            error_class = "failure_consensus_pending"
        else:
            status = "degraded"
            error_class = "source_degraded"

        latencies = [result.latency_ms for _, result in sources if result.latency_ms is not None]
        successes = [
            result.last_success_at
            for _, result in sources
            if result.last_success_at is not None
        ]
        assessments[service] = CheckResult(
            target=service,
            status=status,
            observed_at=observed_at,
            latency_ms=max(latencies) if latencies else None,
            last_success_at=max(successes) if successes else None,
            error_class=error_class,
            details={
                "probe_kind": "consensus",
                "source_count": len(sources),
                "down_count": len(down),
                "external_down_count": len(external_down),
                "vantages": sorted({config.vantage for config, _ in sources}),
                "required_sources": policy.min_sources,
                "required_external_sources": policy.min_external_sources,
            },
        )

    return assessments
