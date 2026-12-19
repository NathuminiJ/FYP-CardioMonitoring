# MQTT Topic Conventions

| | |
|---|---|
| Status | **Phase 1:** namespace, local broker and test topic implemented and verified. **Phase 2–3:** device topics planned. |
| Broker | Eclipse Mosquitto 2.1.4. Local development listener on `127.0.0.1:1883` only (`infrastructure/mqtt/mosquitto.dev.conf`) |
| Payload contracts | [`api-data-contracts.md`](api-data-contracts.md) C3 (ECG), C4 (vitals), C5 (signal quality), C6 (connectivity) |
| Related decisions | TDR-004 (MQTT and Mosquitto), TDR-007 (separate ECG and vitals streams) in [`technical-decision-records.md`](technical-decision-records.md) |

The wearable publishes to the broker over MQTT. The Flask backend is the only consumer, and it validates and stores the data. The Cardio Track dashboard and the Heart Guard app **never** subscribe to the broker directly. They read through the authenticated REST API, so device-level topics are never exposed to user-facing clients.

## 1. Namespace

```
cardiomon/v1/devices/{device_id}/{stream}[/{sub-stream}]
cardiomon/v1/system/{purpose}/...
```

| Segment | Rule |
|---|---|
| `cardiomon` | Fixed application prefix. It keeps our topics separate if the broker is shared |
| `v1` | Topic-tree version. A breaking change to topic structure or payload semantics creates a parallel `v2` tree, so old firmware keeps working during migration |
| `{device_id}` | Must match `^cm-(esp32\|sim)-[0-9a-f]{6}$`, e.g. `cm-esp32-a1b2c3` (physical device) or `cm-sim-00f00d` (software simulator). The prefix makes the source type visible in every topic, consistent with the provenance rules in the data contracts §1.5 |
| `{stream}` | Lower-case `snake_case` noun. No spaces, no leading or trailing `/`, no `+`/`#` in published topics |

**Never in a topic:** patient identifiers, names, hospital numbers or any other personal data. A device is linked to a patient only inside the backend database (assignment contract C2). The broker therefore holds no direct patient identifiers.

## 2. Device topics (PLANNED — Phase 2 simulator, Phase 3 ESP32)

| Topic (after `cardiomon/v1/devices/{device_id}/`) | Direction | QoS | Retained | Payload schema | Rate |
|---|---|---|---|---|---|
| `ecg` | device → backend | 0 | No | `cardiomon.ecg.v1` (C3) | 1 packet/s (1 s of samples) |
| `vitals` | device → backend | 1 | No | `cardiomon.vitals.v1` (C4) | Every 5 s (configurable 1–60 s) |
| `backfill/ecg` | device → backend | 1 | No | `cardiomon.ecg.v1`, `delivery_mode = "backfill"` | Rate-limited replay from SD card |
| `backfill/vitals` | device → backend | 1 | No | `cardiomon.vitals.v1`, `delivery_mode = "backfill"` | Rate-limited replay from SD card |
| `status` | device → backend (and broker LWT) | 1 | **Yes** | `cardiomon.status.v1` (C6) | On connect / disconnect |
| `heartbeat` | device → backend | 1 | No | `cardiomon.heartbeat.v1` (C6) | Every 30 s |
| `commands/{command}` | backend → device | 1 | No | `cardiomon.command.v1` (Phase 3) | On demand |

### 2.1 Why the QoS levels differ

* **ECG live (QoS 0).** High-rate stream. The ESP32 has limited RAM for the QoS 1 in-flight window. A lost packet is detected as a `seq` gap and recorded as a `packet_gap` quality flag (C5). It is never silently interpolated. Connection *outages* are covered by SD-card buffering and `backfill/ecg`, which uses QoS 1.
* **Vitals, backfill, status, heartbeat (QoS 1).** Low-rate, decision-relevant data that must arrive at least once. Duplicates are expected under QoS 1. The backend de-duplicates on the natural key `(device_id, boot_id, stream, seq)`, so storage is effectively exactly-once.
* **QoS 2 is not used.** Its four-way handshake adds latency and firmware complexity for no benefit over QoS 1 plus idempotent ingestion.

### 2.2 Retained messages and Last Will

