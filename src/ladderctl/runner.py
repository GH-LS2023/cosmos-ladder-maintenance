"""Read-only cycle runner for the future Mac mini control plane.

This module composes configuration loading, probes, and the event state
machine. It persists only normalized runtime state. It deliberately does not
consume the ``repair`` action; a later, separately reviewed executor must do
that under an allowlist.
"""

import json
import os
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Sequence, Tuple, Union

from .contracts import CheckResult, EventState, RepairPolicy, Transition
from .probes import ProbeConfig, run_probe
from .redaction import redact_data
from .state_machine import apply_check


STATE_SCHEMA_VERSION = 1
PathLike = Union[str, Path]
ProbeFunction = Callable[..., CheckResult]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class CycleResult:
    """All safe outputs from one complete probe cycle."""

    observed_at: str
    observations: Mapping[str, CheckResult]
    transitions: Mapping[str, Transition]
    states: Mapping[str, EventState]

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
    """Atomic JSON state store intended for a directory outside the Git checkout."""

    def __init__(self, path: PathLike):
        self.path = Path(path)

    def read(self) -> Dict[str, EventState]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if not isinstance(payload, dict):
            raise ValueError("runtime state must be a JSON object")
        return decode_runtime_state(payload)

    def write(self, states: Mapping[str, EventState], updated_at: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")
        try:
            temporary.write_text(
                encode_runtime_state(states, updated_at),
                encoding="utf-8",
                newline="\n",
            )
            os.replace(temporary, self.path)
        finally:
            if temporary.exists():
                temporary.unlink()


def run_cycle(
    configs: Sequence[ProbeConfig],
    previous_states: Mapping[str, EventState],
    policy: RepairPolicy,
    *,
    probe_runner: ProbeFunction = run_probe,
    observed_at: Optional[str] = None,
) -> CycleResult:
    """Run one cycle and return decisions without executing repairs."""

    timestamp = observed_at or utc_now()
    observations = {}
    transitions = {}
    next_states = dict(previous_states)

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
        state = next_states.get(config.id, EventState())
        transition = apply_check(state, result, policy)
        observations[config.id] = result
        transitions[config.id] = transition
        next_states[config.id] = transition.state

    return CycleResult(
        observed_at=timestamp,
        observations=observations,
        transitions=transitions,
        states=next_states,
    )


def run_cycle_from_files(
    config_path: PathLike,
    state_path: PathLike,
    policy: RepairPolicy,
    *,
    probe_runner: ProbeFunction = run_probe,
    observed_at: Optional[str] = None,
) -> CycleResult:
    """Run one cycle from JSON config and atomically persist next state."""

    configs = load_probe_configs(config_path)
    store = StateStore(state_path)
    result = run_cycle(
        configs,
        store.read(),
        policy,
        probe_runner=probe_runner,
        observed_at=observed_at,
    )
    store.write(result.states, result.observed_at)
    return result
