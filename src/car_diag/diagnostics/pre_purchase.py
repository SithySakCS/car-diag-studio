"""Pre-purchase anti-scam and multi-ECU vehicle health inspector."""

from __future__ import annotations

from car_diag.adapters.base import VehicleAdapter
from car_diag.models import DtcStatus, Finding, InspectionReport, Severity


def _worst_severity(findings: list[Finding]) -> Severity:
    if any(f.severity == Severity.RED_FLAG for f in findings):
        return Severity.RED_FLAG
    if any(f.severity == Severity.WARNING for f in findings):
        return Severity.WARNING
    return Severity.PASS


def run_pre_purchase_inspection(
    adapter: VehicleAdapter,
    expected_vin: str | None = None,
) -> InspectionReport:
    """Run read-only pre-purchase checks and score fraud, fault, and electrical clues."""
    vin = adapter.read_vin()
    readiness = adapter.read_readiness()
    dist_cleared_km, warmups = adapter.read_cleared_stats()
    dtcs = adapter.read_dtcs()
    ecus = adapter.scan_ecus()
    telemetry = adapter.read_telemetry(phase="idle")

    findings: list[Finding] = []

    # 1. Fault codes (Confirmed, Pending, Permanent)
    permanent = [d for d in dtcs if d.status == DtcStatus.PERMANENT]
    confirmed = [d for d in dtcs if d.status == DtcStatus.CONFIRMED]
    pending = [d for d in dtcs if d.status == DtcStatus.PENDING]

    if permanent or confirmed:
        codes = [d.code for d in permanent + confirmed]
        findings.append(
            Finding(
                category="Fault Codes",
                title="Active or Permanent DTCs detected",
                severity=Severity.RED_FLAG,
                detail=f"Found {', '.join(codes)}. Permanent DTCs cannot be erased with a basic scanner until fixed.",
                evidence={"codes": codes},
            )
        )
    elif pending:
        codes = [d.code for d in pending]
        findings.append(
            Finding(
                category="Fault Codes",
                title="Pending DTCs detected",
                severity=Severity.WARNING,
                detail=f"Found pending code(s): {', '.join(codes)} (fault occurring before Check Engine light illuminated).",
                evidence={"codes": codes},
            )
        )
    else:
        findings.append(
            Finding(
                category="Fault Codes",
                title="No stored, pending, or permanent DTCs",
                severity=Severity.PASS,
                detail="All queried fault code memories returned clean.",
            )
        )

    # 2. Anti-Scam cleared-code detection
    if dist_cleared_km < 80 or warmups < 5:
        sev = Severity.RED_FLAG if readiness.incomplete_monitors > 0 else Severity.WARNING
        findings.append(
            Finding(
                category="Code-Wiping Check",
                title="Codes were cleared very recently",
                severity=sev,
                detail=(
                    f"Only {dist_cleared_km} km and {warmups} warm-up cycle(s) since DTCs/12V were cleared; "
                    f"{readiness.incomplete_monitors} readiness monitor(s) incomplete ({', '.join(readiness.incomplete_names) or 'none'})."
                ),
                evidence={
                    "distance_since_cleared_km": dist_cleared_km,
                    "warmups_since_cleared": warmups,
                    "incomplete_monitors": readiness.incomplete_names,
                },
            )
        )
    elif readiness.incomplete_monitors > 1:
        findings.append(
            Finding(
                category="Code-Wiping Check",
                title="Incomplete emissions readiness monitors",
                severity=Severity.WARNING,
                detail=f"Incomplete monitors: {', '.join(readiness.incomplete_names)}.",
                evidence={"incomplete_monitors": readiness.incomplete_names},
            )
        )
    else:
        findings.append(
            Finding(
                category="Code-Wiping Check",
                title="No recent code-clear tampering detected",
                severity=Severity.PASS,
                detail=f"{dist_cleared_km} km and {warmups} warm-ups since last clear; readiness healthy.",
            )
        )

    # 3. VIN Consistency & Swapped ECU Forensics
    ecu_vins = {e.name: e.vin for e in ecus if e.vin}
    unique_vins = set(ecu_vins.values())
    vin_mismatch = len(unique_vins) > 1 or (expected_vin is not None and expected_vin.strip().upper() != vin.upper())
    if vin_mismatch:
        findings.append(
            Finding(
                category="VIN Forensics",
                title="VIN mismatch detected across modules or sticker",
                severity=Severity.RED_FLAG,
                detail=f"Primary VIN={vin}; ECU VINs={ecu_vins}; Expected={expected_vin or 'Not provided'}.",
                evidence={"primary_vin": vin, "ecu_vins": ecu_vins, "expected_vin": expected_vin},
            )
        )
    else:
        findings.append(
            Finding(
                category="VIN Forensics",
                title="Electronic VIN matches across responding ECUs",
                severity=Severity.PASS,
                detail=f"Verified VIN {vin}.",
            )
        )

    # 4. ECU Topology / Silent Expected Modules
    silent_expected = [e.name for e in ecus if e.expected and not e.responded]
    if silent_expected:
        findings.append(
            Finding(
                category="ECU Topology",
                title="Expected vehicle module(s) did not respond",
                severity=Severity.WARNING,
                detail=f"Silent modules: {', '.join(silent_expected)}. Could be gateway-filtered or unplugged after collision.",
                evidence={"silent_modules": silent_expected},
            )
        )
    else:
        findings.append(
            Finding(
                category="ECU Topology",
                title="All expected diagnostic modules responded",
                severity=Severity.PASS,
                detail=f"{len(ecus)}/{len(ecus)} expected ECUs reachable.",
            )
        )

    # 5. 12V Battery / DC-DC Converter & Fuel Trim Quick Check
    if telemetry.battery_12v_v < 12.2:
        findings.append(
            Finding(
                category="Electrical / 12V",
                title="Low 12V system voltage",
                severity=Severity.RED_FLAG,
                detail=f"Measured {telemetry.battery_12v_v:.2f}V in Ready/Ignition mode (healthy Ready voltage is ~13.6-14.4V).",
            )
        )
    elif telemetry.battery_12v_v < 13.2:
        findings.append(
            Finding(
                category="Electrical / 12V",
                title="Borderline 12V / DC-DC charging voltage",
                severity=Severity.WARNING,
                detail=f"Measured {telemetry.battery_12v_v:.2f}V; confirm vehicle is in Ready mode and inspect 12V health.",
            )
        )
    else:
        findings.append(
            Finding(
                category="Electrical / 12V",
                title="12V / DC-DC charging voltage healthy",
                severity=Severity.PASS,
                detail=f"Measured {telemetry.battery_12v_v:.2f}V.",
            )
        )

    if abs(telemetry.long_fuel_trim_pct) > 12.0:
        findings.append(
            Finding(
                category="Engine Fueling",
                title="Abnormal Long-Term Fuel Trim",
                severity=Severity.WARNING,
                detail=f"LTFT is {telemetry.long_fuel_trim_pct:+.1f}% (normal is within +/-10%). Check for vacuum/intake leaks.",
            )
        )

    return InspectionReport(
        vehicle_label=adapter.get_vehicle_label(),
        adapter_name=adapter.name,
        vin_reported=vin,
        vin_expected=expected_vin,
        overall_status=_worst_severity(findings),
        distance_since_cleared_km=dist_cleared_km,
        warmups_since_cleared=warmups,
        readiness=readiness,
        dtcs=dtcs,
        ecus=ecus,
        findings=findings,
        latest_telemetry=telemetry,
    )
