"""Safe read-only ELM327 / OBDLink EX USB-serial adapter."""

from __future__ import annotations

import time
from typing import Any

from car_diag.adapters.base import VehicleAdapter
from car_diag.diagnostics.obd_parser import (
    parse_dtc_response,
    parse_pid_01_readiness,
    parse_pid_numeric,
    parse_vin_response,
)
from car_diag.models import CanFrame, DtcCode, DtcStatus, EcuNode, ReadinessStatus, TelemetrySample
from car_diag.safety import SafetyGuard


class ObdSerialAdapter(VehicleAdapter):
    """Read-only OBD-II / STN adapter using pyserial (designed for OBDLink EX on macOS)."""

    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 1.5) -> None:
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.name = f"OBDLink/ELM327 ({port})"
        self._serial: Any = None
        self._guard = SafetyGuard()

    def connect(self) -> None:
        try:
            import serial  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("pyserial is required for ObdSerialAdapter. Install with `pip install .[hardware]`.") from exc

        self._serial = serial.Serial(self.port, baudrate=self.baudrate, timeout=self.timeout)
        for cmd in ("AT Z", "AT E0", "AT L0", "AT S0", "AT H1", "AT SP 0"):
            self._send_raw(cmd)

    def disconnect(self) -> None:
        if self._serial is not None:
            self._serial.close()
            self._serial = None

    def _send_raw(self, command: str) -> str:
        if self._serial is None:
            raise RuntimeError("Adapter is not connected.")
        # Strictly block any write/clear OBD commands (e.g., Mode 04)
        clean = command.strip().upper()
        if clean.startswith("04") or clean.startswith("14") or clean.startswith("2E") or clean.startswith("11"):
            raise RuntimeError(f"Blocked non-read-only command: {clean}")

        self._serial.reset_input_buffer()
        self._serial.write((clean + "\r").encode("ascii"))
        time.sleep(0.12)
        raw = self._serial.read_all().decode("ascii", errors="ignore")
        return raw.replace(">", "").strip()

    def get_vehicle_label(self) -> str:
        return f"OBD-II Vehicle on {self.port}"

    def read_vin(self) -> str:
        raw = self._send_raw("0902")
        return parse_vin_response(raw) or "UNKNOWN"

    def read_readiness(self) -> ReadinessStatus:
        raw = self._send_raw("0101")
        return parse_pid_01_readiness(raw)

    def read_cleared_stats(self) -> tuple[int, int]:
        dist_km = int(parse_pid_numeric("0131", self._send_raw("0131")) or 0)
        warmups = int(parse_pid_numeric("0130", self._send_raw("0130")) or 0)
        return dist_km, warmups

    def read_dtcs(self) -> list[DtcCode]:
        dtcs: list[DtcCode] = []
        for mode, status in (("03", DtcStatus.CONFIRMED), ("07", DtcStatus.PENDING), ("0A", DtcStatus.PERMANENT)):
            raw = self._send_raw(mode)
            dtcs.extend(parse_dtc_response(raw, status=status))
        return dtcs

    def scan_ecus(self) -> list[EcuNode]:
        raw = self._send_raw("0100")
        responded = bool(raw and "NO DATA" not in raw.upper())
        return [EcuNode("0x7DF", "0x7E8", "OBD-II Powertrain Broadcast", True, responded)]

    def read_telemetry(self, phase: str = "idle") -> TelemetrySample:
        speed = parse_pid_numeric("010D", self._send_raw("010D")) or 0.0
        rpm = parse_pid_numeric("010C", self._send_raw("010C")) or 0.0
        coolant = parse_pid_numeric("0105", self._send_raw("0105")) or 0.0
        v_12v = parse_pid_numeric("0142", self._send_raw("0142")) or 0.0
        stft = parse_pid_numeric("0106", self._send_raw("0106")) or 0.0
        ltft = parse_pid_numeric("0107", self._send_raw("0107")) or 0.0
        return TelemetrySample(
            timestamp=time.time(),
            speed_kmh=speed,
            rpm=rpm,
            coolant_temp_c=coolant,
            inverter_temp_c=None,
            battery_12v_v=v_12v,
            hv_soc_pct=None,
            short_fuel_trim_pct=stft,
            long_fuel_trim_pct=ltft,
            steering_angle_deg=0.0,
            yaw_rate_dps=0.0,
            wheel_speeds_kmh=(speed, speed, speed, speed),
        )

    def read_can_frames(self, action: str = "idle", count: int = 24) -> list[CanFrame]:
        return []

    def read_uds_did(self, tx_id: str, did: int) -> bytes | None:
        self._guard.assert_uds_service_allowed(0x22)
        return None
