import json
import tempfile
import unittest
from pathlib import Path

from ladderctl.aggregation import ConsensusPolicy, aggregate_observations
from ladderctl.contracts import CheckResult, EventState, RepairPolicy
from ladderctl.notifications import NotificationOutbox, build_notifications
from ladderctl.probes import ProbeConfig
from ladderctl.runner import CycleResult, run_cycle
from ladderctl.state_machine import apply_check


ROOT = Path(__file__).resolve().parents[1]
OBSERVED_AT = "2026-08-19T01:00:00+00:00"


def result(target, status):
    return CheckResult(
        target=target,
        status=status,
        observed_at=OBSERVED_AT,
        last_success_at=OBSERVED_AT if status == "up" else None,
        error_class="connect_failed" if status == "down" else None,
    )


class ConsensusTests(unittest.TestCase):
    def setUp(self):
        self.configs = (
            ProbeConfig(
                id="vps-local",
                service="proxy-service",
                vantage="local",
                kind="tcp",
                host="127.0.0.1",
                port=443,
            ),
            ProbeConfig(
                id="mac-external",
                service="proxy-service",
                vantage="external",
                kind="tcp",
                host="example.invalid",
                port=443,
            ),
        )
        self.policy = ConsensusPolicy(min_sources=2, min_external_sources=1)

    def test_one_failure_is_degraded_and_cannot_authorize_repair(self):
        observations = {
            "vps-local": result("vps-local", "down"),
            "mac-external": result("mac-external", "up"),
        }

        assessment = aggregate_observations(
            self.configs,
            observations,
            self.policy,
            observed_at=OBSERVED_AT,
        )["proxy-service"]

        self.assertEqual(assessment.status, "degraded")
        self.assertEqual(assessment.error_class, "failure_consensus_pending")

    def test_local_and_external_failure_reach_service_consensus(self):
        observations = {
            "vps-local": result("vps-local", "down"),
            "mac-external": result("mac-external", "down"),
        }

        assessment = aggregate_observations(
            self.configs,
            observations,
            self.policy,
            observed_at=OBSERVED_AT,
        )["proxy-service"]

        self.assertEqual(assessment.status, "down")
        self.assertEqual(assessment.details["external_down_count"], 1)

    def test_runner_applies_state_machine_only_to_service_assessment(self):
        cycle = run_cycle(
            self.configs,
            {},
            RepairPolicy(grace_period_seconds=0),
            probe_runner=lambda config, observed_at: result(config.id, "down"),
            observed_at=OBSERVED_AT,
            consensus_policy=self.policy,
        )

        self.assertEqual(set(cycle.observations), {"vps-local", "mac-external"})
        self.assertEqual(set(cycle.assessments), {"proxy-service"})
        self.assertEqual(set(cycle.transitions), {"proxy-service"})
        self.assertEqual(cycle.transitions["proxy-service"].state.state, "down_candidate")

    def test_pending_consensus_clears_an_old_failure_candidate(self):
        previous = EventState(
            state="down_candidate",
            consecutive_failures=2,
            first_failure_at=OBSERVED_AT,
            incident_id="INC-old",
        )
        cycle = run_cycle(
            self.configs,
            {"proxy-service": previous},
            RepairPolicy(grace_period_seconds=0),
            probe_runner=lambda config, observed_at: result(
                config.id,
                "down" if config.vantage == "local" else "up",
            ),
            observed_at=OBSERVED_AT,
            consensus_policy=self.policy,
        )

        state = cycle.states["proxy-service"]
        self.assertEqual(state.state, "up")
        self.assertEqual(state.consecutive_failures, 0)
        self.assertIsNone(state.incident_id)


class NotificationTests(unittest.TestCase):
    def _notifying_cycle(self):
        policy = RepairPolicy(grace_period_seconds=0, cooldown_seconds=600)
        state = EventState()
        for timestamp in (
            "2026-08-19T01:00:00+00:00",
            "2026-08-19T01:00:01+00:00",
            "2026-08-19T01:00:02+00:00",
        ):
            state = apply_check(state, result("proxy-service", "down"), policy).state
        transition = apply_check(state, result("proxy-service", "down"), policy)
        return CycleResult(
            observed_at=OBSERVED_AT,
            observations={},
            transitions={"proxy-service": transition},
            states={"proxy-service": transition.state},
        )

    def test_notification_outbox_deduplicates_same_incident_edge(self):
        events = build_notifications(self._notifying_cycle())
        self.assertEqual(len(events), 1)
        self.assertTrue(events[0].incident_id.startswith("INC-"))

        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path = Path(directory) / "notifications.jsonl"
            outbox = NotificationOutbox(path)
            first = outbox.append_new(events)
            second = outbox.append_new(events)
            lines = path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(len(first), 1)
        self.assertEqual(second, ())
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["severity"], "warning")

    def test_healthy_observation_produces_no_notification(self):
        cycle = run_cycle(
            [ProbeConfig(id="healthy", kind="tcp", host="127.0.0.1", port=443)],
            {},
            RepairPolicy(),
            probe_runner=lambda config, observed_at: result(config.id, "up"),
            observed_at=OBSERVED_AT,
        )
        self.assertEqual(build_notifications(cycle), ())

    def test_recovery_notification_settles_once_and_clears_incident(self):
        policy = RepairPolicy(grace_period_seconds=0, recovery_threshold=2)
        state = EventState()
        for index in range(3):
            state = apply_check(
                state,
                CheckResult("service", "down", f"2026-08-19T01:00:0{index}+00:00"),
                policy,
            ).state
        first = apply_check(state, CheckResult("service", "up", OBSERVED_AT), policy)
        recovered = apply_check(first.state, CheckResult("service", "up", OBSERVED_AT), policy)
        settled = apply_check(recovered.state, CheckResult("service", "up", OBSERVED_AT), policy)

        self.assertTrue(recovered.notify)
        self.assertEqual(settled.state.state, "up")
        self.assertIsNone(settled.state.incident_id)
        self.assertFalse(settled.notify)


if __name__ == "__main__":
    unittest.main()
