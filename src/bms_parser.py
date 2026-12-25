"""EV Battery Management System (BMS) telemetry parser and safety validator."""

from dataclasses import dataclass

# Standard Lithium-Ion cell safety limits
MIN_CELL_VOLTAGE_MV = 3000
MAX_CELL_VOLTAGE_MV = 4200
MIN_TEMP_C = 0.0
MAX_TEMP_C = 60.0
MIN_SOC_PCT = 0
MAX_SOC_PCT = 100


@dataclass(frozen=True)
class TelemetryFrame:
    """Represents a decoded and checksum-verified BMS telemetry packet."""

    pack_id: str
    cell_voltage_mv: int
    temp_c: float
    soc_pct: int


@dataclass(frozen=True)
class ValidationResult:
    """Holds the safety evaluation outcome for a decoded BMS telemetry frame."""

    frame: TelemetryFrame
    is_safe: bool
    faults: list[str]


def calculate_checksum(payload: str) -> str:
    """Compute an 8-bit XOR checksum over payload ASCII characters as 2-digit hex."""
    checksum = 0
    for char in payload:
        checksum ^= ord(char)
    return f"{checksum:02X}"


def build_frame(
    pack_id: str,
    cell_voltage_mv: int,
    temp_c: float,
    soc_pct: int,
) -> str:
    """Encode BMS values into a checksum-protected UART telemetry frame."""
    payload = f"BMS,{pack_id},{cell_voltage_mv},{temp_c:.1f},{soc_pct}"
    return f"${payload}*{calculate_checksum(payload)}"


def parse_frame(raw_frame: str) -> TelemetryFrame:
    """Parse and integrity-check a raw BMS frame string.

    Raises:
        ValueError: If framing, field count, data types, or checksum are invalid.
    """
    stripped = raw_frame.strip()
    if not stripped.startswith("$"):
        raise ValueError("Invalid frame format: must start with '$'")

    parts = stripped[1:].split("*")
    if len(parts) != 2:
        raise ValueError("Invalid frame format: expected single '*' checksum delimiter")

    payload, received_checksum = parts[0], parts[1].upper()
    expected_checksum = calculate_checksum(payload)
    if received_checksum != expected_checksum:
        raise ValueError(
            f"Checksum mismatch: expected {expected_checksum}, got {received_checksum}"
        )

    fields = payload.split(",")
    if len(fields) != 5:
        raise ValueError(f"Expected 5 CSV fields in payload, got {len(fields)}")

    header, pack_id, voltage_str, temp_str, soc_str = fields
    if header != "BMS":
        raise ValueError(f"Unsupported frame header: '{header}'")
    if not pack_id:
        raise ValueError("Pack ID cannot be empty")

    try:
        cell_voltage_mv = int(voltage_str)
        temp_c = float(temp_str)
        soc_pct = int(soc_str)
    except ValueError as exc:
        raise ValueError(f"Non-numeric sensor value in frame: {payload}") from exc

    return TelemetryFrame(
        pack_id=pack_id,
        cell_voltage_mv=cell_voltage_mv,
        temp_c=temp_c,
        soc_pct=soc_pct,
    )


def evaluate_safety(frame: TelemetryFrame) -> ValidationResult:
    """Evaluate a parsed BMS frame against lithium-ion safety thresholds."""
    faults: list[str] = []

    if frame.cell_voltage_mv > MAX_CELL_VOLTAGE_MV:
        faults.append("OVER_VOLTAGE")
    elif frame.cell_voltage_mv < MIN_CELL_VOLTAGE_MV:
        faults.append("UNDER_VOLTAGE")

    if frame.temp_c > MAX_TEMP_C:
        faults.append("OVER_TEMPERATURE")
    elif frame.temp_c < MIN_TEMP_C:
        faults.append("UNDER_TEMPERATURE")

    if not (MIN_SOC_PCT <= frame.soc_pct <= MAX_SOC_PCT):
        faults.append("INVALID_SOC")

    return ValidationResult(
        frame=frame,
        is_safe=len(faults) == 0,
        faults=faults,
    )


def validate_raw_frame(raw_frame: str) -> ValidationResult:
    """Parse a raw frame string and immediately run safety checks."""
    frame = parse_frame(raw_frame)
    return evaluate_safety(frame)


if __name__ == "__main__":
    demo_frames = [
        build_frame("PACK01", 3750, 26.5, 82),
        build_frame("PACK01", 4320, 65.2, 99),
        "$BMS,PACK01,3750,26.5,82*FF",  # Corrupted checksum
    ]
    for raw in demo_frames:
        try:
            result = validate_raw_frame(raw)
            status = "SAFE" if result.is_safe else f"FAULT {result.faults}"
            print(f"{raw} -> {status}")
        except ValueError as err:
            print(f"{raw} -> REJECTED ({err})")