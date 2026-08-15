"""Stable, secret-free data contracts shared by probes and the controller.

The controller deliberately accepts evidence references and classified errors,
not credentials or raw command output.  These contracts are small enough to be
serialized to JSONL and inspected during an incident.
"""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Mapping, Optional


PROBE_STATUSES = frozenset({"up", "degraded", "down"})
EVENT_STATES = frozenset(
    {
        "up",
        "down_candidate",
        "down_confirmed",
        "repairing",
        "recovered",
        "escalated",
        "muted",
    }
)
ACTIONS = frozenset({"observe", "repair", "cooldown", "recover", "notify"})


def _require_non_negative(name: str, value: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")


@dataclass(frozen=True)
class CheckResult:
    """One normalized observation from a local or external probe."""

    target: str
    status: str
    observed_at: str
    latency_ms: Optional[float] = None
    last_success_at: Optional[str] = None
    error_class: Optional[str] = None
    evidence_ref: Optional[str] = None
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.target.strip():
            raise ValueError("target must not be empty")
        if self.status not in PROBE_STATUSES:
            raise ValueError(f"status must be one of {sorted(PROBE_STATUSES)}")
        if self.latency_ms is not None and self.latency_ms < 0:
            raise ValueError("latency_ms must be non-negative")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RepairPolicy:
    """Safety thresholds for automatic, allowlisted repair attempts."""

    failure_threshold: int = 3
    recovery_threshold: int = 2
    grace_period_seconds: int = 120
    cooldown_seconds: int = 600
    max_auto_repairs: int = 1

    def __post_init__(self) -> None:
        _require_non_negative("failure_threshold", self.failure_threshold)
        _require_non_negative("recovery_threshold", self.recovery_threshold)
        _require_non_negative("grace_period_seconds", self.grace_period_seconds)
        _require_non_negative("cooldown_seconds", self.cooldown_seconds)
        _require_non_negative("max_auto_repairs", self.max_auto_repairs)
        if self.failure_threshold == 0:
            raise ValueError("failure_threshold must be greater than zero")
        if self.recovery_threshold == 0:
            raise ValueError("recovery_threshold must be greater than zero")

    def to_dict(self) -> Dict[str, int]:
        return asdict(self)


@dataclass(frozen=True)
class EventState:
    """Persisted state for one target, safe to write to a JSONL event log."""

    state: str = "up"
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    auto_repairs: int = 0
    first_failure_at: Optional[str] = None
    last_transition_at: Optional[str] = None
    cooldown_until: Optional[str] = None
    incident_id: Optional[str] = None

    def __post_init__(self) -> None:
        if self.state not in EVENT_STATES:
            raise ValueError(f"state must be one of {sorted(EVENT_STATES)}")
        for name in (
            "consecutive_failures",
            "consecutive_successes",
            "auto_repairs",
        ):
            _require_non_negative(name, getattr(self, name))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Transition:
    """Decision emitted by the pure state machine for the runner."""

    state: EventState
    action: str
    reason: str
    notify: bool = False

    def __post_init__(self) -> None:
        if self.action not in ACTIONS:
            raise ValueError(f"action must be one of {sorted(ACTIONS)}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state.to_dict(),
            "action": self.action,
            "reason": self.reason,
            "notify": self.notify,
        }
