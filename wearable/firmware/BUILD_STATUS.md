# Firmware build/verification status

Phase 7 record: 2026-12-19, PlatformIO was not installed, so no compile was attempted.
Phase 13 record: 2026-12-19, compile attempted and **succeeded** (details below).

## Executed checks

| Check | Command | Result | Evidence |
|---|---|---|---|
| PlatformIO toolchain | Workspace-local venv `wearable/firmware/.toolchain/venv` (PlatformIO Core 6.1.18; `PLATFORMIO_CORE_DIR=.toolchain/pio`, gitignored) | **AVAILABLE** (installed inside the workspace only) | `pio --version` |
| Firmware compile, attempt 1 | `pio run -e esp32dev` | **FAILED** (exit 1) | See "Compile defects found and fixed" |
| Firmware compile, final (fallback constants) | `pio run -e esp32dev` | **SUCCESS** (exit 0) | RAM 15.4% (50,364 / 327,680 B); Flash 64.9% (850,657 / 1,310,720 B); `firmware.bin` created |
| Firmware compile, final (copied `*.example` local config) | `cp include/cardiomon_*.h.example …` then `pio run -e esp32dev` | **SUCCESS** (exit 0) | Same RAM/Flash usage; local copies deleted afterwards |
| Firmware upload/flash | `pio run -e esp32dev -t upload` | **NOT EXECUTED** | No board connected or verified |
| Physical sensor bench tests | README checklist | **PENDING** | No hardware testing performed |
| Human-connected ECG test | N/A | **NOT PERMITTED** | Requires isolation review, ethics approval, supervision and safety procedure |
| MQTT simulator/backend software demo | `scripts/demo_phase7_phase8.py` | See `results/metrics/phase7_phase8/demo_latency.json` | Software-only evidence; does not verify firmware |

Toolchain resolved by PlatformIO: platform `espressif32@6.8.1`, framework-arduinoespressif32 (Arduino core 2.0.x), `toolchain-xtensa-esp32 8.4.0+2021r2-patch5`, ArduinoJson 7.4.x, PubSubClient 2.8, OneWire, DallasTemperature, SparkFun MAX3010x, MPU6050 library.

Remaining compiler warnings (5) are all inside third-party libraries (OneWire `#undef` tokens, SparkFun MAX3010x unused variable / `I2C_BUFFER_LENGTH` redefinition / parentheses). The project `src/` produced no warnings.

## Compile defects found and fixed (Phase 13)

1. **Header name collision.** `__has_include("config.h")` / `"pin_map.h"` resolved to the toolchain's newlib `xtensa-esp32-elf/include/config.h` through the system include path. As a result, the project's compile-time fallback constants were silently skipped. Fix: renamed the local headers to `cardiomon_config.h` / `cardiomon_pin_map.h` and updated all references. The `*.example` templates were renamed to match.
2. **ArduinoJson v7 API.** `JsonDocument doc(N)` (v6 capacity constructor) became `JsonDocument doc;`. Passing a document where a `JsonObject` is expected now uses `doc.as<JsonObject>()` (`mqtt_client.cpp`, `sd_buffer.cpp`).
3. **PubSubClient 2.8 API.** The non-existent `client.will(...)` call was removed. The retained offline last-will is now passed through the `connect(id, [user, pass,] willTopic, qos, retain, willMessage)` overload.

## What is not verified

- The binary has **not** been flashed to an ESP32.
- No sensor breakout, SD card, battery divider or garment integration was physically tested.
- The pin map remains proposed and unverified.
- No claim is made that raw ADC ECG is usable by the frozen mV ECG inference model.
- No wireless range, battery life or clinical performance measurement was performed.
- A successful compile shows only that the source is type-correct for the `esp32dev` target. It does not show correct runtime or sensor behaviour.

## Reproduce

```bash
cd wearable/firmware
python3.11 -m venv .toolchain/venv && .toolchain/venv/bin/pip install platformio   # once
export PLATFORMIO_CORE_DIR="$PWD/.toolchain/pio"
cp include/cardiomon_config.h.example include/cardiomon_config.h      # optional; edit locally, never commit
cp include/cardiomon_pin_map.h.example include/cardiomon_pin_map.h    # optional
.toolchain/venv/bin/pio run -e esp32dev
```
