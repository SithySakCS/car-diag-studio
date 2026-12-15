"""Signal decoder loading JSON profiles and optional commaai/opendbc .dbc files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from car_diag.models import CanFrame


def decode_with_json_profile(frames: list[CanFrame], profile_path: str | Path) -> dict[str, list[dict[str, Any]]]:
    """Decode matching CAN frames using a studio JSON profile (including simulated examples)."""
    profile = json.loads(Path(profile_path).read_text(encoding="utf-8"))
    signals = profile.get("simulated_can_signals", []) + profile.get("can_signals", [])
    by_id: dict[int, list[dict[str, Any]]] = {}
    for sig in signals:
        arb_id = int(str(sig["can_id"]), 16)
        by_id.setdefault(arb_id, []).append(sig)

    decoded: dict[str, list[dict[str, Any]]] = {}
    for frame in frames:
        for sig in by_id.get(frame.arbitration_id, []):
            start = int(sig["byte_start"])
            length = int(sig.get("length_bytes", 1))
            if start + length > len(frame.data):
                continue
            raw_val = int.from_bytes(frame.data[start : start + length], "big")
            phys = raw_val * float(sig.get("scale", 1.0)) + float(sig.get("offset", 0.0))
            decoded.setdefault(sig["name"], []).append(
                {
                    "timestamp": round(frame.timestamp, 4),
                    "value": round(phys, 3),
                    "unit": sig.get("unit", ""),
                    "simulated": bool(sig.get("simulated", False)),
                }
            )
    return decoded


def decode_with_dbc(frames: list[CanFrame], dbc_path: str | Path) -> dict[str, list[dict[str, Any]]]:
    """Decode raw CAN frames using an opendbc .dbc file via cantools."""
    try:
        import cantools  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("cantools is required to load .dbc files. Install with `pip install .[hardware]`.") from exc

    db = cantools.database.load_file(str(dbc_path))
    decoded: dict[str, list[dict[str, Any]]] = {}
    for frame in frames:
        try:
            msg = db.get_message_by_frame_id(frame.arbitration_id)
            values = msg.decode(frame.data)
        except Exception:
            continue
        for sig_name, val in values.items():
            decoded.setdefault(sig_name, []).append(
                {"timestamp": round(frame.timestamp, 4), "value": val}
            )
    return decoded
