# Phase 7 firmware build/verification status

Recorded: 2026-12-19 (local development workspace).

## Executed checks

| Check | Command | Result | Evidence |
|---|---|---|---|
| PlatformIO toolchain available | `command -v pio \|\| command -v platformio` | **NOT AVAILABLE** | Shell returned `NO_PLATFORMIO` |
| Arduino CLI available | `command -v arduino-cli` | **NOT AVAILABLE** | Shell returned `NO_ARDUINO_CLI` |
| Firmware compile | `pio run -e esp32dev` | **NOT EXECUTED** | Toolchain absent |
| Firmware upload | `pio run -e esp32dev -t upload` | **NOT EXECUTED** | No confirmed board/port |
| Physical sensor bench tests | README checklist | **PENDING** | No hardware available in this workspace |
| Human-connected ECG test | N/A | **NOT PERMITTED** | Requires isolation review, ethics approval, supervision and safety procedure |
| MQTT simulator/backend software demo | `scripts/demo_phase7_phase8.py` | See `results/metrics/phase7_phase8/demo_latency.json` | Software-only evidence; does not verify firmware |

## What is present

- Modular firmware source under `src/` and `include/`, with `main.cpp` orchestration.
- Local-only `config.h.example` / `pin_map.h.example`; real `config.h` and `pin_map.h` are gitignored.
- Proposed, **unverified** pin map and hardware revision.
- Compile-only fallback constants so source can be reviewed without local secrets.

## What is not verified

- No compile result is claimed: PlatformIO/Arduino CLI are not installed in this environment.
- No ESP32 board, sensor breakout, SD card, battery divider, or garment integration was physically tested.
- No claim is made that raw ADC ECG is usable by the frozen mV ECG inference model.
- No wireless range, battery life, or clinical performance measurement was performed.

## Compile when toolchain and board are available

```bash
cd wearable/firmware
cp include/config.h.example include/config.h
cp include/pin_map.h.example include/pin_map.h
# edit local config.h / pin_map.h; never commit them
pio run -e esp32dev
```

Record the actual command output in this file before marking compilation complete.
