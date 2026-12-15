"""Core data models for Car Diag Studio."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """Inspection finding severity."""

    PASS = "PASS"
    WARNING = "WARNING"
    RED_FLAG = "RED_FLAG"


class DtcStatus(str, Enum):
    """Standard OBD-II / UDS fault code persistence category."""

    CONFIRMED = "confirmed"
    PENDING = "pending"
    PERMANENT = "permanent"


@dataclass(frozen=True)
class DtcCode:
    """Diagnostic Trouble Code reported by an ECU."""

    code: str
    status: DtcStatus
    ecu_id: str = "0x7E0"
    ecu_name: str = "Engine / ECM"
    description: str = ""


@dataclass(frozen=True)
class ReadinessStatus:
    """OBD-II emissions readiness monitor summary (Mode 01 PID 0x01)."""

    mil_on: bool
    dtc_count: int
    supported_monitors: int
    incomplete_monitors: int
    incomplete_names: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TelemetrySample:
    """Single time-stamped snapshot of live vehicle telemetry."""

    timestamp: float
    speed_kmh: float
    rpm: float
    coolant_temp_c: float
    inverter_temp_c: float | None
    battery_12v_v: float
    hv_soc_pct: float | None
    short_fuel_trim_pct: float
    long_fuel_trim_pct: float
    steering_angle_deg: float
    yaw_rate_dps: float
    wheel_speeds_kmh: tuple[float, float, float, float]  # FL, FR, RL, RR
    misfire_count: int = 0


@dataclass(frozen=True)
class EcuNode:
    """Reachable or expected ECU on the diagnostic bus."""

    tx_id: str
    rx_id: str
    name: str
    expected: bool
    responded: bool
    dtc_count: int = 0
    vin: str | None = None
    notes: str = ""


@dataclass(frozen=True)
class Finding:
    """Single rule evaluation in a pre-purchase or health report."""

    category: str
    title: str
    severity: Severity
    detail: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CanFrame:
    """Raw CAN bus frame used by the Reverse-Engineering Lab."""

    timestamp: float
    arbitration_id: int
    data: bytes

    def to_dict(self) -> dict[str, Any]:
        """Serialize CAN frame for JSON API responses."""
        return {
            "timestamp": round(self.timestamp, 4),
            "arbitration_id": f"0x{self.arbitration_id:03X}",
            "dlc": len(self.data),
            "data_hex": self.data.hex(" ").upper(),
            "bytes": list(self.data),
        }


@dataclass(frozen=True)
class SignalDiffResult:
    """Ranked CAN ID byte-change summary from an Action-Diff experiment."""

    arbitration_id: str
    changed_bytes: list[int]
    baseline_hex: str
    action_hex: str
    change_score: float
    sample_count_before: int
    sample_count_after: int


@dataclass
class InspectionReport:
    """Complete vehicle inspection scorecard."""

    vehicle_label: str
    adapter_name: str
    vin_reported: str
    vin_expected: str | None
    overall_status: Severity
    distance_since_cleared_km: int
    warmups_since_cleared: int
    readiness: ReadinessStatus
    dtcs: list[DtcCode]
    ecus: list[EcuNode]
    findings: list[Finding]
    latest_telemetry: TelemetrySample

    def to_dict(self) -> dict[str, Any]:
        """Convert nested dataclasses/enums into JSON-serializable dict."""
        return asdict(self)
