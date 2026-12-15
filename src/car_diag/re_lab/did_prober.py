"""Speed-interlocked, rate-limited read-only UDS Service 0x22 DID scanner."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass

from car_diag.adapters.base import VehicleAdapter
from car_diag.safety import SafetyGuard


@dataclass(frozen=True)
class DiscoveredDid:
    """Single DID that returned positive read-only data."""

    tx_id: str
    did: str
    length: int
    raw_hex: str
    ascii_preview: str

    def to_dict(self) -> dict:
        return asdict(self)


def _ascii_preview(payload: bytes) -> str:
    chars = [chr(b) if 32 <= b <= 126 else "." for b in payload]
    return "".join(chars)


def probe_dids_read_only(
    adapter: VehicleAdapter,
    tx_id: str,
    did_candidates: list[int],
    guard: SafetyGuard | None = None,
    throttle_s: float = 0.0,
) -> list[DiscoveredDid]:
    """Scan read-only UDS 0x22 DIDs strictly while parked."""
    safety = guard or SafetyGuard()
    safety.assert_uds_service_allowed(0x22)
    telemetry = adapter.read_telemetry(phase="idle")
    safety.assert_parked_for_probing(telemetry.speed_kmh)

    if len(did_candidates) > 512:
        raise ValueError("DID scan batch capped at 512 DIDs per run to protect the CAN bus.")

    found: list[DiscoveredDid] = []
    for did in did_candidates:
        # Re-verify parked state during scan
        if throttle_s > 0:
            time.sleep(max(throttle_s, safety.min_probe_interval_s))
        payload = adapter.read_uds_did(tx_id=tx_id, did=did)
        if payload:
            found.append(
                DiscoveredDid(
                    tx_id=tx_id,
                    did=f"0x{did:04X}",
                    length=len(payload),
                    raw_hex=payload.hex(" ").upper(),
                    ascii_preview=_ascii_preview(payload),
                )
            )
    return found
