"""Abstract read-only interface for all vehicle adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod

from car_diag.models import CanFrame, DtcCode, EcuNode, ReadinessStatus, TelemetrySample


class VehicleAdapter(ABC):
    """Unified read-only interface implemented by real hardware and the simulator."""

    name: str = "Unknown Adapter"

    @abstractmethod
    def connect(self) -> None:
        """Open connection to the vehicle or simulator."""

    @abstractmethod
    def disconnect(self) -> None:
        """Close connection cleanly."""

    @abstractmethod
    def get_vehicle_label(self) -> str:
        """Human-readable label for the connected vehicle/profile."""

    @abstractmethod
    def read_vin(self) -> str:
        """Read Mode 09 PID 0x02 VIN."""

    @abstractmethod
    def read_readiness(self) -> ReadinessStatus:
        """Read Mode 01 PID 0x01 readiness monitor status."""

    @abstractmethod
    def read_cleared_stats(self) -> tuple[int, int]:
        """Return (distance_since_cleared_km, warmups_since_cleared)."""

    @abstractmethod
    def read_dtcs(self) -> list[DtcCode]:
        """Read Confirmed, Pending, Permanent, and reachable UDS DTCs."""

    @abstractmethod
    def scan_ecus(self) -> list[EcuNode]:
        """Discover reachable ECUs vs. expected topology."""

    @abstractmethod
    def read_telemetry(self, phase: str = "idle") -> TelemetrySample:
        """Read a live telemetry snapshot."""

    @abstractmethod
    def read_can_frames(self, action: str = "idle", count: int = 24) -> list[CanFrame]:
        """Read passive CAN bus frames for decoding and reverse engineering."""

    @abstractmethod
    def read_uds_did(self, tx_id: str, did: int) -> bytes | None:
        """Send a read-only UDS Service 0x22 ReadDataByIdentifier request."""
