from pathlib import Path

from car_diag.adapters.simulator import SimulatorAdapter
from car_diag.diagnostics.baseline import BaselineStore
from car_diag.diagnostics.pre_purchase import run_pre_purchase_inspection
from car_diag.diagnostics.test_drive import run_guided_test_drive
from car_diag.models import Severity


def test_guided_test_drive_catches_alignment_and_wheel_mismatch():
    adapter = SimulatorAdapter("prius_crash_rear_left")
    adapter.connect()
    summary = run_guided_test_drive(adapter, samples_per_phase=3)
    assert summary.overall_status == Severity.RED_FLAG
    assert any(f.category == "Alignment Clue" and f.severity == Severity.WARNING for f in summary.findings)
    assert any(f.category == "Wheel / Hub Health" and f.severity == Severity.RED_FLAG for f in summary.findings)


def test_guided_test_drive_catches_inverter_thermal_spike():
    adapter = SimulatorAdapter("prius_inverter_thermal")
    adapter.connect()
    summary = run_guided_test_drive(adapter, samples_per_phase=3)
    assert summary.overall_status == Severity.RED_FLAG
    assert any(f.category == "Thermal / Hybrid Cooling" and f.severity == Severity.RED_FLAG for f in summary.findings)


def test_baseline_store_detects_long_term_drift(tmp_path: Path):
    db_file = tmp_path / "diag.db"
    store = BaselineStore(db_path=db_file)

    healthy = SimulatorAdapter("prius_healthy")
    healthy.connect()
    baseline_report = run_pre_purchase_inspection(healthy)
    store.save_inspection(baseline_report, mark_as_baseline=True)

    # Simulate same VIN later developing 12V drop + LTFT drift
    degraded = SimulatorAdapter("prius_inverter_thermal")
    degraded.connect()
    current_report = run_pre_purchase_inspection(degraded)
    current_report.vin_reported = baseline_report.vin_reported

    cmp = store.compare_with_baseline(current_report)
    assert cmp["has_baseline"] is True
    assert any("12V voltage dropped" in a for a in cmp["alerts"])
    assert len(store.list_history(vin=baseline_report.vin_reported)) == 1
