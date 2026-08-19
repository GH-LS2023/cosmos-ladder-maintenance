import json
import os
import tempfile
import unittest
from pathlib import Path

from ladderctl.contracts import CheckResult, EventState, RepairPolicy
from ladderctl.runner import (
    CycleJournal,
    StateLockTimeout,
    StateStore,
    run_cycle,
)


OBSERVED_AT = "2026-08-19T00:00:00+00:00"
ROOT = Path(__file__).resolve().parents[1]


class ResilientRuntimeTests(unittest.TestCase):
    def test_cycle_lease_blocks_overlap_and_releases_its_lock(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            store = StateStore(Path(directory) / "state.json")

            with store.lease():
                self.assertTrue(store.lock_path.exists())
                with self.assertRaises(StateLockTimeout):
                    with StateStore(store.path).lease():
                        self.fail("overlapping cycle acquired the same state")

            self.assertFalse(store.lock_path.exists())

    def test_stale_cycle_lease_is_reclaimed(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            store = StateStore(Path(directory) / "state.json")
            store.lock_path.parent.mkdir(parents=True, exist_ok=True)
            store.lock_path.write_text("{}", encoding="utf-8")
            os.utime(store.lock_path, (1, 1))

            with store.lease(stale_after_seconds=1):
                self.assertTrue(store.lock_path.exists())

            self.assertFalse(store.lock_path.exists())

    def test_invalid_primary_recovers_from_last_valid_backup(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            store = StateStore(Path(directory) / "state.json")
            first = {"service": EventState(state="down_candidate", consecutive_failures=1)}
            second = {"service": EventState(state="down_candidate", consecutive_failures=2)}
            store.write(first, OBSERVED_AT)
            store.write(second, OBSERVED_AT)
            store.path.write_text("{broken", encoding="utf-8")

            recovered = store.read()

            self.assertEqual(recovered, first)
            self.assertTrue(store.recovered_from_backup)

    def test_missing_primary_recovers_from_last_valid_backup(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            store = StateStore(Path(directory) / "state.json")
            first = {"service": EventState(state="down_candidate", consecutive_failures=1)}
            second = {"service": EventState(state="down_candidate", consecutive_failures=2)}
            store.write(first, OBSERVED_AT)
            store.write(second, OBSERVED_AT)
            store.path.unlink()

            recovered = store.read()

            self.assertEqual(recovered, first)
            self.assertTrue(store.recovered_from_backup)

    def test_cycle_journal_is_jsonl_redacted_and_durable(self):
        config = type("Config", (), {"id": "target", "kind": "http"})()

        def probe(_config, *, observed_at):
            return CheckResult(
                target="target",
                status="up",
                observed_at=observed_at,
                details={"token": "secret", "url": "https://secret.invalid/path"},
            )

        result = run_cycle(
            [config],
            {},
            RepairPolicy(),
            probe_runner=probe,
            observed_at=OBSERVED_AT,
        )
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path = Path(directory) / "cycles.jsonl"
            CycleJournal(path).append(result)
            payload = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(payload["observations"]["target"]["details"]["token"], "[REDACTED]")
        self.assertNotIn("secret.invalid", repr(payload))


if __name__ == "__main__":
    unittest.main()
