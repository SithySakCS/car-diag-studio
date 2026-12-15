"""SQLite long-term health baseline storage and trend comparison."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from car_diag.models import InspectionReport


class BaselineStore:
    """Stores regular vehicle checkups and compares against the Day-1 healthy baseline."""

    def __init__(self, db_path: str | Path = "data/car_diag.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS inspections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    vin TEXT NOT NULL,
                    vehicle_label TEXT NOT NULL,
                    is_baseline INTEGER NOT NULL DEFAULT 0,
                    overall_status TEXT NOT NULL,
                    battery_12v_v REAL NOT NULL,
                    long_fuel_trim_pct REAL NOT NULL,
                    coolant_temp_c REAL NOT NULL,
                    inverter_temp_c REAL,
                    dtc_count INTEGER NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )

    def save_inspection(self, report: InspectionReport, mark_as_baseline: bool = False) -> int:
        """Persist an inspection snapshot and optionally set it as the VIN's baseline."""
        t = report.latest_telemetry
        with self._connect() as conn:
            if mark_as_baseline:
                conn.execute("UPDATE inspections SET is_baseline = 0 WHERE vin = ?", (report.vin_reported,))
            cur = conn.execute(
                """
                INSERT INTO inspections (
                    created_at, vin, vehicle_label, is_baseline, overall_status,
                    battery_12v_v, long_fuel_trim_pct, coolant_temp_c, inverter_temp_c,
                    dtc_count, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    time.time(),
                    report.vin_reported,
                    report.vehicle_label,
                    1 if mark_as_baseline else 0,
                    report.overall_status.value,
                    t.battery_12v_v,
                    t.long_fuel_trim_pct,
                    t.coolant_temp_c,
                    t.inverter_temp_c,
                    len(report.dtcs),
                    json.dumps(report.to_dict()),
                ),
            )
            return int(cur.lastrowid or 0)

    def list_history(self, vin: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """List saved checkup history rows."""
        query = (
            "SELECT id, created_at, vin, vehicle_label, is_baseline, overall_status, "
            "battery_12v_v, long_fuel_trim_pct, coolant_temp_c, inverter_temp_c, dtc_count "
            "FROM inspections "
        )
        params: list[Any] = []
        if vin:
            query += "WHERE vin = ? "
            params.append(vin)
        query += "ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()

        return [
            {
                "id": r[0],
                "created_at": r[1],
                "vin": r[2],
                "vehicle_label": r[3],
                "is_baseline": bool(r[4]),
                "overall_status": r[5],
                "battery_12v_v": r[6],
                "long_fuel_trim_pct": r[7],
                "coolant_temp_c": r[8],
                "inverter_temp_c": r[9],
                "dtc_count": r[10],
            }
            for r in rows
        ]

    def compare_with_baseline(self, current: InspectionReport) -> dict[str, Any]:
        """Compare a current inspection against the stored Day-1 baseline for the same VIN."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT battery_12v_v, long_fuel_trim_pct, coolant_temp_c, inverter_temp_c, dtc_count, created_at
                FROM inspections
                WHERE vin = ? AND is_baseline = 1
                ORDER BY created_at DESC LIMIT 1
                """,
                (current.vin_reported,),
            ).fetchone()

        if row is None:
            return {"has_baseline": False, "alerts": []}

        base_v, base_ltft, base_coolant, base_inv, base_dtcs, base_ts = row
        cur = current.latest_telemetry
        alerts: list[str] = []

        v_delta = round(cur.battery_12v_v - base_v, 2)
        if v_delta <= -0.6:
            alerts.append(f"12V voltage dropped {abs(v_delta):.2f}V below baseline ({base_v:.2f}V -> {cur.battery_12v_v:.2f}V).")

        ltft_delta = round(cur.long_fuel_trim_pct - base_ltft, 2)
        if abs(ltft_delta) >= 5.0:
            alerts.append(f"Long-term fuel trim drifted {ltft_delta:+.1f}% from baseline.")

        if base_inv is not None and cur.inverter_temp_c is not None and (cur.inverter_temp_c - base_inv) >= 12.0:
            alerts.append(f"Inverter temp running {cur.inverter_temp_c - base_inv:.1f} C hotter than baseline.")

        if len(current.dtcs) > base_dtcs:
            alerts.append(f"DTC count increased from {base_dtcs} to {len(current.dtcs)}.")

        return {
            "has_baseline": True,
            "baseline_timestamp": base_ts,
            "deltas": {
                "battery_12v_v": v_delta,
                "long_fuel_trim_pct": ltft_delta,
                "coolant_temp_c": round(cur.coolant_temp_c - base_coolant, 1),
                "inverter_temp_c": round(cur.inverter_temp_c - base_inv, 1)
                if base_inv is not None and cur.inverter_temp_c is not None
                else None,
            },
            "alerts": alerts,
        }