* Only `status` is retained. A subscriber that (re)connects then immediately learns each device's last known state.
* Each device sets its MQTT Last Will on `.../status` (QoS 1, retained) with `{"state": "offline", "reason": "last_will", ...}`. The broker publishes it if the device disappears without a clean disconnect (battery, Wi-Fi loss, crash).
* After connecting, the device publishes `{"state": "online", "reason": "connected"}` (retained), which replaces the Last Will message.
* Before a planned shutdown, the device publishes `{"state": "offline", "reason": "graceful_shutdown"}` and then disconnects cleanly.
* Telemetry is **never** retained. A retained ECG or vitals message would be shown to a late subscriber as if it were current.

### 2.3 Offline buffering and backfill (Phase 3 firmware)

1. While Wi-Fi or MQTT is unavailable, the ESP32 appends ECG and vitals records to the SD card. Each record keeps its original `seq`, `boot_id` and timestamps.
2. After reconnection, live publishing resumes **first**. Buffered records are then replayed on the `backfill/*` topics with `delivery_mode = "backfill"`, rate-limited (target ≤ 20 messages/s, tuned in Phase 3), so live monitoring stays current.
3. A record is deleted from the SD card only after the QoS 1 `PUBACK`.
4. The backend stores backfilled data with its original timestamps and `received_at`. Late data is shown in history, but it does not raise retrospective "live" alerts. The early-warning engine flags it as late-arriving (C10).

### 2.4 Commands (PLANNED — Phase 3)

`commands/{command}` where `{command}` ∈ `config` (sampling interval and similar settings), `time_sync`, `backfill_pause`, `backfill_resume`. Commands are not retained, so a device that is offline does not execute a stale command when it reconnects. The acknowledgement mechanism (e.g. echoing `last_command_id` in the heartbeat) will be designed together with the firmware in Phase 3 as an additive, versioned change.

## 3. System topics (IMPLEMENTED)

| Topic | Purpose | Used by |
|---|---|---|
| `cardiomon/v1/system/test/{run_id}` | Publish–subscribe round-trip verification. `{run_id}` is a random 12-hex-digit identifier, so concurrent test runs do not interfere | `scripts/mqtt_pubsub_test.py`, `tests/infrastructure/test_mqtt_pubsub.py` |

Test runs must not use the `devices/` tree, so test traffic can never be confused with telemetry.

## 4. Client identifiers

| Client | MQTT client ID | Session |
|---|---|---|
| Wearable device | `{device_id}` (e.g. `cm-esp32-a1b2c3`) | Clean session. The device's own SD card buffer, not the broker, is the durability mechanism for its outgoing data |
| Backend ingestion service (Phase 2) | `cardiomon-backend-{hostname}` | **Persistent** session (`clean_start = false`) with QoS 1 subscriptions. The broker queues up to `max_queued_messages` (1000) QoS 1 messages while the backend restarts |
| Simulator (Phase 2) | `{device_id}` (`cm-sim-xxxxxx`) | As for a device |
| Verification script | `cm-test-pub-{run_id}`, `cm-test-sub-{run_id}` | Clean session |
| Pytest integration tests | `pytest-{name}-{8 hex}` | Clean session |

Client IDs must be unique. Mosquitto disconnects an existing client when another connects with the same ID.

## 5. Backend subscriptions (PLANNED — Phase 2)

The backend subscribes with single-level wildcards only:

```
cardiomon/v1/devices/+/ecg
cardiomon/v1/devices/+/vitals
cardiomon/v1/devices/+/backfill/+
cardiomon/v1/devices/+/status
cardiomon/v1/devices/+/heartbeat
```

The `device_id` is taken from the topic and must equal the `device_id` inside the payload. With authentication enabled (Phase 3), it must also equal the authenticated MQTT username. Messages from devices that are unknown, unassigned or decommissioned are rejected and counted in the ingestion metrics. They are never stored as patient data.

## 6. Payload rules

* UTF-8 JSON objects with a mandatory `schema` field (e.g. `"cardiomon.vitals.v1"`). Unknown schemas are rejected.
* The payload is the only source of measurement time. Broker arrival time is recorded separately as `received_at`.
* `max_packet_size` is 1 MiB at the broker. A 1 s, 250 Hz ECG packet is about 1.3 KB of JSON.
* Validation is performed by the backend with Pydantic models generated from the data contracts. Invalid messages are logged with a reason code and discarded. They are never partially stored.

## 7. Security model

