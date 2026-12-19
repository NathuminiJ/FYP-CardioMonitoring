# CardioMon Firmware (Phase 7)

Research-prototype ESP32 firmware for the CardioMon FYP wearable. This directory contains **modular source code only** for bench/assembly preparation. It is **not a clinically validated medical device** and must not be used for diagnosis, emergency detection, or treatment decisions.

## Status / honesty statement

- **Physical board variant:** unknown / not confirmed in this repo.
- **Pin map:** proposed defaults only (`include/cardiomon_pin_map.h.example`) — **unverified**.
- **Sensor bench tests:** **PENDING** (no MAX30102 / DS18B20 / MPU6050 / AD8232 physical verification recorded here).
- **ESP32 compile/upload:** see `BUILD_STATUS.md` for actual execution status.
- **Human-connected testing:** **NOT PERMITTED** without electrical isolation review, ethics approval, supervision, and a documented safety procedure.

## What this firmware does

- Samples AD8232 single-lead ECG (ADC counts) at a configurable rate (default 100 Hz) and packages timestamped windows.
- Reads MAX30102 heart-rate/SpO2 estimates (experimental, unvalidated), DS18B20 skin temperature, and MPU6050 motion.
- Computes simple heuristic signal-quality / motion context (not a clinical SQI).
- Publishes MQTT telemetry using repo topic contracts (`cardiomon/v1/devices/{device_id}/...`).
- Buffers unsent records to SD and rate-limited replays on reconnect (`backfill/*`, QoS 1).
- Publishes retained online/offline status and uses an MQTT Last Will.

## Architecture overview

```mermaid
flowchart TD
  subgraph Sensors
    AD8232[AD8232 ECG\nanalog + LO+/LO-]
    MAX30102[MAX30102 PPG\nI2C]
    DS18B20[DS18B20 Temp\nOneWire]
    MPU6050[MPU6050 IMU\nI2C]
    BAT[Battery divider\nADC optional]
  end

  subgraph ESP32_Firmware[ESP32 Firmware Modules]
    MAIN[main.cpp loop/scheduler]
    ECG[ecg_acquisition]
    PPG[max30102_acquisition]
    TMP[temperature_acquisition]
    ACT[activity_acquisition]
    SQ[signal_quality]
    BMON[battery_monitor]
    WIFI[wifi_connect]
    MQTT[mqtt_client]
    SD[sd_buffer]
    HB[heartbeat_status]
    ERR[error_handler]
    DBG[serial_debug]
  end

  subgraph Outputs
    BROKER[(Private MQTT broker\nMosquitto)]
    SDCARD[(SD card buffer)]
    SERIAL[(Serial debug)]
  end

  AD8232 --> ECG
  MAX30102 --> PPG
  DS18B20 --> TMP
  MPU6050 --> ACT
  BAT --> BMON

  ECG --> SQ
  ACT --> SQ
  PPG --> SQ
  TMP --> SQ

  ECG --> MAIN
  PPG --> MAIN
  TMP --> MAIN
  ACT --> MAIN
  SQ --> MAIN
  BMON --> MAIN
  ERR --> MAIN

  MAIN --> MQTT
  MAIN --> SD
  MAIN --> HB
  MAIN --> DBG
  WIFI --> MQTT
  MQTT --> BROKER
  MQTT <--> SD
  SD --> SDCARD
  DBG --> SERIAL
```

## Component inventory

| Component | Role | Interface | Notes |
|---|---|---|---|
| ESP32 DevKit-class board (exact model UNVERIFIED) | MCU, Wi-Fi, ADC, I2C, SPI | 3.3V logic | Confirm actual board variant before wiring. |
| AD8232 ECG module | Single-lead ECG analog front end | Analog OUT + LO+/LO- GPIO | Not a clinical ECG device; electrode placement/provenance must be documented. |
| MAX30102 | PPG heart-rate / SpO2 estimate | I2C (0x57) | SpO2/HR are experimental/unvalidated; no-contact must return no reading. |
| DS18B20 | Skin temperature probe | OneWire + 4.7k pull-up | Skin temperature != core body temperature. |
| MPU6050 | Accelerometer/gyroscope motion context | I2C (0x68) | Research activity classes only; no fall/clinical claim. |
| MicroSD card module (3.3V compatible) | Offline buffer / replay store | SPI | Use 3.3V-compatible module; verify CS/SPI pins. |
| Battery + divider (optional) | Battery telemetry | ADC via divider | Never connect LiPo directly to ADC pin. |
| Leads/electrodes | ECG signal input | AD8232 LA/RA/RL or equivalent | Human connection requires isolation/safety/ethics review. |

