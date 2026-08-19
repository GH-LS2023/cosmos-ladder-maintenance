"""Command line entry point for one read-only maintenance cycle."""

import argparse
import json

from .contracts import RepairPolicy
from .runner import run_cycle_from_files


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one read-only ladder health cycle")
    parser.add_argument("--config", required=True, help="Path to the probe JSON config")
    parser.add_argument("--state", required=True, help="Path to runtime state JSON")
    parser.add_argument("--journal", help="Path to the redacted append-only cycle JSONL")
    parser.add_argument("--lock-timeout-seconds", type=float, default=0)
    parser.add_argument("--stale-lock-seconds", type=float, default=900)
    parser.add_argument("--failure-threshold", type=int, default=3)
    parser.add_argument("--recovery-threshold", type=int, default=2)
    parser.add_argument("--grace-period-seconds", type=int, default=120)
    parser.add_argument("--cooldown-seconds", type=int, default=600)
    parser.add_argument("--max-auto-repairs", type=int, default=1)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    policy = RepairPolicy(
        failure_threshold=args.failure_threshold,
        recovery_threshold=args.recovery_threshold,
        grace_period_seconds=args.grace_period_seconds,
        cooldown_seconds=args.cooldown_seconds,
        max_auto_repairs=args.max_auto_repairs,
    )
    result = run_cycle_from_files(
        args.config,
        args.state,
        policy,
        journal_path=args.journal,
        lock_timeout_seconds=args.lock_timeout_seconds,
        stale_lock_seconds=args.stale_lock_seconds,
    )
    print(json.dumps(result.to_dict(), ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