| Environment | Listener | Authentication | Encryption | Status |
|---|---|---|---|---|
| Local development (Phase 1–2) | `127.0.0.1:1883` | Anonymous, but **loopback only** | None (traffic never leaves the Mac) | **Implemented and verified.** A LAN connection attempt to port 1883 was refused |
| Device integration (Phase 3) | `127.0.0.1:1883` (backend) and `<LAN IP>:8883` (ESP32) | Username/password per client, `allow_anonymous false` | TLS 1.2+ on 8883 with a development CA | **Template only:** `infrastructure/mqtt/mosquitto.device.conf.example` and `acl.example`. Syntax validated with throwaway credentials in Phase 1 |

* **ACL (deny by default).** A device may publish only under `cardiomon/v1/devices/{its own username}/...` and may read only its own `commands/#` (Mosquitto `%u` pattern). The backend may read all device topics and write commands.
* The broker must **never** be port-forwarded or exposed to the internet. A cloud deployment would need a managed broker with TLS, per-device credentials and network policies. This is outside the scope of the prototype (see research limitations).
* Device credentials are provisioned per device, are never committed to Git and can be revoked individually. See `infrastructure/mqtt/README.md`.

## 8. Verification evidence (Phase 1)

* `mosquitto --test-config` succeeds for `mosquitto.dev.conf`.
* A CLI publish–subscribe test (`mosquitto_pub` / `mosquitto_sub`, QoS 1) and the scripted round-trip test (`scripts/mqtt_pubsub_test.py`) were executed. Results are recorded in `documentation/testing/phase1-testing-report.md` and `documentation/evidence/phase1/`.

## 9. Phase 7 implementation notes (simulator + firmware source)

Phase 7 exercised the MQTT path with the Python simulator and the dedicated backend subscriber. Firmware source exists but was not hardware-verified.

### 9.1 Implemented producer/consumer path

| Component | Role | Status |
|---|---|---|
| `wearable/simulator/` (paho-mqtt) | Publishes contract-shaped vitals/heartbeat/status/ecg/backfill messages to local broker | Implemented and exercised in local demo |
| `backend/mqtt_ingest.py` | Dedicated subscriber; validates topic/payload identity; bounded queue + single DB worker; persists telemetry/ECG packets | Implemented |
| `wearable/firmware/src/mqtt_client.cpp` (PubSubClient) | ESP32 MQTT source for status/heartbeat/vitals/ecg | Source present; compile/upload/hardware NOT executed |

### 9.2 Topic/payload identity and dedupe rules

- Topic pattern accepted by subscriber: `cardiomon/v1/devices/{device_id}/(vitals|heartbeat|status|ecg|backfill/(vitals|ecg))`.
- `device_id` must match `^cm-(?:esp32|sim)-[0-9a-f]{6}$` and payload `device_id` must equal the topic device id; mismatches are rejected.
- Backend persistence identity is `(device_id, boot_id, stream, seq)`. Duplicates are ignored safely (idempotent ingest / no duplicate ECG row for same identity).
- Simulator backfill replay preserves original identities and publishes vitals replay to `.../backfill/vitals` with `delivery_mode=backfill`.

### 9.3 QoS / retained / LWT differences (observed)

| Behaviour | Python simulator (paho-mqtt) | ESP32 firmware source (PubSubClient) | Backend subscriber |
|---|---|---|---|
| Publish QoS | QoS 1 (`qos=1`, waits for publish) | QoS 0 publishes (PubSubClient code path) | Subscribes with QoS 1 |
| Status retained | Yes (`.../status`, retained) | Yes (`.../status`, retained) | Handles status stream |
| LWT | Yes, retained offline status with identity (`reason=last_will`) set before connect | Yes, retained offline status with identity (`reason=last_will`) configured in connect | N/A (consumer) |
| Backfill | Yes, local JSONL buffer; replay after interruption | SD buffer code present; hardware behaviour not verified | Accepts `backfill/*` and dedupes |

MQTT QoS 1 is at-least-once delivery, not a database transaction. The backend identity/dedupe rule remains the persistence safety net for both simulator and firmware-originated messages.

### 9.4 Inference boundary (important)

- The MQTT subscriber persists ECG packets and telemetry; it **does not run AI inference** in callbacks or in the worker.
- Raw ADC-count ECG payloads from firmware (`unit: "adc_counts"`) are labelled as not inference input. The frozen ML path requires calibrated mV ECG and is triggered explicitly via `POST /api/v1/ecg/<recording_id>/infer`.
- The demonstrated genuine inference path is: real PTB-XL calibrated mV replay persisted by MQTT ingest -> explicit stored-ECG inference endpoint -> frozen Phase 3/4 pipeline.
