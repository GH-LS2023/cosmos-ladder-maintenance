"""Core contracts for the unattended ladder maintenance controller."""

from .aggregation import ConsensusPolicy, aggregate_observations
from .contracts import CheckResult, EventState, RepairPolicy, Transition
from .evidence import build_manifest
from .probes import ProbeConfig, run_probe
from .notifications import (
    NotificationEvent,
    NotificationOutbox,
    build_notifications,
)
from .redaction import redact_data, redact_json, redact_text, sha256_text
from .repair import (
    RepairBlocked,
    RepairOutcome,
    RepairRegistry,
    RepairRequest,
    build_repair_request,
    execute_repair,
)
from .runner import (
    CycleJournal,
    CycleResult,
    StateLockTimeout,
    StateRecoveryError,
    StateStore,
    decode_runtime_state,
    encode_runtime_state,
    load_probe_configs,
    run_cycle,
    run_cycle_from_files,
)
from .state_machine import apply_check
from .version import __version__

__all__ = [
    "CheckResult",
    "ConsensusPolicy",
    "EventState",
    "RepairPolicy",
    "Transition",
    "apply_check",
    "aggregate_observations",
    "build_manifest",
    "ProbeConfig",
    "run_probe",
    "NotificationEvent",
    "NotificationOutbox",
    "build_notifications",
    "CycleResult",
    "CycleJournal",
    "StateStore",
    "StateLockTimeout",
    "StateRecoveryError",
    "decode_runtime_state",
    "encode_runtime_state",
    "load_probe_configs",
    "run_cycle",
    "run_cycle_from_files",
    "redact_data",
    "redact_json",
    "redact_text",
    "sha256_text",
    "RepairBlocked",
    "RepairOutcome",
    "RepairRegistry",
    "RepairRequest",
    "build_repair_request",
    "execute_repair",
    "__version__",
]
