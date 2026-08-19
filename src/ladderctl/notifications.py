"""Secret-free, idempotent notification outbox.

This layer records decision events for a separately configured delivery agent.
It deliberately performs no network I/O and accepts no webhook URL or token.
"""

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Optional, Tuple, Union

from .redaction import redact_data


PathLike = Union[str, Path]


@dataclass(frozen=True)
class NotificationEvent:
    event_id: str
    target: str
    observed_at: str
    severity: str
    state: str
    reason: str
    incident_id: Optional[str]

    def to_dict(self):
        return asdict(self)


def build_notifications(cycle_result) -> Tuple[NotificationEvent, ...]:
    """Select only explicit state-machine notification edges."""

    events = []
    for target, transition in sorted(cycle_result.transitions.items()):
        if not transition.notify:
            continue
        incident_id = transition.state.incident_id
        identity = "|".join(
            (
                target,
                incident_id or "no-incident",
                transition.state.state,
                transition.reason,
            )
        )
        event_id = "NOT-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]
        severity = (
            "critical"
            if transition.state.state == "escalated"
            else "info"
            if transition.action == "recover"
            else "warning"
        )
        events.append(
            NotificationEvent(
                event_id=event_id,
                target=target,
                observed_at=cycle_result.observed_at,
                severity=severity,
                state=transition.state.state,
                reason=transition.reason,
                incident_id=incident_id,
            )
        )
    return tuple(events)


class NotificationOutbox:
    """Append new events once; a delivery adapter may tail this JSONL later."""

    def __init__(self, path: PathLike):
        self.path = Path(path)

    def append_new(self, events: Iterable[NotificationEvent]) -> Tuple[str, ...]:
        seen = self._read_event_ids()
        pending = [event for event in events if event.event_id not in seen]
        if not pending:
            return ()

        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = "".join(
            json.dumps(
                redact_data(event.to_dict()),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
            for event in pending
        ).encode("utf-8")
        descriptor = os.open(self.path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            os.write(descriptor, payload)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return tuple(event.event_id for event in pending)

    def _read_event_ids(self):
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return set()
        event_ids = set()
        for line_number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
                event_id = payload["event_id"]
            except (json.JSONDecodeError, KeyError, TypeError) as exc:
                raise ValueError(f"invalid notification outbox line {line_number}") from exc
            if not isinstance(event_id, str) or not event_id.startswith("NOT-"):
                raise ValueError(f"invalid notification event id on line {line_number}")
            event_ids.add(event_id)
        return event_ids
