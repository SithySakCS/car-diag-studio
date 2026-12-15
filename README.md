# Car Diag Studio (`car-diag-studio`)

An open-source, MacBook-first **Vehicle Diagnostic, Pre-Purchase Inspection, and CAN/UDS Reverse-Engineering Studio** built with Python, FastAPI, `python-can`, `udsoncan`, and `cantools` (`opendbc`-ready).

---

## Core Goals & Capabilities

1. **Universal Pre-Purchase Anti-Scam Scanner (OBD-II):**
   - Reads Confirmed, Pending, and **Permanent** DTCs (`Mode 03 / 07 / 0A`).
   - Detects recently cleared codes via **Distance & Warm-ups since DTCs cleared** and **Readiness Monitors**.
   - Checks electronic **VIN consistency**, **12V battery / DC-DC charging stability**, **fuel trims**, and **thermal health**.
2. **Guided Test-Drive Stress Analyzer:**
   - Logs live telemetry during Idle → Straight-Line Cruise (steering angle vs. 4-wheel speeds & yaw rate) → Acceleration + Regen Braking → Post-Drive Pending DTC Rescan.
   - Generates a **PASS / WARNING / RED FLAG** scorecard and stores test drives for offline replay.
3. **Safety-First Design (Read-Only by Default):**
   - **Test-Drive Mode:** Strictly read-only OBD-II queries and passive CAN listening (`zero` writes, resets, or active frame injection).
   - **Speed Interlock (`speed == 0`):** Read-only UDS ECU discovery and `0x22` DID probing are automatically locked out whenever the vehicle is moving.
4. **Reverse-Engineering Lab (`re_lab/`):**
   - Loads community `.dbc` files (such as `commaai/opendbc` Toyota definitions) via `cantools`.
   - Provides **Action-Diff Signal Finder** (record *before → action → after* and rank changing CAN IDs/bytes) and read-only UDS `0x22` DID scanning.
5. **Built-In Multi-Scenario Car Simulator:**
   - Test every diagnostic rule, dashboard chart, and RE tool on macOS before buying hardware (`Healthy 2023 Prius`, `Cleared-Code Scam`, `Rear-Left Crash / Alignment / Silent BSM`, `Inverter Thermal Issue`).

---

## Honest Accuracy & Limitations

- **High Accuracy (~95–100% across most 2008+ CAN vehicles):** Standardized OBD-II DTCs, Permanent codes, Readiness Monitors, Distance since cleared, VIN, 12V charging voltage, coolant/intake temps, fuel trims.
- **Indicator / Profile-Dependent:** Steering-angle & wheel-speed alignment clues (not a substitute for a laser alignment rack), multi-ECU UDS scanning (depends on vehicle Security Gateway), and deep hybrid battery cell blocks (documented on older models; 2023+ Gen 5 requires custom DID mapping or Toyota GTS+).
- **Zero Software Visibility:** Cannot replace a physical lift inspection for frame straightness, suspension arms, paint/filler thickness, or resistor-bypassed airbags.

---

## Quick Start (macOS / Python 3.11+)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Run automated tests
pytest

# Start the local Web Dashboard (Simulator mode ready out of the box)
car-diag serve
```

Then open **http://127.0.0.1:8000** in your browser.
