"""Automated Pytest suite for BMS telemetry parsing and safety validation."""

import pytest

from src.bms_parser import (
    TelemetryFrame,
    build_frame,
    calculate_checksum,
    evaluate_safety,
    parse_frame,
    validate_raw_frame,
)


def test_calculate_checksum_known_value() -> None:
    """Verify XOR checksum against a hand-calculated reference ('A'=0x41 ^ 'B'=0x42 = 0x03)."""
    assert calculate_checksum("AB") == "03"


def test_parse_valid_frame() -> None:
    """Valid encoded frame decodes into exact TelemetryFrame values."""
    raw = build_frame("PACK01", 3720, 25.5, 78)
    frame = parse_frame(raw)

    assert frame == TelemetryFrame(
        pack_id="PACK01",
        cell_voltage_mv=3720,
        temp_c=25.5,
        soc_pct=78,
    )


def test_parse_strips_uart_crlf_line_endings() -> None:
    """Serial/UART packets with trailing CR/LF whitespace parse cleanly."""
    raw = build_frame("PACK02", 3600, 22.0, 50) + "\r\n"
    frame = parse_frame(raw)
    assert frame.pack_id == "PACK02"


def test_parse_checksum_mismatch_raises() -> None:
    """Flipping a single voltage digit invalidates the checksum and rejects the frame."""
    valid_frame = build_frame("PACK01", 3700, 25.0, 80)
    corrupted_frame = valid_frame.replace("3700", "3800")

    with pytest.raises(ValueError, match="Checksum mismatch"):
        parse_frame(corrupted_frame)


@pytest.mark.parametrize(
    "bad_frame, expected_error",
    [
        ("BMS,PACK01,3700,25.0,80*00", "must start with '\\$'"),
        ("$BMS,PACK01,3700,25.0,80", "expected single '\\*'"),
        (f"$GPS,PACK01,3700,25.0,80*{calculate_checksum('GPS,PACK01,3700,25.0,80')}", "Unsupported frame header"),
        (f"$BMS,PACK01,3700,25.0*{calculate_checksum('BMS,PACK01,3700,25.0')}", "Expected 5 CSV fields"),
        (f"$BMS,PACK01,BAD,25.0,80*{calculate_checksum('BMS,PACK01,BAD,25.0,80')}", "Non-numeric sensor value"),
    ],
)
def test_parse_malformed_frames_rejected(bad_frame: str, expected_error: str) -> None:
    """Malformed frames fail with clear, descriptive ValueErrors."""
    with pytest.raises(ValueError, match=expected_error):
        parse_frame(bad_frame)


@pytest.mark.parametrize(
    "voltage_mv, temp_c, soc_pct",
    [
        (3000, 25.0, 50),   # Exact lower voltage boundary
        (4200, 25.0, 100),  # Exact upper voltage & SoC boundary
        (3700, 0.0, 0),     # Exact lower temp & SoC boundary
        (3700, 60.0, 50),   # Exact upper temp boundary
    ],
)
def test_safe_boundary_values(voltage_mv: int, temp_c: float, soc_pct: int) -> None:
    """Exact threshold boundaries must be accepted as safe."""
    raw = build_frame("PACK01", voltage_mv, temp_c, soc_pct)
    result = validate_raw_frame(raw)

    assert result.is_safe is True
    assert result.faults == []


@pytest.mark.parametrize(
    "voltage_mv, temp_c, soc_pct, expected_fault",
    [
        (4201, 25.0, 80, "OVER_VOLTAGE"),
        (2999, 25.0, 10, "UNDER_VOLTAGE"),
        (3700, 60.1, 80, "OVER_TEMPERATURE"),
        (3700, -0.1, 80, "UNDER_TEMPERATURE"),
        (3700, 25.0, 101, "INVALID_SOC"),
    ],
)
def test_single_fault_boundary_triggers(
    voltage_mv: int,
    temp_c: float,
    soc_pct: int,
    expected_fault: str,
) -> None:
    """Stepping 1 unit past any safety boundary triggers the exact fault code."""
    raw = build_frame("PACK01", voltage_mv, temp_c, soc_pct)
    result = validate_raw_frame(raw)

    assert result.is_safe is False
    assert result.faults == [expected_fault]


def test_multiple_simultaneous_faults() -> None:
    """Compound hazardous conditions report every active fault simultaneously."""
    frame = TelemetryFrame(pack_id="PACK09", cell_voltage_mv=4350, temp_c=72.5, soc_pct=-5)
    result = evaluate_safety(frame)

    assert result.is_safe is False
    assert set(result.faults) == {"OVER_VOLTAGE", "OVER_TEMPERATURE", "INVALID_SOC"}