"""Allowlisted repair planning and wrapper execution boundary.

The gateway is the only place where a future runner may turn a state-machine
``repair`` decision into a process invocation. It never builds a shell string,
accepts arbitrary commands, or connects to SSH itself.
"""

import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Sequence, Tuple

from .contracts import Transition


SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
RESTART_SERVICE = "restart_service"


class RepairBlocked(ValueError):
    """Raised when a repair request fails a hard safety gate."""


@dataclass(frozen=True)
class RepairRegistry:
    """Registered wrapper and target/service allowlist."""

    wrapper_path: str
    allowed_services: Mapping[str, Tuple[str, ...]]

    def __post_init__(self) -> None:
        if not os.path.isabs(self.wrapper_path):
            raise ValueError("wrapper_path must be absolute")
        if not self.allowed_services:
            raise ValueError("allowed_services must not be empty")
        for target, services in self.allowed_services.items():
            _validate_id("target", target)
            if not services:
                raise ValueError(f"no services registered for {target}")
            for service in services:
                _validate_id("service", service)

    def allows(self, target: str, service: str) -> bool:
        return service in self.allowed_services.get(target, ())


@dataclass(frozen=True)
class RepairRequest:
    incident_id: str
    target: str
    service: str
    action: str
    created_at: str
    backup_verified: bool

    def to_dict(self) -> Dict:
        return {
            "incident_id": self.incident_id,
            "target": self.target,
            "service": self.service,
            "action": self.action,
            "created_at": self.created_at,
            "backup_verified": self.backup_verified,
        }


@dataclass(frozen=True)
class RepairOutcome:
    request: RepairRequest
    succeeded: bool
    exit_code: Optional[int]
    error_class: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "request": self.request.to_dict(),
            "succeeded": self.succeeded,
            "exit_code": self.exit_code,
            "error_class": self.error_class,
        }


def build_repair_request(
    transition: Transition,
    *,
    incident_id: str,
    target: str,
    service: str,
    registry: RepairRegistry,
    backup_verified: bool,
    created_at: Optional[str] = None,
) -> Optional[RepairRequest]:
    """Convert exactly one state-machine repair decision into a safe request."""

    if transition.action != "repair":
        return None
    if transition.state.state != "repairing":
        raise RepairBlocked("repair action requires repairing state")
    if not backup_verified:
        raise RepairBlocked("backup_not_verified")
    _validate_id("incident_id", incident_id)
    _validate_id("target", target)
    _validate_id("service", service)
    if not registry.allows(target, service):
        raise RepairBlocked("target_or_service_not_allowlisted")

    return RepairRequest(
        incident_id=incident_id,
        target=target,
        service=service,
        action=RESTART_SERVICE,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
        backup_verified=True,
    )


CommandRunner = Callable[..., object]


def execute_repair(
    request: RepairRequest,
    registry: RepairRegistry,
    *,
    command_runner: CommandRunner = subprocess.run,
    timeout_seconds: int = 30,
) -> RepairOutcome:
    """Invoke only the registered wrapper with a fixed argument vector.

    Wrapper stdout/stderr are captured but intentionally discarded. The
    wrapper must write its own redacted audit record and return a meaningful
    exit code; this gateway returns only a classified outcome.
    """

    _validate_id("incident_id", request.incident_id)
    _validate_id("target", request.target)
    _validate_id("service", request.service)
    if request.action != RESTART_SERVICE:
        raise RepairBlocked("action_not_allowlisted")
    if not request.backup_verified:
        raise RepairBlocked("backup_not_verified")
    if not registry.allows(request.target, request.service):
        raise RepairBlocked("target_or_service_not_allowlisted")
    if timeout_seconds <= 0 or timeout_seconds > 120:
        raise ValueError("timeout_seconds must be between 1 and 120")

    wrapper = Path(registry.wrapper_path)
    if not wrapper.is_file():
        return RepairOutcome(
            request=request,
            succeeded=False,
            exit_code=None,
            error_class="wrapper_unavailable",
        )

    command = [
        str(wrapper),
        "--action",
        request.action,
        "--target",
        request.target,
        "--service",
        request.service,
        "--incident-id",
        request.incident_id,
    ]
    try:
        completed = command_runner(
            command,
            check=False,
            shell=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        return RepairOutcome(
            request=request,
            succeeded=False,
            exit_code=None,
            error_class="wrapper_timeout",
        )
    except OSError:
        return RepairOutcome(
            request=request,
            succeeded=False,
            exit_code=None,
            error_class="wrapper_os_error",
        )

    exit_code = getattr(completed, "returncode", None)
    return RepairOutcome(
        request=request,
        succeeded=exit_code == 0,
        exit_code=exit_code,
        error_class=None if exit_code == 0 else "wrapper_nonzero_exit",
    )


def _validate_id(label: str, value: str) -> None:
    if not isinstance(value, str) or not SAFE_ID_RE.fullmatch(value):
        raise RepairBlocked(f"invalid_{label}")
