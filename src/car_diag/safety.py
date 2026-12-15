"""Safety guardrails preventing risky CAN/UDS operations."""

from __future__ import annotations


class SafetyViolationError(RuntimeError):
    """Raised when an operation violates read-only or speed-interlock rules."""


ALLOWED_READ_ONLY_UDS_SERVICES = frozenset({0x19, 0x22, 0x3E})
BLOCKED_ACTIVE_UDS_SERVICES = frozenset({0x04, 0x11, 0x14, 0x27, 0x28, 0x2E, 0x2F, 0x31, 0x34, 0x36, 0x37})


class SafetyGuard:
    """Enforces read-only diagnostics and parked-only UDS probing."""

    def __init__(self, max_probe_speed_kmh: float = 0.5, min_probe_interval_s: float = 0.02) -> None:
        self.max_probe_speed_kmh = max_probe_speed_kmh
        self.min_probe_interval_s = min_probe_interval_s

    def assert_uds_service_allowed(self, service_id: int) -> None:
        """Allow only verified read-only UDS services; block all writes/resets/clears."""
        if service_id in BLOCKED_ACTIVE_UDS_SERVICES or service_id not in ALLOWED_READ_ONLY_UDS_SERVICES:
            raise SafetyViolationError(
                f"Blocked unsafe UDS service 0x{service_id:02X}: studio runs in strict read-only mode."
            )

    def assert_parked_for_probing(self, speed_kmh: float) -> None:
        """Block active DID probing whenever the vehicle is moving."""
        if speed_kmh > self.max_probe_speed_kmh:
            raise SafetyViolationError(
                f"Speed interlock active ({speed_kmh:.1f} km/h): DID probing is only permitted while parked."
            )
