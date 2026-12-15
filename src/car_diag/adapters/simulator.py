"""Built-in 2023 Prius XLE & Generic Vehicle Simulator for offline MacBook testing."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from car_diag.adapters.base import VehicleAdapter
from car_diag.models import CanFrame, DtcCode, DtcStatus, EcuNode, ReadinessStatus, TelemetrySample
from car_diag.safety import SafetyGuard


@dataclass(frozen=True)
class ScenarioSpec:
    """Definition of a simulated vehicle state."""

    key: str
    title: str
    vehicle_label: str
    vin: str
    distance_since_cleared_km: int
    warmups_since_cleared: int
    readiness: ReadinessStatus
    dtcs: tuple[DtcCode, ...]
    ecus: tuple[EcuNode, ...]
    base_12v: float
    steering_bias_deg: float
    rl_wheel_offset_kmh: float
    inverter_temp_peak_c: float
    long_fuel_trim_pct: float
    misfire_rate: int


SCENARIOS: dict[str, ScenarioSpec] = {
    "prius_healthy": ScenarioSpec(
        key="prius_healthy",
        title="2023 Prius XLE — Healthy Baseline",
        vehicle_label="2023 Toyota Prius XLE (Simulated Healthy)",
        vin="JTDACAAU4P3001234",
        distance_since_cleared_km=8420,
        warmups_since_cleared=215,
        readiness=ReadinessStatus(
            mil_on=False,
            dtc_count=0,
            supported_monitors=7,
            incomplete_monitors=0,
            incomplete_names=[],
        ),
        dtcs=(),
        ecus=(
            EcuNode("0x7E0", "0x7E8", "Engine / ECM", True, True, 0, "JTDACAAU4P3001234"),
            EcuNode("0x7E2", "0x7EA", "Hybrid / Power Management", True, True, 0, "JTDACAAU4P3001234"),
            EcuNode("0x7B0", "0x7B8", "ABS / VSC / Skid Control", True, True),
            EcuNode("0x7A1", "0x7A9", "Electric Power Steering (EPS)", True, True),
            EcuNode("0x780", "0x788", "SRS Airbag Control", True, True),
            EcuNode("0x7C0", "0x7C8", "Combination Meter", True, True),
            EcuNode("0x750", "0x758", "Body / BSM Gateway", True, True),
        ),
        base_12v=14.1,
        steering_bias_deg=0.4,
        rl_wheel_offset_kmh=0.0,
        inverter_temp_peak_c=54.0,
        long_fuel_trim_pct=1.6,
        misfire_rate=0,
    ),
    "prius_cleared_scam": ScenarioSpec(
        key="prius_cleared_scam",
        title="2023 Prius XLE — Seller Wiped Codes Scam",
        vehicle_label="2023 Toyota Prius XLE (Simulated Cleared-Code Scam)",
        vin="JTDACAAU4P3009999",
        distance_since_cleared_km=11,
        warmups_since_cleared=1,
        readiness=ReadinessStatus(
            mil_on=False,
            dtc_count=0,
            supported_monitors=7,
            incomplete_monitors=3,
            incomplete_names=["Catalyst", "EVAP System", "Oxygen Sensor"],
        ),
        dtcs=(
            DtcCode(
                code="P0420",
                status=DtcStatus.PERMANENT,
                ecu_id="0x7E0",
                ecu_name="Engine / ECM",
                description="Catalyst System Efficiency Below Threshold (Permanent)",
            ),
            DtcCode(
                code="P0171",
                status=DtcStatus.PENDING,
                ecu_id="0x7E0",
                ecu_name="Engine / ECM",
                description="System Too Lean (Pending during drive)",
            ),
        ),
        ecus=(
            EcuNode("0x7E0", "0x7E8", "Engine / ECM", True, True, 2, "JTDACAAU4P3009999"),
            EcuNode("0x7E2", "0x7EA", "Hybrid / Power Management", True, True, 0, "JTDACAAU4P3009999"),
            EcuNode("0x7B0", "0x7B8", "ABS / VSC / Skid Control", True, True, 0),
            EcuNode("0x7A1", "0x7A9", "Electric Power Steering (EPS)", True, True, 0),
            EcuNode("0x780", "0x788", "SRS Airbag Control", True, True, 0),
            EcuNode("0x7C0", "0x7C8", "Combination Meter", True, True, 0),
            EcuNode("0x750", "0x758", "Body / BSM Gateway", True, True, 0),
        ),
        base_12v=13.9,
        steering_bias_deg=0.7,
        rl_wheel_offset_kmh=0.0,
        inverter_temp_peak_c=58.0,
        long_fuel_trim_pct=14.8,
        misfire_rate=2,
    ),
    "prius_crash_rear_left": ScenarioSpec(
        key="prius_crash_rear_left",
        title="2023 Prius XLE — Rear-Left Crash Clues",
        vehicle_label="2023 Toyota Prius XLE (Simulated Rear-Left Repair Issues)",
        vin="JTDACAAU4P3004455",
        distance_since_cleared_km=420,
        warmups_since_cleared=14,
        readiness=ReadinessStatus(
            mil_on=False,
            dtc_count=0,
            supported_monitors=7,
            incomplete_monitors=0,
            incomplete_names=[],
        ),
        dtcs=(
            DtcCode(
                code="C0215",
                status=DtcStatus.PENDING,
                ecu_id="0x7B0",
                ecu_name="ABS / VSC / Skid Control",
                description="Rear Left Wheel Speed Sensor Signal Anomaly",
            ),
        ),
        ecus=(
            EcuNode("0x7E0", "0x7E8", "Engine / ECM", True, True, 0, "JTDACAAU4P3004455"),
            EcuNode("0x7E2", "0x7EA", "Hybrid / Power Management", True, True, 0, "JTDACAAU4P3004455"),
            EcuNode("0x7B0", "0x7B8", "ABS / VSC / Skid Control", True, True, 1),
            EcuNode("0x7A1", "0x7A9", "Electric Power Steering (EPS)", True, True, 0),
            EcuNode("0x780", "0x788", "SRS Airbag Control", True, True, 0),
            EcuNode("0x7C0", "0x7C8", "Combination Meter", True, True, 0, "JTDACAAU4P3001111", "Cluster VIN mismatch"),
            EcuNode("0x750", "0x758", "Body / BSM Gateway", True, False, 0, None, "No response on diagnostic bus"),
        ),
        base_12v=13.8,
        steering_bias_deg=4.9,
        rl_wheel_offset_kmh=-2.4,
        inverter_temp_peak_c=55.0,
        long_fuel_trim_pct=2.2,
        misfire_rate=0,
    ),
    "prius_inverter_thermal": ScenarioSpec(
        key="prius_inverter_thermal",
        title="2023 Prius XLE — Inverter Cooling & 12V Issue",
        vehicle_label="2023 Toyota Prius XLE (Simulated Hybrid Cooling & 12V Fault)",
        vin="JTDACAAU4P3007788",
        distance_since_cleared_km=1650,
        warmups_since_cleared=48,
        readiness=ReadinessStatus(
            mil_on=False,
            dtc_count=0,
            supported_monitors=7,
            incomplete_monitors=0,
            incomplete_names=[],
        ),
        dtcs=(
            DtcCode(
                code="P0A93",
                status=DtcStatus.PENDING,
                ecu_id="0x7E2",
                ecu_name="Hybrid / Power Management",
                description="Inverter Cooling System Performance",
            ),
        ),
        ecus=(
            EcuNode("0x7E0", "0x7E8", "Engine / ECM", True, True, 0, "JTDACAAU4P3007788"),
            EcuNode("0x7E2", "0x7EA", "Hybrid / Power Management", True, True, 1, "JTDACAAU4P3007788"),
            EcuNode("0x7B0", "0x7B8", "ABS / VSC / Skid Control", True, True, 0),
            EcuNode("0x7A1", "0x7A9", "Electric Power Steering (EPS)", True, True, 0),
            EcuNode("0x780", "0x788", "SRS Airbag Control", True, True, 0),
            EcuNode("0x7C0", "0x7C8", "Combination Meter", True, True, 0),
            EcuNode("0x750", "0x758", "Body / BSM Gateway", True, True, 0),
        ),
        base_12v=12.3,
        steering_bias_deg=0.5,
        rl_wheel_offset_kmh=0.0,
        inverter_temp_peak_c=96.0,
        long_fuel_trim_pct=3.1,
        misfire_rate=0,
    ),
}


class SimulatorAdapter(VehicleAdapter):
    """Safe offline vehicle simulator supporting pre-purchase, drive, and RE modes."""

    def __init__(self, scenario_key: str = "prius_healthy") -> None:
        if scenario_key not in SCENARIOS:
            raise ValueError(f"Unknown simulator scenario: {scenario_key}")
        self.scenario_key = scenario_key
        self.name = f"Simulator ({SCENARIOS[scenario_key].title})"
        self._connected = False
        self._tick = 0
        self._guard = SafetyGuard()

    def set_scenario(self, scenario_key: str) -> None:
        """Switch active simulator scenario."""
        if scenario_key not in SCENARIOS:
            raise ValueError(f"Unknown simulator scenario: {scenario_key}")
        self.scenario_key = scenario_key
        self.name = f"Simulator ({SCENARIOS[scenario_key].title})"
        self._tick = 0

    @property
    def scenario(self) -> ScenarioSpec:
        return SCENARIOS[self.scenario_key]

    def connect(self) -> None:
        self._connected = True

    def disconnect(self) -> None:
        self._connected = False

    def get_vehicle_label(self) -> str:
        return self.scenario.vehicle_label

    def read_vin(self) -> str:
        return self.scenario.vin

    def read_readiness(self) -> ReadinessStatus:
        return self.scenario.readiness

    def read_cleared_stats(self) -> tuple[int, int]:
        s = self.scenario
        return s.distance_since_cleared_km, s.warmups_since_cleared

    def read_dtcs(self) -> list[DtcCode]:
        return list(self.scenario.dtcs)

    def scan_ecus(self) -> list[EcuNode]:
        return list(self.scenario.ecus)

    def read_telemetry(self, phase: str = "idle") -> TelemetrySample:
        """Generate realistic phase-specific telemetry."""
        self._tick += 1
        s = self.scenario
        now = time.time()
        wobble = math.sin(self._tick * 0.7) * 0.3

        if phase == "cruise":
            speed = 65.0 + wobble
            rpm = 1450.0
            coolant = 86.0
            inv_temp = min(s.inverter_temp_peak_c, 62.0 if s.inverter_temp_peak_c < 70 else 78.0)
            steer = s.steering_bias_deg + wobble * 0.2
            yaw = 0.1
            v_12v = s.base_12v
            soc = 58.0
            misfires = s.misfire_rate
        elif phase == "load_regen":
            speed = 82.0 + wobble
            rpm = 3400.0
            coolant = 91.0
            inv_temp = s.inverter_temp_peak_c
            steer = s.steering_bias_deg
            yaw = 0.2
            v_12v = s.base_12v - (0.3 if s.base_12v < 13.0 else 0.0)
            soc = 52.0
            misfires = s.misfire_rate * 2
        else:  # idle / parked
            speed = 0.0
            rpm = 0.0  # Hybrid engine off at idle Ready mode
            coolant = 78.0
            inv_temp = 44.0 if s.inverter_temp_peak_c < 70 else 66.0
            steer = 0.2
            yaw = 0.0
            v_12v = s.base_12v - (0.6 if s.base_12v < 13.0 else 0.0)
            soc = 61.0
            misfires = 0

        rl_speed = max(0.0, speed + (s.rl_wheel_offset_kmh if speed > 5.0 else 0.0))
        wheels = (speed, speed, rl_speed, speed)

        return TelemetrySample(
            timestamp=now,
            speed_kmh=round(speed, 2),
            rpm=round(rpm, 1),
            coolant_temp_c=round(coolant, 1),
            inverter_temp_c=round(inv_temp, 1),
            battery_12v_v=round(v_12v, 2),
            hv_soc_pct=round(soc, 1),
            short_fuel_trim_pct=round(2.1 + wobble, 2),
            long_fuel_trim_pct=round(s.long_fuel_trim_pct, 2),
            steering_angle_deg=round(steer, 2),
            yaw_rate_dps=round(yaw, 2),
            wheel_speeds_kmh=tuple(round(w, 2) for w in wheels),  # type: ignore[arg-type]
            misfire_count=misfires,
        )

    def read_can_frames(self, action: str = "idle", count: int = 24) -> list[CanFrame]:
        """Generate simulated CAN traffic where actions cleanly perturb specific IDs/bytes."""
        base_ts = time.time()
        frames: list[CanFrame] = []

        # Simulated (test-fixture) CAN IDs for Action-Diff learning
        steer_raw = 2048
        brake_pressure = 0
        ev_flag = 0x00
        accel_pedal = 0

        if action == "steer_left":
            steer_raw = 2680
        elif action == "brake_press":
            brake_pressure = 145
        elif action == "ev_mode_toggle":
            ev_flag = 0x40
        elif action == "accel":
            accel_pedal = 180

        for idx in range(count):
            t = base_ts + idx * 0.01
            # 0x025: Simulated Steering Angle (bytes 0-1)
            frames.append(
                CanFrame(
                    timestamp=t,
                    arbitration_id=0x025,
                    data=bytes([(steer_raw >> 8) & 0xFF, steer_raw & 0xFF, 0x00, 0x10, 0x00, 0x00, 0x00, idx & 0x0F]),
                )
            )
            # 0x224: Simulated Brake Pressure (byte 4)
            frames.append(
                CanFrame(
                    timestamp=t + 0.002,
                    arbitration_id=0x224,
                    data=bytes([0x01, 0x00, 0x00, 0x00, brake_pressure, 0x00, 0x20, 0x00]),
                )
            )
            # 0x399: Simulated Hybrid Mode / EV Flag (byte 2) & Accel Pedal (byte 5)
            frames.append(
                CanFrame(
                    timestamp=t + 0.004,
                    arbitration_id=0x399,
                    data=bytes([0x80, 0x12, ev_flag, 0x00, 0x00, accel_pedal, 0x3C, 0x00]),
                )
            )
        return frames

    def read_uds_did(self, tx_id: str, did: int) -> bytes | None:
        """Simulate read-only UDS Service 0x22 DID responses."""
        self._guard.assert_uds_service_allowed(0x22)
        s = self.scenario

        if did == 0xF190:  # Standard VIN DID
            return s.vin.encode("ascii")
        if did == 0xF187:  # Standard Spare Part Number DID
            return b"89661-47000-SIM"
        if tx_id == "0x7E2":  # Simulated Hybrid ECU DIDs
            sim_hybrid_dids: dict[int, bytes] = {
                0x1001: int(s.inverter_temp_peak_c * 10).to_bytes(2, "big"),
                0x1002: int(s.base_12v * 100).to_bytes(2, "big"),
                0x1003: bytes([61, 0x00, 0x0F, 0xA0]),  # Simulated HV SOC & pack status
            }
            return sim_hybrid_dids.get(did)
        if tx_id == "0x7E0" and did == 0x0100:
            return bytes([0x00, 0x4E, 0x1F, 0x00])
        return None
