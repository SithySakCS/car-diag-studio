"""Guided 4-stage test-drive stress analyzer."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from car_diag.adapters.base import VehicleAdapter
from car_diag.models import Finding, Severity, TelemetrySample


@dataclass
class TestDriveSummary:
    """Result of the guided test-drive stress protocol."""

    overall_status: Severity
    samples: list[TelemetrySample]
    findings: list[Finding]
    new_post_drive_dtcs: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def run_guided_test_drive(adapter: VehicleAdapter, samples_per_phase: int = 4) -> TestDriveSummary:
    """Execute Idle -> Straight Cruise -> Load/Regen -> Post-Drive Rescan analysis."""
    pre_codes = {(d.code, d.status.value) for d in adapter.read_dtcs()}
    samples: list[TelemetrySample] = []

    for phase in ("idle", "cruise", "load_regen"):
        for _ in range(samples_per_phase):
            samples.append(adapter.read_telemetry(phase=phase))

    post_dtcs = adapter.read_dtcs()
    post_codes = {(d.code, d.status.value) for d in post_dtcs}
    new_codes = sorted(code for code, _ in (post_codes - pre_codes))

    findings: list[Finding] = []

    # 1. Straight-line cruise Steering Angle vs. Yaw Rate (alignment clue)
    straight_samples = [s for s in samples if s.speed_kmh >= 30.0 and abs(s.yaw_rate_dps) <= 1.0]
    if straight_samples:
        avg_steer = sum(abs(s.steering_angle_deg) for s in straight_samples) / len(straight_samples)
        if avg_steer > 3.0:
            findings.append(
                Finding(
                    category="Alignment Clue",
                    title="Steering angle offset while driving straight",
                    severity=Severity.WARNING,
                    detail=f"Average steering angle is {avg_steer:.1f} deg when yaw rate <= 1.0 deg/s. Inspect wheel alignment & SAS zero-point.",
                )
            )
        else:
            findings.append(
                Finding(
                    category="Alignment Clue",
                    title="Steering angle centered during straight cruise",
                    severity=Severity.PASS,
                    detail=f"Average straight-line steering offset {avg_steer:.2f} deg.",
                )
            )

    # 2. 4-Wheel Speed Delta check (catches bad wheel sensor, hub, or mismatched tire)
    moving_samples = [s for s in samples if s.speed_kmh >= 20.0]
    if moving_samples:
        max_wheel_spread = max(max(s.wheel_speeds_kmh) - min(s.wheel_speeds_kmh) for s in moving_samples)
        if max_wheel_spread > 1.5:
            findings.append(
                Finding(
                    category="Wheel / Hub Health",
                    title="4-wheel speed mismatch detected while moving",
                    severity=Severity.RED_FLAG,
                    detail=f"Max wheel speed spread reached {max_wheel_spread:.2f} km/h. Inspect wheel speed sensors, rear hub, and tire sizes.",
                )
            )
        else:
            findings.append(
                Finding(
                    category="Wheel / Hub Health",
                    title="All 4 wheel speeds matched cleanly",
                    severity=Severity.PASS,
                    detail=f"Max wheel speed spread {max_wheel_spread:.2f} km/h.",
                )
            )

    # 3. Hybrid Inverter & Engine Thermal Stability
    inv_temps = [s.inverter_temp_c for s in samples if s.inverter_temp_c is not None]
    peak_coolant = max(s.coolant_temp_c for s in samples)
    peak_inv = max(inv_temps) if inv_temps else None
    if (peak_inv is not None and peak_inv > 85.0) or peak_coolant > 105.0:
        findings.append(
            Finding(
                category="Thermal / Hybrid Cooling",
                title="Elevated temperature under load",
                severity=Severity.RED_FLAG,
                detail=f"Peak coolant={peak_coolant:.1f} C, peak inverter={peak_inv if peak_inv is not None else 'N/A'} C. Inspect inverter coolant pump & lines.",
            )
        )
    else:
        findings.append(
            Finding(
                category="Thermal / Hybrid Cooling",
                title="Engine and inverter temperatures stayed normal",
                severity=Severity.PASS,
                detail=f"Peak coolant={peak_coolant:.1f} C, peak inverter={peak_inv if peak_inv is not None else 'N/A'} C.",
            )
        )

    # 4. Fuel Trim & Misfire check
    max_ltft = max(abs(s.long_fuel_trim_pct) for s in samples)
    total_misfires = sum(s.misfire_count for s in samples)
    if total_misfires > 0 or max_ltft > 12.0:
        findings.append(
            Finding(
                category="Drivetrain / Combustion",
                title="Misfires or high fuel trim during load test",
                severity=Severity.WARNING,
                detail=f"Observed {total_misfires} misfire count(s) and max |LTFT|={max_ltft:.1f}%.",
            )
        )

    # 5. Post-drive Pending code check
    if new_codes:
        findings.append(
            Finding(
                category="Post-Drive Rescan",
                title="New DTC(s) triggered during test drive",
                severity=Severity.RED_FLAG,
                detail=f"Newly triggered code(s): {', '.join(new_codes)}.",
            )
        )

    overall = Severity.PASS
    if any(f.severity == Severity.RED_FLAG for f in findings):
        overall = Severity.RED_FLAG
    elif any(f.severity == Severity.WARNING for f in findings):
        overall = Severity.WARNING

    return TestDriveSummary(
        overall_status=overall,
        samples=samples,
        findings=findings,
        new_post_drive_dtcs=new_codes,
    )