## Proposed wiring table (UNVERIFIED)

Confirm every row before physical assembly. Pin defaults come from `include/cardiomon_pin_map.h.example`.

| Signal | ESP32 pin (proposed) | Module pin | Status | Notes |
|---|---:|---|---|---|
| ECG analog output | GPIO34 (ADC1_CH6) | AD8232 `OUTPUT` | PROPOSED / UNVERIFIED | Input-only pin; ADC1 preferred with Wi-Fi. |
| ECG lead-off + | GPIO32 | AD8232 `LO+` | PROPOSED / UNVERIFIED | Confirm active-high/low on actual board. |
| ECG lead-off - | GPIO33 | AD8232 `LO-` | PROPOSED / UNVERIFIED | Confirm active-high/low on actual board. |
| I2C SDA | GPIO21 | MAX30102 SDA, MPU6050 SDA | PROPOSED / UNVERIFIED | Shared bus; keep wires short. |
| I2C SCL | GPIO22 | MAX30102 SCL, MPU6050 SCL | PROPOSED / UNVERIFIED | Shared bus; 100 kHz default. |
| MAX30102 INT | not connected | MAX30102 INT | PROPOSED / OPTIONAL | Polling used by default. |
| DS18B20 data | GPIO4 | DS18B20 DQ | PROPOSED / UNVERIFIED | 4.7k pull-up to 3.3V required. |
| SD CS | GPIO5 | SD CS | PROPOSED / UNVERIFIED | Verify module chip-select polarity. |
| SD SCK | GPIO18 | SD SCK | PROPOSED / UNVERIFIED | VSPI default. |
| SD MISO | GPIO19 | SD MISO | PROPOSED / UNVERIFIED | VSPI default. |
| SD MOSI | GPIO23 | SD MOSI | PROPOSED / UNVERIFIED | VSPI default. |
| Battery sense | GPIO35 (ADC1_CH7) | Divider midpoint | PROPOSED / UNVERIFIED | Divider required; calibrate before trusting %. |
| 3.3V power | 3V3 | Sensor VCC (3.3V modules) | PROPOSED / UNVERIFIED | Confirm each module voltage rating. |
| Ground | GND | All GND | PROPOSED / UNVERIFIED | Common ground required. |

## Sensor connection diagram (Mermaid)

```mermaid
flowchart LR
  ESP32[ESP32 DevKit-class\n3.3V logic]

  subgraph ECG[AD8232 ECG - PROPOSED]
    AD_OUT[OUTPUT] -->|analog| ESP32_A34[GPIO34 ADC1]
    AD_LOP[LO+] -->|digital| ESP32_D32[GPIO32]
    AD_LON[LO-] -->|digital| ESP32_D33[GPIO33]
    AD_3V[3.3V] --- ESP32_3V[3V3]
    AD_GND[GND] --- ESP32_GND[GND]
  end

  subgraph I2C[I2C bus - PROPOSED]
    MAX[MAX30102] <-->|SDA/SCL| ESP32_I2C[GPIO21/22]
    MPU[MPU6050] <-->|SDA/SCL| ESP32_I2C
    MAX_VCC[3.3V] --- ESP32_3V
    MPU_VCC[3.3V] --- ESP32_3V
    MAX_GND[GND] --- ESP32_GND
    MPU_GND[GND] --- ESP32_GND
  end

  subgraph TEMP[DS18B20 - PROPOSED]
    DQ[DQ] -->|OneWire + 4.7k pull-up| ESP32_D4[GPIO4]
    DS_VCC[3.3V] --- ESP32_3V
    DS_GND[GND] --- ESP32_GND
  end

  subgraph SD[SD module 3.3V - PROPOSED]
    SD_SPI[CS/SCK/MISO/MOSI] <-->|SPI| ESP32_SPI[GPIO5/18/19/23]
    SD_VCC[3.3V] --- ESP32_3V
    SD_GND[GND] --- ESP32_GND
  end
```

## Power requirements (prototype guidance)

- ESP32 board: 3.3V logic; USB or regulated 5V input depending on board. Current draw varies with Wi-Fi (peaks can be high; budget for bursts).
- AD8232 / MPU6050 / MAX30102 / DS18B20: use 3.3V unless the exact breakout is verified for 5V with safe I/O levels.
- SD card module: **3.3V-compatible module required**. Avoid 5V-only modules without proper level shifting.
- Battery monitor: use a resistor divider and verify max ADC voltage never exceeds ESP32 limits.
- Do not power sensors from unstable sources during ECG capture; noise will corrupt the signal.

