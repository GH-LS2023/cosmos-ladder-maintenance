import json
import unittest

from ladderctl.contracts import CheckResult, EventState, RepairPolicy
from ladderctl.runner import (
    decode_runtime_state,
    encode_runtime_state,
    load_probe_configs,
    run_cycle,
)


OBSERVED_AT = "2026-08-15T00:00:00+00:00"


class TextPath:
    def __init__(self, content):
        self.content = content

    def read_text(self, encoding):
        return self.content


class RunnerTests(unittest.TestCase):
    def test_load_probe_configs_strictly_validates_and_normalizes(self):
        path = TextPath(
            json.dumps(
                {
                    "schema_version": 1,
                    "probes": [
                        {
                            "id": "tcp-check",
                            "kind": "tcp",
                            "host": "example.invalid",
                            "port": 443,
                            "expected_statuses": [200, 204],
                        }
                    ],
                }
            )
        )

        configs = load_probe_configs(path)

        self.assertEqual(len(configs), 1)
        self.assertEqual(configs[0].expected_statuses, (200, 204))

    def test_load_probe_configs_rejects_unknown_fields_and_duplicates(self):
        unknown = TextPath(
            json.dumps(
                {
                    "schema_version": 1,
                    "probes": [
                        {
                            "id": "tcp-check",
                            "kind": "tcp",
                            "host": "example.invalid",
                            "port": 443,
                            "command": "restart xray",
                        }
                    ],
                }
            )
        )
        with self.assertRaises(ValueError):
            load_probe_configs(unknown)

        duplicate = TextPath(
            json.dumps(
                {
                    "schema_version": 1,
                    "probes": [
                        {
                            "id": "same",
                            "kind": "tcp",
                            "host": "example.invalid",
                            "port": 443,
                        },
                        {
                            "id": "same",
                            "kind": "tcp",
                            "host": "example.invalid",
                            "port": 8443,
                        },
                    ],
                }
            )
        )
        with self.assertRaises(ValueError):
            load_probe_configs(duplicate)

    def test_runtime_state_round_trip_is_deterministic(self):
        states = {
            "vps-tcp-443": EventState(
                state="down_candidate",
                consecutive_failures=2,
                first_failure_at=OBSERVED_AT,
                incident_id="INC-test-1",
            )
        }

        encoded = encode_runtime_state(states, OBSERVED_AT)
        decoded = decode_runtime_state(json.loads(encoded))

        self.assertEqual(decoded, states)
        self.assertIn('"schema_version": 1', encoded)
        self.assertNotIn("password", encoded)

    def test_cycle_replays_state_machine_without_executing_repair(self):
        configs = [
            type("Config", (), {"id": "down-target", "kind": "tcp"})(),
            type("Config", (), {"id": "healthy-target", "kind": "http"})(),
        ]

        def fake_probe(config, *, observed_at):
            status = "down" if config.id == "down-target" else "up"
            return CheckResult(
                target=config.id,
                status=status,
                observed_at=observed_at,
                error_class="connect_timeout" if status == "down" else None,
                details={"probe_kind": config.kind},
            )

        result = run_cycle(
            configs,
            {},
            RepairPolicy(grace_period_seconds=0),
            probe_runner=fake_probe,
            observed_at=OBSERVED_AT,
        )

        self.assertEqual(result.transitions["down-target"].action, "observe")
        self.assertEqual(result.states["down-target"].state, "down_candidate")
        self.assertEqual(result.states["healthy-target"].state, "up")
        self.assertNotIn("repair", result.to_dict()["observations"]["down-target"])

    def test_probe_internal_error_is_degraded_and_cannot_repair(self):
        config = type("Config", (), {"id": "broken-probe", "kind": "tcp"})()

        def failing_probe(config, *, observed_at):
            raise RuntimeError("would contain sensitive implementation details")

        result = run_cycle(
            [config],
            {},
            RepairPolicy(grace_period_seconds=0),
            probe_runner=failing_probe,
            observed_at=OBSERVED_AT,
        )

        observation = result.observations["broken-probe"]
        self.assertEqual(observation.status, "degraded")
        self.assertEqual(observation.error_class, "probe_internal_error")
        self.assertEqual(result.transitions["broken-probe"].action, "observe")
        self.assertNotIn("sensitive implementation details", result.to_dict().__repr__())


if __name__ == "__main__":
    unittest.main()
