from car_diag.diagnostics.obd_parser import (
    decode_dtc_pair,
    parse_dtc_response,
    parse_pid_01_readiness,
    parse_pid_numeric,
    parse_vin_response,
)
from car_diag.models import DtcStatus


def test_decode_dtc_pair_standard_prefixes():
    assert decode_dtc_pair(0x04, 0x20) == "P0420"
    assert decode_dtc_pair(0x42, 0x15) == "C0215"
    assert decode_dtc_pair(0xC1, 0x00) == "U0100"
    assert decode_dtc_pair(0x00, 0x00) is None


def test_parse_dtc_response_permanent_and_pending():
    permanent = parse_dtc_response("4A 04 20 00 00", status=DtcStatus.PERMANENT)
    assert [d.code for d in permanent] == ["P0420"]
    assert permanent[0].status == DtcStatus.PERMANENT

    pending = parse_dtc_response("47 01 71 42 15", status=DtcStatus.PENDING)
    assert [d.code for d in pending] == ["P0171", "C0215"]


def test_parse_pid_01_readiness_incomplete_monitors():
    # MIL off (0x00), supported B=0x07 (Misfire/Fuel/Comp), incomplete B=0x20 (Fuel)
    # supported C=0x01 (Catalyst), incomplete D=0x01 (Catalyst)
    status = parse_pid_01_readiness("41 01 00 27 01 01")
    assert status.mil_on is False
    assert status.incomplete_monitors == 2
    assert "Fuel System" in status.incomplete_names
    assert "Catalyst" in status.incomplete_names


def test_parse_pid_numeric_and_vin():
    assert parse_pid_numeric("0105", "41 05 7D") == 85.0  # 125 - 40
    assert parse_pid_numeric("010D", "41 0D 40") == 64.0
    assert parse_pid_numeric("0131", "41 31 00 0B") == 11.0
    assert parse_pid_numeric("0142", "41 42 37 14") == 14.1

    vin_hex = "49 02 01 " + " ".join(f"{ord(c):02X}" for c in "JTDACAAU4P3001234")
    assert parse_vin_response(vin_hex) == "JTDACAAU4P3001234"
