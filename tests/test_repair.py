import os
import subprocess
import sys
import unittest
from types import SimpleNamespace

from ladderctl.contracts import EventState, Transition
from ladderctl.repair import (
    RepairBlocked,
    RepairRegistry,
    RepairRequest,
    build_repair_request,
    execute_repair,
)


REGISTRY = RepairRegistry(
    wrapper_path=sys.executable,
    allowed_services={"vps-primary": ("xray", "x-ui")},
)


def repair_transition():
    return Transition(
        state=EventState(state="repairing", auto_repairs=1),
        action="repair",
        reason="confirmed_failure_allowlisted_repair",
    )


class RepairTests(unittest.TestCase):
    def test_request_requires_backup_and_allowlisted_service(self):
        request = build_repair_request(
            repair_transition(),
            incident_id="INC-20260815-0001",
            target="vps-primary",
            service="xray",
            registry=REGISTRY,
            backup_verified=True,
            created_at="2026-08-15T00:00:00+00:00",
        )

        self.assertEqual(request.action, "restart_service")
        self.assertTrue(request.backup_verified)
        self.assertEqual(request.to_dict()["service"], "xray")

        with self.assertRaises(RepairBlocked):
            build_repair_request(
                repair_transition(),
                incident_id="INC-20260815-0001",
                target="vps-primary",
                service="xray",
                registry=REGISTRY,
                backup_verified=False,
            )
        with self.assertRaises(RepairBlocked):
            build_repair_request(
                repair_transition(),
                incident_id="INC-20260815-0001",
                target="vps-primary",
                service="unknown",
                registry=REGISTRY,
                backup_verified=True,
            )

    def test_non_repair_transition_creates_no_request(self):
        transition = Transition(
            state=EventState(),
            action="observe",
            reason="healthy_probe",
        )

        request = build_repair_request(
            transition,
            incident_id="INC-20260815-0001",
            target="vps-primary",
            service="xray",
            registry=REGISTRY,
            backup_verified=True,
        )

        self.assertIsNone(request)

    def test_execute_success_uses_fixed_argument_vector_and_discards_output(self):
        request = build_repair_request(
            repair_transition(),
            incident_id="INC-20260815-0001",
            target="vps-primary",
            service="xray",
            registry=REGISTRY,
            backup_verified=True,
            created_at="2026-08-15T00:00:00+00:00",
        )
        calls = []

        def runner(command, **kwargs):
            calls.append((command, kwargs))
            return SimpleNamespace(returncode=0, stdout="secret output", stderr="secret error")

        outcome = execute_repair(request, REGISTRY, command_runner=runner)

        self.assertTrue(outcome.succeeded)
        self.assertEqual(outcome.exit_code, 0)
        self.assertEqual(
            calls[0][0],
            [
                sys.executable,
                "--action",
                "restart_service",
                "--target",
                "vps-primary",
                "--service",
                "xray",
                "--incident-id",
                "INC-20260815-0001",
            ],
        )
        self.assertFalse(calls[0][1]["shell"])
        self.assertTrue(calls[0][1]["capture_output"])
        self.assertNotIn("secret output", outcome.to_dict().__repr__())

    def test_execute_nonzero_exit_is_classified_without_output_leakage(self):
        request = build_repair_request(
            repair_transition(),
            incident_id="INC-20260815-0001",
            target="vps-primary",
            service="x-ui",
            registry=REGISTRY,
            backup_verified=True,
        )

        outcome = execute_repair(
            request,
            REGISTRY,
            command_runner=lambda command, **kwargs: SimpleNamespace(
                returncode=42,
                stdout="private output",
                stderr="private error",
            ),
        )

        self.assertFalse(outcome.succeeded)
        self.assertEqual(outcome.error_class, "wrapper_nonzero_exit")
        self.assertNotIn("private output", outcome.to_dict().__repr__())

    def test_missing_wrapper_and_timeout_are_safe_failures(self):
        missing = RepairRegistry(
            wrapper_path=os.path.join(os.path.dirname(sys.executable), "missing-wrapper"),
            allowed_services={"vps-primary": ("xray",)},
        )
        request = build_repair_request(
            repair_transition(),
            incident_id="INC-20260815-0001",
            target="vps-primary",
            service="xray",
            registry=missing,
            backup_verified=True,
        )
        missing_outcome = execute_repair(request, missing)
        self.assertEqual(missing_outcome.error_class, "wrapper_unavailable")

        timeout_outcome = execute_repair(
            request,
            REGISTRY,
            command_runner=lambda command, **kwargs: (_ for _ in ()).throw(
                subprocess.TimeoutExpired(command, kwargs["timeout"])
            ),
        )
        self.assertEqual(timeout_outcome.error_class, "wrapper_timeout")

    def test_invalid_identifiers_are_blocked(self):
        with self.assertRaises(RepairBlocked):
            build_repair_request(
                repair_transition(),
                incident_id="INC;rm -rf",
                target="vps-primary",
                service="xray",
                registry=REGISTRY,
                backup_verified=True,
            )

        direct_request = RepairRequest(
            incident_id="INC;rm -rf",
            target="vps-primary",
            service="xray",
            action="restart_service",
            created_at="2026-08-15T00:00:00+00:00",
            backup_verified=True,
        )
        with self.assertRaises(RepairBlocked):
            execute_repair(direct_request, REGISTRY)


if __name__ == "__main__":
    unittest.main()
