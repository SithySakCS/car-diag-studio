"""Standard SAE J1979 OBD-II hex response parser."""

from __future__ import annotations

import re

from car_diag.models import DtcCode, DtcStatus, ReadinessStatus

_DTC_PREFIXES = ("P", "C", "B", "U")

_SPARK_MONITORS = (
    (0, "Misfire"),
    (1, "Fuel System"),
    (2, "Comprehensive Components"),
)

_SPARK_EXTENDED_MONITORS = (
    (0, "Catalyst"),
    (1, "Heated Catalyst"),
    (2, "EVAP System"),
    (3, "Secondary Air"),
    (5, "Oxygen Sensor"),
    (6, "O2 Sensor Heater"),
    (7, "EGR / VVT System"),
)


def _extract_hex_bytes(raw: str) -> list[int]:
    """Extract clean byte integers from space-separated or compact OBD hex output."""
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", raw)
    if len(cleaned) % 2 != 0:
        cleaned = cleaned[:-1]
    return [int(cleaned[i : i + 2], 16) for i in range(0, len(cleaned), 2)]


def decode_dtc_pair(high_byte: int, low_byte: int) -> str | None:
    """Decode two raw OBD-II DTC bytes into standard 5-char fault code (e.g., P0420)."""
    if high_byte == 0 and low_byte == 0:
        return None
    prefix = _DTC_PREFIXES[(high_byte >> 6) & 0x03]
    second = (high_byte >> 4) & 0x03
    third = high_byte & 0x0F
    fourth = (low_byte >> 4) & 0x0F
    fifth = low_byte & 0x0F
    return f"{prefix}{second}{third:X}{fourth:X}{fifth:X}"


def parse_dtc_response(raw: str, status: DtcStatus) -> list[DtcCode]:
    """Parse Mode 03 (0x43), Mode 07 (0x47), or Mode 0A (0x4A) hex output into DtcCode items."""
    if not raw or "NO DATA" in raw.upper():
        return []
    expected_header = {
        DtcStatus.CONFIRMED: 0x43,
        DtcStatus.PENDING: 0x47,
        DtcStatus.PERMANENT: 0x4A,
    }[status]

    data = _extract_hex_bytes(raw)
    if expected_header not in data:
        return []

    idx = data.index(expected_header) + 1
    payload = data[idx:]
    # Some CAN responses include a DTC count byte right after 0x43/0x47/0x4A when odd length
    if len(payload) % 2 == 1:
        payload = payload[1:]

    codes: list[DtcCode] = []
    for i in range(0, len(payload) - 1, 2):
        code = decode_dtc_pair(payload[i], payload[i + 1])
        if code:
            codes.append(DtcCode(code=code, status=status))
    return codes


def parse_pid_01_readiness(raw: str) -> ReadinessStatus:
    """Parse Mode 01 PID 0x01 (response header 41 01 A B C D)."""
    data = _extract_hex_bytes(raw)
    for i in range(len(data) - 5):
        if data[i] == 0x41 and data[i + 1] == 0x01:
            a, b, c, d = data[i + 2 : i + 6]
            mil_on = bool(a & 0x80)
            dtc_count = a & 0x7F
            incomplete_names: list[str] = []
            supported = 0

            for bit, name in _SPARK_MONITORS:
                if b & (1 << bit):
                    supported += 1
                    if b & (1 << (bit + 4)):
                        incomplete_names.append(name)

            for bit, name in _SPARK_EXTENDED_MONITORS:
                if c & (1 << bit):
                    supported += 1
                    if d & (1 << bit):
                        incomplete_names.append(name)

            return ReadinessStatus(
                mil_on=mil_on,
                dtc_count=dtc_count,
                supported_monitors=supported,
                incomplete_monitors=len(incomplete_names),
                incomplete_names=incomplete_names,
            )

    return ReadinessStatus(mil_on=False, dtc_count=0, supported_monitors=0, incomplete_monitors=0)


def parse_pid_numeric(pid: str, raw: str) -> float | None:
    """Decode common SAE J1979 Mode 01 numeric PIDs."""
    pid_clean = pid.strip().upper()
    if len(pid_clean) != 4 or not pid_clean.startswith("01"):
        return None
    target_pid = int(pid_clean[2:], 16)
    data = _extract_hex_bytes(raw)
    for i in range(len(data) - 2):
        if data[i] == 0x41 and data[i + 1] == target_pid:
            a = data[i + 2]
            b = data[i + 3] if i + 3 < len(data) else 0
            if target_pid == 0x05:  # Coolant Temp (C)
                return float(a - 40)
            if target_pid in (0x06, 0x07):  # Short/Long Fuel Trim (%)
                return round((a - 128) * 100.0 / 128.0, 2)
            if target_pid == 0x0C:  # RPM
                return round((256 * a + b) / 4.0, 1)
            if target_pid == 0x0D:  # Vehicle Speed (km/h)
                return float(a)
            if target_pid == 0x30:  # Warm-ups since DTCs cleared
                return float(a)
            if target_pid == 0x31:  # Distance since DTCs cleared (km)
                return float(256 * a + b)
            if target_pid == 0x42:  # Control module / 12V voltage (V)
                return round((256 * a + b) / 1000.0, 2)
    return None


def parse_vin_response(raw: str) -> str | None:
    """Extract a 17-character ASCII VIN from Mode 09 PID 02 output."""
    data = _extract_hex_bytes(raw)
    ascii_chars = "".join(chr(b) for b in data if 48 <= b <= 90)
    match = re.search(r"[A-HJ-NPR-Z0-9]{17}", ascii_chars)
    return match.group(0) if match else None
