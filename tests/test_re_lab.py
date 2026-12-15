from pathlib import Path

import pytest

from car_diag.adapters.simulator import SimulatorAdapter
from car_diag.models import TelemetrySample
from car_diag.re_lab.dbc_loader import decode_with_json_profile
from car_diag.re_lab.did_prober import probe_dids_read_only
from car_diag.re_lab.diff_finder import analyze_action_diff, compute_byte_activity_heatmap
from car_diag.safety import SafetyViolationError


def test_action_diff_identifies_brake_and_steer_bytes():
    adapter = SimulatorAdapter("prius_healthy")
    adapter.connect()
    idle = adapter.read_can_frames(action="idle", count=10)
    brake = adapter.read_can_frames(action="brake_press", count=10)

    diffs = analyze_action_diff(idle, brake)
    assert len(diffs) == 1
    assert diffs[0].arbitration_id == "0x224"
    assert diffs[0].changed_bytes == [4]

    heatmap = compute_byte_activity_heatmap(idle + brake)
    assert heatmap["0x224"][4] == 2


def test_did_prober_parked_and_speed_interlock(monkeypatch):
    adapter = SimulatorAdapter("prius_healthy")
    adapter.connect()
    found = probe_dids_read_only(adapter, tx_id="0x7E2", did_candidates=[0xF190, 0x1001, 0x1002])
    assert [d.did for d in found] == ["0xF190", "0x1001", "0x1002"]

    # Simulate vehicle moving -> SafetyViolationError
    monkeypatch.setattr(
        adapter,
        "read_telemetry",
        lambda phase="idle": TelemetrySample(
            timestamp=0.0,
            speed_kmh=25.0,
            rpm=1500.0,
            coolant_temp_c=80.0,
            inverter_temp_c=50.0,
            battery_12v_v=14.0,
            hv_soc_pct=60.0,
            short_fuel_trim_pct=0.0,
            long_fuel_trim_pct=0.0,
            steering_angle_deg=0.0,
            yaw_rate_dps=0.0,
            wheel_speeds_kmh=(25.0, 25.0, 25.0, 25.0),
        ),
    )
    with pytest.raises(SafetyViolationError):
        probe_dids_read_only(adapter, tx_id="0x7E2", did_candidates=[0xF190])


def test_json_profile_decoder_parses_simulated_frames():
    adapter = SimulatorAdapter("prius_healthy")
    adapter.connect()
    frames = adapter.read_can_frames(action="brake_press", count=4)
    profile = Path(__file__).resolve().parent.parent / "profiles" / "toyota_prius_2023_example.json"
    decoded = decode_with_json_profile(frames, profile)
    assert decoded["BRAKE_PRESSURE_RAW"][0]["value"] == 145.0
