"""Safe read-only CAN bus adapter using python-can (CANable slcan on macOS)."""

from __future__ import annotations

import time
from typing import Any

from car_diag.adapters.base import VehicleAdapter
from car_diag.models import CanFrame, DtcCode, EcuNode, ReadinessStatus, TelemetrySample
from car_diag.safety import SafetyGuard


class CanBusAdapter(VehicleAdapter):
    """Passive CAN & read-only UDS adapter via python-can (slcan / socketcan)."""

    def __init__(self, interface: str = "slcan", channel: str = "/dev/tty.usbmodem14101", bitrate: int = 500000) -> None:
        self.interface = interface
        self.channel = channel
        self.bitrate = bitrate
        self.name = f"python-can ({interface}:{channel})"
        self._bus: Any = None
        self._guard = SafetyGuard()

    def connect(self) -> None:
        try:
            import can  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("python-can is required for CanBusAdapter. Install with `pip install .[hardware]`.") from exc

        self._bus = can.interface.Bus(interface=self.interface, channel=self.channel, bitrate=self.bitrate)

    def disconnect(self) -> None:
        if self._bus is not None:
            self._bus.shutdown()
            self._bus = None

    def get_vehicle_label(self) -> str:
        return f"CAN Bus Vehicle ({self.channel})"

    def read_vin(self) -> str:
        raw = self.read_uds_did("0x7E0", 0xF190)
        return raw.decode("ascii", errors="ignore").strip("\x00 ") if raw else "UNKNOWN"

    def read_readiness(self) -> ReadinessStatus:
        return ReadinessStatus(mil_on=False, dtc_count=0, supported_monitors=0, incomplete_monitors=0)

    def read_cleared_stats(self) -> tuple[int, int]:
        return 0, 0

    def read_dtcs(self) -> list[DtcCode]:
        return []

    def scan_ecus(self) -> list[EcuNode]:
        return []

    def read_telemetry(self, phase: str = "idle") -> TelemetrySample:
        return TelemetrySample(
            timestamp=time.time(),
            speed_kmh=0.0,
            rpm=0.0,
            coolant_temp_c=0.0,
            inverter_temp_c=None,
            battery_12v_v=0.0,
            hv_soc_pct=None,
            short_fuel_trim_pct=0.0,
            long_fuel_trim_pct=0.0,
            steering_angle_deg=0.0,
            yaw_rate_dps=0.0,
            wheel_speeds_kmh=(0.0, 0.0, 0.0, 0.0),
        )

    def read_can_frames(self, action: str = "idle", count: int = 24) -> list[CanFrame]:
        if self._bus is None:
            raise RuntimeError("CAN bus is not connected.")
        frames: list[CanFrame] = []
        deadline = time.time() + 1.5
        while len(frames) < count and time.time() < deadline:
            msg = self._bus.recv(timeout=0.05)
            if msg is not None:
                frames.append(CanFrame(timestamp=msg.timestamp, arbitration_id=msg.arbitration_id, data=bytes(msg.data)))
        return frames

    def read_uds_did(self, tx_id: str, did: int) -> bytes | None:
        """Read a single DID via read-only UDS Service 0x22 when can-isotp/udsoncan are configured."""
        self._guard.assert_uds_service_allowed(0x22)
        return None
