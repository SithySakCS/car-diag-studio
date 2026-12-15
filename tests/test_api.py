from pathlib import Path

from fastapi.testclient import TestClient

from car_diag.api.app import create_app


def test_api_end_to_end(tmp_path: Path):
    app = create_app(db_path=tmp_path / "api_test.db")
    client = TestClient(app)

    assert client.get("/").status_code == 200
    assert client.get("/api/scenarios").json()["active"] == "prius_healthy"

    # Switch to scam scenario and inspect
    assert client.post("/api/scenarios/prius_cleared_scam").status_code == 200
    inspect_data = client.get("/api/inspect?save=true&mark_baseline=true").json()
    assert inspect_data["overall_status"] == "RED_FLAG"
    assert inspect_data["saved_id"] == 1

    drive_data = client.get("/api/test-drive").json()
    assert len(drive_data["samples"]) == 12

    diff_data = client.get("/api/re/action-diff?action=steer_left").json()
    assert diff_data["diffs"][0]["arbitration_id"] == "0x025"
    assert "Steering Wheel Angle" in diff_data["diffs"][0]["friendly_name"]
    assert len(diff_data["diffs"][0]["action_bytes"]) == 8

    did_data = client.get("/api/re/probe-dids?tx_id=0x7E2&start_did=4096&end_did=4100").json()
    match = next(d for d in did_data["discovered"] if d["did"] == "0x1001")
    assert "Hybrid Inverter Temperature" in match["friendly_label"]
    assert "°C" in match["friendly_value"]

    hist = client.get("/api/history").json()
    assert len(hist["items"]) == 1
