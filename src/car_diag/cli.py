"""Command-line interface for Car Diag Studio."""

from __future__ import annotations

import argparse
import json
import sys

from car_diag.adapters.simulator import SCENARIOS, SimulatorAdapter
from car_diag.diagnostics.pre_purchase import run_pre_purchase_inspection
from car_diag.diagnostics.test_drive import run_guided_test_drive
from car_diag.re_lab.diff_finder import analyze_action_diff


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="car-diag", description="Car Diag Studio CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    serve_cmd = sub.add_parser("serve", help="Start the local Web Dashboard")
    serve_cmd.add_argument("--host", default="127.0.0.1")
    serve_cmd.add_argument("--port", type=int, default=8000)

    scan_cmd = sub.add_parser("scan", help="Run a Pre-Purchase Inspection")
    scan_cmd.add_argument("--scenario", default="prius_healthy", choices=list(SCENARIOS.keys()))
    scan_cmd.add_argument("--expected-vin", default=None)
    scan_cmd.add_argument("--json", action="store_true", help="Output raw JSON report")

    drive_cmd = sub.add_parser("drive", help="Run a Guided Test-Drive Stress Analysis")
    drive_cmd.add_argument("--scenario", default="prius_healthy", choices=list(SCENARIOS.keys()))

    diff_cmd = sub.add_parser("diff", help="Run CAN Action-Diff Reverse-Engineering demo")
    diff_cmd.add_argument("--action", default="brake_press", choices=["steer_left", "brake_press", "ev_mode_toggle", "accel"])
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "serve":
        import uvicorn  # type: ignore[import-not-found]

        uvicorn.run("car_diag.api.app:app", host=args.host, port=args.port, reload=False)
        return 0

    if args.command == "scan":
        adapter = SimulatorAdapter(args.scenario)
        adapter.connect()
        report = run_pre_purchase_inspection(adapter, expected_vin=args.expected_vin)
        if args.json:
            print(json.dumps(report.to_dict(), indent=2))
        else:
            print(f"=== {report.vehicle_label} ===")
            print(f"Overall Status : {report.overall_status.value}")
            print(f"VIN            : {report.vin_reported}")
            print(f"Since Clear    : {report.distance_since_cleared_km} km / {report.warmups_since_cleared} warm-ups")
            for f in report.findings:
                print(f"  [{f.severity.value:8}] {f.category}: {f.title} -- {f.detail}")
        return 0

    if args.command == "drive":
        adapter = SimulatorAdapter(args.scenario)
        adapter.connect()
        summary = run_guided_test_drive(adapter)
        print(f"=== Guided Test Drive ({args.scenario}): {summary.overall_status.value} ===")
        for f in summary.findings:
            print(f"  [{f.severity.value:8}] {f.category}: {f.title} -- {f.detail}")
        return 0

    if args.command == "diff":
        adapter = SimulatorAdapter("prius_healthy")
        adapter.connect()
        before = adapter.read_can_frames(action="idle", count=16)
        after = adapter.read_can_frames(action=args.action, count=16)
        diffs = analyze_action_diff(before, after)
        print(f"=== CAN Action-Diff for '{args.action}' ===")
        for d in diffs:
            print(f"  {d.arbitration_id} | bytes={d.changed_bytes} | {d.baseline_hex} -> {d.action_hex}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
