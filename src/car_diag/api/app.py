"""FastAPI application exposing diagnostics, test-drive, baseline, and RE endpoints."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse

from car_diag.adapters.simulator import SCENARIOS, SimulatorAdapter
from car_diag.diagnostics.baseline import BaselineStore
from car_diag.diagnostics.pre_purchase import run_pre_purchase_inspection
from car_diag.diagnostics.test_drive import run_guided_test_drive
from car_diag.re_lab.did_prober import probe_dids_read_only
from car_diag.re_lab.diff_finder import analyze_action_diff, compute_byte_activity_heatmap
from car_diag.safety import SafetyGuard, SafetyViolationError

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

_KNOWN_SIM_SIGNAL_HINTS: dict[str, dict[str, str]] = {
    "0x025": {"name": "Steering Wheel Angle (Simulated)", "explain": "Bytes 0-1 track how far left/right the steering wheel is turned."},
    "0x224": {"name": "Brake Pedal Pressure (Simulated)", "explain": "Byte 4 rises from 0 as you press the brake pedal."},
    "0x399": {"name": "Hybrid EV Mode & Gas Pedal (Simulated)", "explain": "Byte 2 tracks EV Mode toggle; Byte 5 tracks accelerator pedal depth."},
}


def _describe_did_plain_english(tx_id: str, did_hex: str, raw_hex: str, ascii_preview: str) -> tuple[str, str]:
    """Translate known standard or simulated DIDs into beginner-friendly text."""
    raw_bytes = bytes.fromhex(raw_hex)
    if did_hex == "0xF190":
        return "Car VIN (Electronic ID)", f"Matches electronic VIN: {ascii_preview}"
    if did_hex == "0xF187":
        return "Computer Part Number", f"Hardware/ECU part ID: {ascii_preview}"
    if tx_id == "0x7E2" and did_hex == "0x1001" and len(raw_bytes) >= 2:
        temp_c = int.from_bytes(raw_bytes[:2], "big") / 10.0
        return "Hybrid Inverter Temperature (Sim)", f"{temp_c:.1f} °C"
    if tx_id == "0x7E2" and did_hex == "0x1002" and len(raw_bytes) >= 2:
        volts = int.from_bytes(raw_bytes[:2], "big") / 100.0
        return "12V Battery / Charging (Sim)", f"{volts:.2f} V"
    if tx_id == "0x7E2" and did_hex == "0x1003" and len(raw_bytes) >= 1:
        return "Hybrid Battery Charge Level (Sim)", f"{raw_bytes[0]}% State of Charge"
    if tx_id == "0x7E0" and did_hex == "0x0100":
        return "Engine Control Snapshot (Sim)", f"Raw sensor status ({raw_hex})"
    return "Undocumented Sensor Slot", f"Raw data: {raw_hex}"


def create_app(db_path: str | Path = "data/car_diag.db") -> FastAPI:
    """Create configured Car Diag Studio FastAPI instance."""
    app = FastAPI(title="Car Diag Studio", version="0.1.0")
    adapter = SimulatorAdapter("prius_healthy")
    adapter.connect()
    store = BaselineStore(db_path=db_path)
    guard = SafetyGuard()

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_path = WEB_DIR / "index.html"
        return HTMLResponse(html_path.read_text(encoding="utf-8"))

    @app.get("/api/scenarios")
    def list_scenarios() -> dict[str, Any]:
        return {
            "active": adapter.scenario_key,
            "scenarios": [{"key": s.key, "title": s.title} for s in SCENARIOS.values()],
        }

    @app.post("/api/scenarios/{scenario_key}")
    def select_scenario(scenario_key: str) -> dict[str, Any]:
        if scenario_key not in SCENARIOS:
            raise HTTPException(status_code=404, detail=f"Unknown scenario '{scenario_key}'")
        adapter.set_scenario(scenario_key)
        return {"active": adapter.scenario_key, "title": adapter.scenario.title}

    @app.get("/api/inspect")
    def inspect_vehicle(
        expected_vin: str | None = Query(default=None),
        save: bool = Query(default=False),
        mark_baseline: bool = Query(default=False),
    ) -> dict[str, Any]:
        report = run_pre_purchase_inspection(adapter, expected_vin=expected_vin)
        baseline_cmp = store.compare_with_baseline(report)
        saved_id = store.save_inspection(report, mark_as_baseline=mark_baseline) if (save or mark_baseline) else None
        payload = report.to_dict()
        payload["baseline_comparison"] = baseline_cmp
        payload["saved_id"] = saved_id
        return payload

    @app.get("/api/test-drive")
    def run_test_drive() -> dict[str, Any]:
        summary = run_guided_test_drive(adapter, samples_per_phase=4)
        return summary.to_dict()

    @app.get("/api/history")
    def history(vin: str | None = Query(default=None)) -> dict[str, Any]:
        return {"items": store.list_history(vin=vin)}

    @app.get("/api/re/action-diff")
    def action_diff(action: str = Query(default="brake_press")) -> dict[str, Any]:
        allowed_actions = {"steer_left", "brake_press", "ev_mode_toggle", "accel"}
        if action not in allowed_actions:
            raise HTTPException(status_code=400, detail=f"Unsupported action '{action}'.")
        before = adapter.read_can_frames(action="idle", count=16)
        after = adapter.read_can_frames(action=action, count=16)
        diffs = []
        for item in analyze_action_diff(before, after):
            d = asdict(item)
            hint = _KNOWN_SIM_SIGNAL_HINTS.get(item.arbitration_id, {})
            d["friendly_name"] = hint.get("name", f"Message {item.arbitration_id}")
            d["friendly_explain"] = hint.get("explain", "Byte value changed during your test action.")
            d["baseline_bytes"] = list(bytes.fromhex(item.baseline_hex))
            d["action_bytes"] = list(bytes.fromhex(item.action_hex))
            diffs.append(d)
        heatmap = compute_byte_activity_heatmap(before + after)
        return {"action": action, "diffs": diffs, "heatmap": heatmap}

    @app.get("/api/re/probe-dids")
    def probe_dids(
        tx_id: str = Query(default="0x7E2"),
        start_did: int = Query(default=0x1000),
        end_did: int = Query(default=0x1010),
        include_standard: bool = Query(default=True),
    ) -> dict[str, Any]:
        if end_did < start_did or (end_did - start_did) > 256:
            raise HTTPException(status_code=400, detail="DID range must be 0..256 identifiers per scan.")
        candidates = list(range(start_did, end_did + 1))
        if include_standard:
            candidates = [0xF187, 0xF190] + candidates
        try:
            found = probe_dids_read_only(adapter, tx_id=tx_id, did_candidates=candidates, guard=guard)
        except SafetyViolationError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        discovered = []
        for item in found:
            d = item.to_dict()
            label, value_text = _describe_did_plain_english(tx_id, item.did, item.raw_hex, item.ascii_preview)
            d["friendly_label"] = label
            d["friendly_value"] = value_text
            discovered.append(d)
        return {"tx_id": tx_id, "scanned_count": len(candidates), "discovered": discovered}

    return app


app = create_app()
