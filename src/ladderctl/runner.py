"""Read-only cycle runner for the future Mac mini control plane.

This module composes configuration loading, probes, and the event state
machine. It persists only normalized runtime state. It deliberately does not
consume the ``repair`` action; a later, separately reviewed executor must do
that under an allowlist.
"""

import json
import os
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field, fields
from dataclasses import replace as dataclass_replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterator, Mapping, Optional, Sequence, Tuple, Union

from .aggregation import ConsensusPolicy, aggregate_observations
from .contracts import CheckResult, EventState, RepairPolicy, Transition
from .notifications import NotificationOutbox, build_notifications
from .probes import ProbeConfig, run_probe
from .redaction import redact_data
from .state_machine import apply_check


STATE_SCHEMA_VERSION = 1
PathLike = Union[str, Path]
ProbeFunction = Callable[..., CheckResult]


class StateLockTimeout(RuntimeError):
    """Raised when another cycle still owns the runtime-state lease."""


class StateRecoveryError(ValueError):
    """Raised when neither the primary state nor its verified backup is usable."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class CycleResult:
    """All safe outputs from one complete probe cycle."""

    observed_at: str
    observations: Mapping[str, CheckResult]
    transitions: Mapping[str, Transition]
    states: Mapping[str, EventState]
    assessments: Mapping[str, CheckResult] = field(default_factory=dict)
    state_recovered_from_backup: bool = False

    def to_dict(self) -> Dict:
        return {
            "observed_at": self.observed_at,
            "observations": {
                target: redact_data(result.to_dict())
                for target, result in sorted(self.observations.items())
            },
            "transitions": {
                target: transition.to_dict()
                for target, transition in sorted(self.transitions.items())
            },
            "assessments": {
                target: redact_data(result.to_dict())
                for target, result in sorted(self.assessments.items())
            },
            "runtime": {
                "state_recovered_from_backup": self.state_recovered_from_backup,
            },
        }


def load_probe_configs(path: PathLike) -> Tuple[ProbeConfig, ...]:
    """Load and strictly validate the JSON probe list."""

    reader = path if hasattr(path, "read_text") else Path(path)
    payload = json.loads(reader.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("probe config schema_version must be 1")
    raw_probes = payload.get("probes")
    if not isinstance(raw_probes, list) or not raw_probes:
        raise ValueError("probe config must contain a non-empty probes list")

    allowed_fields = {field.name for field in fields(ProbeConfig)}
    configs = []
    seen_ids = set()
    for raw in raw_probes:
        if not isinstance(raw, dict):
            raise ValueError("each probe must be an object")
        unknown = set(raw) - allowed_fields
        if unknown:
            raise ValueError(f"unknown probe fields: {sorted(unknown)}")
        normalized = dict(raw)
        if "expected_statuses" in normalized:
            normalized["expected_statuses"] = tuple(normalized["expected_statuses"])
        config = ProbeConfig(**normalized)
        if config.id in seen_ids:
            raise ValueError(f"duplicate probe id: {config.id}")
        seen_ids.add(config.id)
        configs.append(config)
    return tuple(configs)


def encode_runtime_state(
    states: Mapping[str, EventState],
    updated_at: str,
) -> str:
    """Serialize only the event state required for the next cycle."""

    payload = {
        "schema_version": STATE_SCHEMA_VERSION,
        "updated_at": updated_at,
        "targets": {
            target: state.to_dict() for target, state in sorted(states.items())
        },
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def decode_runtime_state(payload: Mapping) -> Dict[str, EventState]:
    """Strictly decode persisted state and fail closed on malformed content."""

    if not isinstance(payload, dict) or payload.get("schema_version") != STATE_SCHEMA_VERSION:
        raise ValueError("runtime state schema_version must be 1")
    raw_targets = payload.get("targets")
    if not isinstance(raw_targets, dict):
        raise ValueError("runtime state targets must be an object")

    states = {}
    for target, raw_state in raw_targets.items():
        if not isinstance(target, str) or not target.strip():
            raise ValueError("runtime state target id must be a non-empty string")
        if not isinstance(raw_state, dict):
            raise ValueError(f"runtime state for {target} must be an object")
        try:
            states[target] = EventState(**raw_state)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid runtime state for {target}") from exc
    return states


class StateStore:
    """Durable JSON state store intended for a directory outside Git.

    The primary file is atomically replaced, while the last valid primary is
    retained as ``.bak``. A small exclusive lock file prevents overlapping
    scheduler invocations from replaying the same state concurrently.
    """

    def __init__(self, path: PathLike):
        self.path = Path(path)
        self.backup_path = self.path.with_name(f"{self.path.name}.bak")
        self.lock_path = self.path.with_name(f".{self.path.name}.lock")
        self.recovered_from_backup = False

    def read(self) -> Dict[str, EventState]:
        self.recovered_from_backup = False
        try:
            return self._read_validated(self.path)
        except FileNotFoundError:
            if not self.backup_path.exists():
                return {}
            try:
                recovered = self._read_validated(self.backup_path)
            except (OSError, json.JSONDecodeError, ValueError, TypeError) as backup_error:
                raise StateRecoveryError("verified runtime-state backup is unavailable") from backup_error
            self.recovered_from_backup = True
            return recovered
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as primary_error:
            try:
                recovered = self._read_validated(self.backup_path)
            except (FileNotFoundError, OSError, json.JSONDecodeError, ValueError, TypeError) as backup_error:
                raise StateRecoveryError(
                    "runtime state and verified backup are unavailable"
                ) from primary_error
            self.recovered_from_backup = True
            return recovered

    @staticmethod
    def _read_validated(path: Path) -> Dict[str, EventState]:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("runtime state must be a JSON object")
        return decode_runtime_state(payload)

    def write(self, states: Mapping[str, EventState], updated_at: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._preserve_valid_primary()
        self._atomic_write(self.path, encode_runtime_state(states, updated_at))

    def _preserve_valid_primary(self) -> None:
        try:
            self._read_validated(self.path)
            content = self.path.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError, json.JSONDecodeError, ValueError, TypeError):
            return
        self._atomic_write(self.backup_path, content)

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        temporary = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        try:
            with temporary.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()

    @contextmanager
    def lease(
        self,
        *,
        timeout_seconds: float = 0,
        stale_after_seconds: float = 900,
        poll_interval_seconds: float = 0.05,
    ) -> Iterator[None]:
        """Acquire an exclusive cycle lease and release only our own token."""

        if timeout_seconds < 0:
            raise ValueError("timeout_seconds must be non-negative")
        if stale_after_seconds <= 0:
            raise ValueError("stale_after_seconds must be positive")
        if poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be positive")

        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        started = time.monotonic()
        while True:
            try:
                descriptor = os.open(
                    self.lock_path,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o600,
                )
            except FileExistsError:
                if self._remove_stale_lock(stale_after_seconds):
                    continue
                if time.monotonic() - started >= timeout_seconds:
                    raise StateLockTimeout("runtime state is locked by another cycle")
                time.sleep(poll_interval_seconds)
                continue

            payload = json.dumps(
                {
                    "schema_version": 1,
                    "token": token,
                    "pid": os.getpid(),
                    "acquired_at": utc_now(),
                },
                sort_keys=True,
            ).encode("utf-8")
            try:
                os.write(descriptor, payload)
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            break

        try:
            yield
        finally:
            try:
                payload = json.loads(self.lock_path.read_text(encoding="utf-8"))
                if payload.get("token") == token:
                    self.lock_path.unlink()
            except (FileNotFoundError, OSError, json.JSONDecodeError, AttributeError):
                pass

    def _remove_stale_lock(self, stale_after_seconds: float) -> bool:
        try:
            age = time.time() - self.lock_path.stat().st_mtime
        except FileNotFoundError:
            return True
        if age <= stale_after_seconds:
            return False
        try:
            self.lock_path.unlink()
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False


class CycleJournal:
    """Append-only, redacted JSONL audit journal for completed cycles."""

    def __init__(self, path: PathLike):
        self.path = Path(path)

    def append(self, result: CycleResult) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(
            redact_data(result.to_dict()),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ) + "\n"
        descriptor = os.open(self.path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            os.write(descriptor, line.encode("utf-8"))
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def run_cycle(
    configs: Sequence[ProbeConfig],
    previous_states: Mapping[str, EventState],
    policy: RepairPolicy,
    *,
    probe_runner: ProbeFunction = run_probe,
    observed_at: Optional[str] = None,
    consensus_policy: Optional[ConsensusPolicy] = None,
) -> CycleResult:
    """Run one cycle and return decisions without executing repairs."""

    timestamp = observed_at or utc_now()
    observations = {}

    for config in configs:
        try:
            result = probe_runner(config, observed_at=timestamp)
        except Exception:
            # A runner defect must not authorize a repair. Treat it as a
            # degraded observation and keep the error detail intentionally vague.
            result = CheckResult(
                target=config.id,
                status="degraded",
                observed_at=timestamp,
                error_class="probe_internal_error",
                details={"probe_kind": config.kind},
            )
        observations[config.id] = result

    assessments = (
        aggregate_observations(
            configs,
            observations,
            consensus_policy,
            observed_at=timestamp,
        )
        if consensus_policy is not None
        else {}
    )
    decisions = assessments or observations
    transitions = {}
    next_states = {}
    for target, result in decisions.items():
        state = previous_states.get(target, EventState())
        transition = apply_check(state, result, policy)
        transitions[target] = transition
        next_states[target] = transition.state

    return CycleResult(
        observed_at=timestamp,
        observations=observations,
        transitions=transitions,
        states=next_states,
        assessments=assessments,
    )


def run_cycle_from_files(
    config_path: PathLike,
    state_path: PathLike,
    policy: RepairPolicy,
    *,
    probe_runner: ProbeFunction = run_probe,
    observed_at: Optional[str] = None,
    journal_path: Optional[PathLike] = None,
    notification_outbox_path: Optional[PathLike] = None,
    lock_timeout_seconds: float = 0,
    stale_lock_seconds: float = 900,
    consensus_policy: Optional[ConsensusPolicy] = None,
) -> CycleResult:
    """Run one leased cycle, durably persist state, and optionally journal it."""

    configs = load_probe_configs(config_path)
    store = StateStore(state_path)
    with store.lease(
        timeout_seconds=lock_timeout_seconds,
        stale_after_seconds=stale_lock_seconds,
    ):
        previous_states = store.read()
        result = run_cycle(
            configs,
            previous_states,
            policy,
            probe_runner=probe_runner,
            observed_at=observed_at,
            consensus_policy=consensus_policy,
        )
        result = dataclass_replace(
            result,
            state_recovered_from_backup=store.recovered_from_backup,
        )
        if notification_outbox_path is not None:
            NotificationOutbox(notification_outbox_path).append_new(
                build_notifications(result)
            )
        store.write(result.states, result.observed_at)
        if journal_path is not None:
            CycleJournal(journal_path).append(result)
        return result
