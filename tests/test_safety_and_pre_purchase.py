import pytest

from car_diag.adapters.simulator import SimulatorAdapter
from car_diag.diagnostics.pre_purchase import run_pre_purchase_inspection
from car_diag.models import Severity
from car_diag.safety import SafetyGuard, SafetyViolationError


def test_safety_guard_blocks_writes_and_moving_probe():
    guard = SafetyGuard()
    guard.assert_uds_service_allowed(0x22)
    guard.assert_uds_service_allowed(0x19)
    for blocked in (0x04, 0x11, 0x14, 0x27, 0x2E, 0x31):
        with pytest.raises(SafetyViolationError):
            guard.assert_uds_service_allowed(blocked)

    guard.assert_parked_for_probing(0.0)
    with pytest.raises(SafetyViolationError):
        guard.assert_parked_for_probing(12.0)


def test_pre_purchase_healthy_prius():
    adapter = SimulatorAdapter("prius_healthy")
    adapter.connect()
    report = run_pre_purchase_inspection(adapter, expected_vin="JTDACAAU4P3001234")
    assert report.overall_status == Severity.PASS
    assert report.dtcs == []


def test_pre_purchase_detects_cleared_code_scam():
    adapter = SimulatorAdapter("prius_cleared_scam")
    adapter.connect()
    report = run_pre_purchase_inspection(adapter)
    assert report.overall_status == Severity.RED_FLAG
    assert any(f.category == "Code-Wiping Check" and f.severity == Severity.RED_FLAG for f in report.findings)
    assert any(d.code == "P0420" for d in report.dtcs)


def test_pre_purchase_detects_crash_vin_mismatch_and_silent_ecu():
    adapter = SimulatorAdapter("prius_crash_rear_left")
    adapter.connect()
    report = run_pre_purchase_inspection(adapter)
    assert report.overall_status == Severity.RED_FLAG
    assert any(f.category == "VIN Forensics" and f.severity == Severity.RED_FLAG for f in report.findings)
    assert any(f.category == "ECU Topology" and f.severity == Severity.WARNING for f in report.findings)