## Assembly guide (bench only)

1. Confirm the exact ESP32 board and sensor breakout voltage ratings.
2. Copy `include/cardiomon_config.h.example` to `include/cardiomon_config.h` and `include/cardiomon_pin_map.h.example` to `include/cardiomon_pin_map.h`.
3. Set `DEVICE_ID` to a provisioned value matching `^cm-(esp32|sim)-[0-9a-f]{6}$`.
4. Wire power and ground first with power disconnected; verify no shorts.
5. Wire I2C devices (MAX30102, MPU6050), DS18B20 pull-up, SD SPI, then AD8232 analog/lead-off pins.
6. Flash firmware and open serial monitor.
7. Validate each sensor independently before combined logging.
8. Only after electrical safety review: test ECG electrodes on a supervised bench setup.

## Electrical safety limitations

- This is **not** an isolated medical front end.
- No mains isolation, defibrillation protection, or patient-safety certification is provided.
- Do **not** connect a human subject to this prototype unless a qualified supervisor approves isolation, leakage current limits, electrode placement, and ethics/safety procedures.
- Keep laptop/bench power arrangements safe; avoid unknown mains-powered adapters during any human-contact experiment.

## Garment integration concept (future, not implemented)

- Use a chest strap/garment pocket for ESP32 + battery, with strain relief and removable electronics.
- Route shielded ECG leads to dry electrodes/snaps; keep analog lead wires short and away from Wi-Fi antenna/SPI lines.
- Use insulated enclosures and sweat-resistant barriers; no exposed conductive parts.
- Add mechanical fixation for motion artifact reduction (MPU6050 can record motion context).
- Garment design requires washability/separation, skin-safety materials review, and re-validation after integration.

## Build / upload / serial monitor

### Prerequisites

- PlatformIO Core (`pio`) or VS Code PlatformIO extension.
- USB driver for the specific ESP32 board (CP210x/CH340 depending on board).

### Configure

```bash
cd wearable/firmware
cp include/cardiomon_config.h.example include/cardiomon_config.h
cp include/cardiomon_pin_map.h.example include/cardiomon_pin_map.h
# Edit cardiomon_config.h with local Wi-Fi/MQTT values (do not commit cardiomon_config.h)
```

### Build (compile only)

```bash
pio run -e esp32dev
```

### Upload

```bash
pio run -e esp32dev -t upload --upload-port /dev/cu.usbserial-XXXX
```

(Replace the port with the actual device port; board is unverified.)

### Serial monitor

```bash
pio device monitor -b 115200
```

## Wi-Fi / MQTT configuration

- Wi-Fi and MQTT settings are local-only in `include/cardiomon_config.h` (gitignored).
- MQTT topic shape follows `documentation/architecture/mqtt-topic-conventions.md`.
- Backend subscriber expects device IDs matching `^cm-(esp32|sim)-[0-9a-f]{6}$` and payload `device_id` matching the topic.
- This firmware uses `PubSubClient`, which publishes at QoS 0. Retained status and an LWT are used; identity/dedupe safety is enforced by the backend's `(device_id, boot_id, stream, seq)` key. The Python simulator uses QoS 1.
- For real deployment use TLS (`8883`), per-device credentials, ACLs, and private network only.

## ECG / ML provenance note

- The firmware transmits ECG as `unit: "adc_counts"` (raw ADC) with lead-off/quality metadata.
- The current backend ML inference path rejects ADC-count ECG for model inference (`unit` must be mV for inference) and the PTB-XL replay path remains the genuine inference/evaluation path.
- Do not present ADC-count wearable ECG as PTB-XL-equivalent or clinically validated.

## Bench-testing checklist

- [ ] Board boots and prints serial banner.
- [ ] Wi-Fi connects with bounded retries (no credential leak in logs).
- [ ] MQTT connects to private broker; status retained online appears.
- [ ] Heartbeat publishes every 30 s.
- [ ] AD8232 gives changing ADC values when connected to simulator/test signal.
- [ ] Lead-off flags change when electrodes disconnected (bench signal).
- [ ] MAX30102 reports `no_contact`/invalid when no finger present (no fabricated SpO2/HR).
- [ ] DS18B20 reads Celsius and reports disconnect when removed.
- [ ] MPU6050 reads accel/gyro and activity class changes with motion.
- [ ] SD buffer stores records when MQTT unavailable.
- [ ] Reconnect triggers rate-limited backfill; no delete before publish success.
- [ ] Payloads validate against backend schemas/topic rules.

All checks above are **PENDING** until executed on real hardware.
