import unittest

from ladderctl.contracts import CheckResult, EventState, RepairPolicy
from ladderctl.state_machine import apply_check


TARGET = "public-egress"
POLICY = RepairPolicy(grace_period_seconds=0, cooldown_seconds=600)


def check(status, timestamp):
    return CheckResult(
        target=TARGET,
        status=status,
        observed_at=timestamp,
        latency_ms=120 if status != "down" else None,
        error_class=None if status != "down" else "connect_timeout",
        evidence_ref="evidence/redacted/2026-08-15T00-00-00Z.json",
    )


class StateMachineTests(unittest.TestCase):
    def test_requires_three_failures_before_repair(self):
        state = EventState()
        first = apply_check(state, check("down", "2026-08-15T00:00:00+00:00"), POLICY)
        second = apply_check(first.state, check("down", "2026-08-15T00:00:01+00:00"), POLICY)
        third = apply_check(second.state, check("down", "2026-08-15T00:00:02+00:00"), POLICY)

        self.assertEqual(first.state.state, "down_candidate")
        self.assertEqual(second.state.state, "down_candidate")
        self.assertEqual(third.action, "repair")
        self.assertEqual(third.state.state, "repairing")
        self.assertEqual(third.state.auto_repairs, 1)

    def test_degraded_never_authorizes_repair(self):
        state = EventState()
        for index in range(5):
            transition = apply_check(
                state,
                check("degraded", f"2026-08-15T00:00:0{index}+00:00"),
                POLICY,
            )
            state = transition.state

        self.assertEqual(state.state, "up")
        self.assertEqual(transition.action, "observe")
        self.assertFalse(transition.notify)

    def test_recovery_requires_two_successes(self):
        state = EventState()
        for timestamp in (
            "2026-08-15T00:00:00+00:00",
            "2026-08-15T00:00:01+00:00",
            "2026-08-15T00:00:02+00:00",
        ):
            state = apply_check(state, check("down", timestamp), POLICY).state

        first_up = apply_check(state, check("up", "2026-08-15T00:01:00+00:00"), POLICY)
        second_up = apply_check(first_up.state, check("up", "2026-08-15T00:01:01+00:00"), POLICY)

        self.assertEqual(first_up.action, "observe")
        self.assertEqual(second_up.action, "recover")
        self.assertEqual(second_up.state.state, "recovered")
        self.assertTrue(second_up.notify)

    def test_cooldown_blocks_a_second_repair(self):
        state = EventState()
        for timestamp in (
            "2026-08-15T00:00:00+00:00",
            "2026-08-15T00:00:01+00:00",
            "2026-08-15T00:00:02+00:00",
        ):
            state = apply_check(state, check("down", timestamp), POLICY).state

        transition = apply_check(state, check("down", "2026-08-15T00:01:00+00:00"), POLICY)

        self.assertEqual(transition.action, "cooldown")
        self.assertEqual(transition.state.state, "down_confirmed")
        self.assertTrue(transition.notify)
        self.assertEqual(transition.state.auto_repairs, 1)

    def test_repair_budget_exhaustion_escalates_after_cooldown(self):
        state = EventState()
        for timestamp in (
            "2026-08-15T00:00:00+00:00",
            "2026-08-15T00:00:01+00:00",
            "2026-08-15T00:00:02+00:00",
        ):
            state = apply_check(state, check("down", timestamp), POLICY).state

        after_cooldown = apply_check(
            state,
            check("down", "2026-08-15T00:11:00+00:00"),
            POLICY,
        )

        self.assertEqual(after_cooldown.action, "notify")
        self.assertEqual(after_cooldown.state.state, "escalated")
        self.assertTrue(after_cooldown.notify)

    def test_escalation_is_edge_triggered(self):
        escalated = EventState(
            state="escalated",
            consecutive_failures=4,
            auto_repairs=1,
            incident_id="INC-20260815-0001",
        )
        transition = apply_check(
            escalated,
            check("down", "2026-08-15T00:20:00+00:00"),
            POLICY,
        )

        self.assertEqual(transition.action, "observe")
        self.assertFalse(transition.notify)
        self.assertEqual(transition.state.state, "escalated")


if __name__ == "__main__":
    unittest.main()
