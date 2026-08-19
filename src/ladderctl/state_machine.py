"""Deterministic incident state machine.

This module makes decisions only.  It never opens sockets, runs shell
commands, edits firewall rules, or handles credentials.  A later runner may
execute only the explicit ``repair`` action after applying its own allowlist.
"""

import hashlib
from datetime import datetime, timedelta
from dataclasses import replace
from typing import Optional

from .contracts import CheckResult, EventState, RepairPolicy, Transition


def apply_check(
    state: EventState,
    result: CheckResult,
    policy: RepairPolicy,
) -> Transition:
    """Apply one probe result and return the next state plus a safe action."""

    if result.status == "up":
        return _on_up(state, result, policy)
    if result.status == "degraded":
        return _on_degraded(state, result)
    return _on_down(state, result, policy)


def _on_up(
    state: EventState,
    result: CheckResult,
    policy: RepairPolicy,
) -> Transition:
    if state.state == "muted":
        return Transition(state=state, action="observe", reason="target_is_muted")

    if state.state in {"up", "down_candidate"}:
        next_state = replace(
            state,
            state="up",
            consecutive_failures=0,
            consecutive_successes=0,
            first_failure_at=None,
            incident_id=None,
            auto_repairs=0,
            cooldown_until=None,
            last_transition_at=(
                result.observed_at if state.state == "down_candidate" else state.last_transition_at
            ),
        )
        reason = "healthy_probe" if state.state == "up" else "candidate_cleared"
        return Transition(state=next_state, action="observe", reason=reason)

    if state.state == "recovered":
        next_state = replace(
            state,
            state="up",
            consecutive_failures=0,
            consecutive_successes=0,
            auto_repairs=0,
            first_failure_at=None,
            cooldown_until=None,
            incident_id=None,
            last_transition_at=result.observed_at,
        )
        return Transition(state=next_state, action="observe", reason="recovery_settled")

    successes = state.consecutive_successes + 1
    if successes >= policy.recovery_threshold:
        next_state = replace(
            state,
            state="recovered",
            consecutive_failures=0,
            consecutive_successes=0,
            first_failure_at=None,
            cooldown_until=None,
            last_transition_at=result.observed_at,
        )
        return Transition(
            state=next_state,
            action="recover",
            reason="recovery_threshold_reached",
            notify=True,
        )

    next_state = replace(
        state,
        consecutive_failures=0,
        consecutive_successes=successes,
        first_failure_at=None,
    )
    return Transition(
        state=next_state,
        action="observe",
        reason="recovery_probe_pending",
    )


def _on_degraded(state: EventState, result: CheckResult) -> Transition:
    """Record a warning without treating it as authorization for repair."""

    if state.state in {"up", "down_candidate", "recovered"}:
        next_state = replace(
            state,
            state="up",
            consecutive_failures=0,
            consecutive_successes=0,
            auto_repairs=0,
            first_failure_at=None,
            cooldown_until=None,
            incident_id=None,
        )
    else:
        next_state = replace(state, consecutive_successes=0)
    return Transition(
        state=next_state,
        action="observe",
        reason="degraded_probe_no_auto_repair",
    )


def _on_down(
    state: EventState,
    result: CheckResult,
    policy: RepairPolicy,
) -> Transition:
    if state.state == "muted":
        return Transition(state=state, action="observe", reason="target_is_muted")

    failures = state.consecutive_failures + 1
    first_failure_at = state.first_failure_at or result.observed_at
    incident_id = state.incident_id or _incident_id(result.target, first_failure_at)
    base = replace(
        state,
        consecutive_failures=failures,
        consecutive_successes=0,
        first_failure_at=first_failure_at,
        incident_id=incident_id,
    )

    if state.state in {"up", "recovered"}:
        return Transition(
            state=replace(base, state="down_candidate", last_transition_at=result.observed_at),
            action="observe",
            reason="failure_candidate_started",
        )

    if state.state == "escalated":
        return Transition(state=base, action="observe", reason="incident_already_escalated")

    if failures < policy.failure_threshold:
        return Transition(
            state=replace(base, state="down_candidate"),
            action="observe",
            reason="failure_threshold_pending",
        )

    if not _grace_elapsed(first_failure_at, result.observed_at, policy.grace_period_seconds):
        return Transition(
            state=replace(base, state="down_candidate"),
            action="observe",
            reason="grace_period_pending",
        )

    if _cooldown_active(state.cooldown_until, result.observed_at):
        next_state = replace(base, state="down_confirmed", last_transition_at=result.observed_at)
        return Transition(
            state=next_state,
            action="cooldown",
            reason="repair_cooldown_active",
            notify=True,
        )

    if state.auto_repairs >= policy.max_auto_repairs:
        next_state = replace(base, state="escalated", last_transition_at=result.observed_at)
        return Transition(
            state=next_state,
            action="notify",
            reason="auto_repair_budget_exhausted",
            notify=True,
        )

    next_state = replace(
        base,
        state="repairing",
        auto_repairs=state.auto_repairs + 1,
        cooldown_until=_add_seconds(result.observed_at, policy.cooldown_seconds),
        last_transition_at=result.observed_at,
    )
    return Transition(
        state=next_state,
        action="repair",
        reason="confirmed_failure_allowlisted_repair",
    )


def _parse_timestamp(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _grace_elapsed(start: str, end: str, seconds: int) -> bool:
    start_dt = _parse_timestamp(start)
    end_dt = _parse_timestamp(end)
    if start_dt is None or end_dt is None:
        return False
    return (end_dt - start_dt).total_seconds() >= seconds


def _cooldown_active(until: Optional[str], now: str) -> bool:
    until_dt = _parse_timestamp(until)
    now_dt = _parse_timestamp(now)
    if until_dt is None or now_dt is None:
        return False
    return now_dt < until_dt


def _add_seconds(timestamp: str, seconds: int) -> Optional[str]:
    parsed = _parse_timestamp(timestamp)
    if parsed is None:
        return None
    return (parsed + timedelta(seconds=seconds)).isoformat()


def _incident_id(target: str, first_failure_at: str) -> str:
    digest = hashlib.sha256(f"{target}|{first_failure_at}".encode("utf-8")).hexdigest()[:16]
    return f"INC-{digest}"
