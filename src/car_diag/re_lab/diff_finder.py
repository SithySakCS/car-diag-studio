"""CAN bus Action-Diff and Bit-Heatmap analyzer for signal reverse engineering."""

from __future__ import annotations

from collections import defaultdict

from car_diag.models import CanFrame, SignalDiffResult


def _group_by_id(frames: list[CanFrame]) -> dict[int, list[bytes]]:
    grouped: dict[int, list[bytes]] = defaultdict(list)
    for f in frames:
        grouped[f.arbitration_id].append(f.data)
    return grouped


def _median_payload(samples: list[bytes]) -> bytes:
    """Compute per-byte representative value across frames of equal length."""
    if not samples:
        return b""
    width = min(len(s) for s in samples)
    out = bytearray(width)
    for idx in range(width):
        col = sorted(s[idx] for s in samples)
        out[idx] = col[len(col) // 2]
    return bytes(out)


def analyze_action_diff(
    baseline_frames: list[CanFrame],
    action_frames: list[CanFrame],
) -> list[SignalDiffResult]:
    """Compare baseline vs. action CAN captures and rank IDs/bytes that changed most."""
    before_map = _group_by_id(baseline_frames)
    after_map = _group_by_id(action_frames)
    results: list[SignalDiffResult] = []

    for arb_id in sorted(set(before_map) & set(after_map)):
        rep_before = _median_payload(before_map[arb_id])
        rep_after = _median_payload(after_map[arb_id])
        width = min(len(rep_before), len(rep_after))
        changed_bytes = [i for i in range(width) if rep_before[i] != rep_after[i]]
        if not changed_bytes:
            continue

        byte_delta = sum(abs(rep_after[i] - rep_before[i]) for i in changed_bytes)
        score = round(len(changed_bytes) * 100.0 + byte_delta / max(1, len(changed_bytes)), 2)
        results.append(
            SignalDiffResult(
                arbitration_id=f"0x{arb_id:03X}",
                changed_bytes=changed_bytes,
                baseline_hex=rep_before.hex(" ").upper(),
                action_hex=rep_after.hex(" ").upper(),
                change_score=score,
                sample_count_before=len(before_map[arb_id]),
                sample_count_after=len(after_map[arb_id]),
            )
        )

    results.sort(key=lambda r: r.change_score, reverse=True)
    return results


def compute_byte_activity_heatmap(frames: list[CanFrame]) -> dict[str, list[int]]:
    """Return unique value counts per byte index for each CAN ID to highlight dynamic signals."""
    grouped = _group_by_id(frames)
    heatmap: dict[str, list[int]] = {}
    for arb_id, payloads in sorted(grouped.items()):
        width = min(len(p) for p in payloads)
        heatmap[f"0x{arb_id:03X}"] = [len({p[i] for p in payloads}) for i in range(width)]
    return heatmap
