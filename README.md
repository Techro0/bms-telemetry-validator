# BMS Telemetry Validator & CI Test Suite

[![BMS Telemetry CI](https://github.com/Techro0/bms-telemetry-validator/actions/workflows/ci.yml/badge.svg)](https://github.com/Techro0/bms-telemetry-validator/actions/workflows/ci.yml)

A modular Python telemetry parser, safety validator, and automated QA test suite for Lithium-Ion Battery Management Systems (BMS). Designed to simulate embedded UART packet integrity verification and automated Continuous Integration (CI).

## Architecture

```mermaid
flowchart LR
    A[Raw UART Frame<br/>$BMS,ID,mV,C,SoC*CS] --> B[Checksum & Format Parser]
    B -->|Corrupted| C[Raise ValueError]
    B -->|Valid| D[Safety Threshold Evaluator]
    D -->|Within Limits| E[SAFE]
    D -->|Out of Bounds| F[Fault Codes List]
```

## Key Features
- **Protocol Integrity:** Validates `$` framing, 5-field CSV payload structure, data types, and 8-bit XOR hexadecimal checksums.
- **Li-Ion Safety Rules:** Flags `OVER_VOLTAGE` (> 4200 mV), `UNDER_VOLTAGE` (< 3000 mV), `OVER_TEMPERATURE` (> 60.0 °C), `UNDER_TEMPERATURE` (< 0.0 °C), and `INVALID_SOC` (outside 0–100%).
- **Automated QA Suite:** 19 `pytest` test cases covering unit logic, boundary value analysis, UART CRLF line endings, and fault injection.
- **CI/CD Pipeline:** GitHub Actions runs the full test and coverage suite automatically on every push and Pull Request.

## Quick Start

```bash
git clone https://github.com/Techro0/bms-telemetry-validator.git
cd bms-telemetry-validator
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1 | Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pytest -v --cov=src --cov-report=term-missing
```

## Engineering Decisions & Edge Cases Handled
- **Exact Boundary Acceptance:** Threshold edges (`3000 mV`, `4200 mV`, `0.0 °C`, `60.0 °C`) are explicitly tested as safe while single-unit excursions (`2999 mV`, `4201 mV`, `60.1 °C`) trigger faults.
- **Compound Fault Reporting:** Rather than stopping at the first error, the evaluator reports every concurrent hazard (e.g., simultaneous over-voltage and thermal runaway).