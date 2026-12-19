from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from backend.services.ecg import load_ptbxl_replay_window

VITALS_SCHEMA = "cardiomon.vitals.v1"
ECG_SCHEMA = "cardiomon.ecg.v1"
HEARTBEAT_SCHEMA = "cardiomon.heartbeat.v1"
STATUS_SCHEMA = "cardiomon.status.v1"


def now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def _measurement(
    value: float | int | None,
    unit: str,
    method: str,
    *,
    missing_reason: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"value": value, "unit": unit, "method": method}
    if missing_reason is not None:
        payload["missing_reason"] = missing_reason
    return payload


def vitals_payload(
    *,
    device_id: str,
    boot_id: int,
    seq: int,
    window_start_ms: int,
    heart_rate_bpm: float | None,
    spo2_percent: float | None,
    skin_temperature_c: float | None,
    movement_index: float | None,
    activity_class: str,
    battery_percent: float | None,
    signal_quality: str,
    sensor_availability: dict[str, bool],
    data_origin: str = "simulated",
    delivery_mode: str = "live",
    firmware_version: str = "sim-0.1.0",
    missing_reasons: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a C4-compatible vitals payload.

    Missing values remain ``null`` with explicit ``missing_reason`` entries.
    Zero is preserved as a real reading (never treated as missing).
    """
    reasons = missing_reasons or {}
    hr_reason = reasons.get("heart_rate", "sensor_disconnected") if heart_rate_bpm is None else None
    spo2_reason = reasons.get("spo2", "sensor_disconnected") if spo2_percent is None else None
    temp_reason = reasons.get("skin_temperature", "sensor_absent") if skin_temperature_c is None else None
    movement_reason = reasons.get("movement_index", "sensor_unavailable") if movement_index is None else None
    return {
        "schema": VITALS_SCHEMA,
        "device_id": device_id,
        "boot_id": boot_id,
        "seq": seq,
        "window_start_ms": window_start_ms,
        "window_s": 5,
        "time_source": "simulated_clock",
        "heart_rate": _measurement(heart_rate_bpm, "bpm", "simulated_ppg_ecg", missing_reason=hr_reason),
        "pulse_rate": _measurement(heart_rate_bpm, "bpm", "simulated_ppg", missing_reason=hr_reason),
        "spo2": _measurement(spo2_percent, "percent", "simulated_max30102", missing_reason=spo2_reason),
        "skin_temperature": _measurement(skin_temperature_c, "degC", "simulated_ds18b20", missing_reason=temp_reason),
        "activity": {
            "class": activity_class,
            "movement_index": _measurement(
                movement_index, "milli_g", "simulated_mpu6050", missing_reason=movement_reason
            ),
            "posture": "unknown",
            "method": "research_demo_rule",
        },
        "signal_quality": {
            "class": signal_quality,
            "battery_percent": battery_percent,
            "sensor_availability": sensor_availability,
            "label": "SIMULATED_TELEMETRY",
        },
        "data_origin": data_origin,
        "delivery_mode": delivery_mode,
        "firmware_version": firmware_version,
        "label": "SIMULATED_TELEMETRY",
    }


def heartbeat_payload(*, device_id: str, boot_id: int, seq: int, firmware_version: str = "sim-0.1.0") -> dict[str, Any]:
    return {
        "schema": HEARTBEAT_SCHEMA,
        "device_id": device_id,
        "boot_id": boot_id,
        "seq": seq,
        "uptime_ms": seq * 1000,
        "firmware_version": firmware_version,
        "data_origin": "simulated",
    }


def status_payload(
    *,
    device_id: str,
    boot_id: int,
    seq: int,
    state: str,
    reason: str,
    battery_percent: float | None = None,
    firmware_version: str = "sim-0.1.0",
) -> dict[str, Any]:
    return {
        "schema": STATUS_SCHEMA,
        "device_id": device_id,
        "boot_id": boot_id,
        "seq": seq,
        "state": state,
        "reason": reason,
        "battery_percent": battery_percent,
        "firmware_version": firmware_version,
        "data_origin": "simulated",
    }


def ecg_payload(
    *,
    device_id: str,
    boot_id: int,
    seq: int,
    ecg_id: int,
    signal_quality: str = "good",
    delivery_mode: str = "replay",
    firmware_version: str = "sim-0.1.0",
) -> dict[str, Any]:
    """Real PTB-XL ECG replay (public dataset), full 12-lead 100 Hz mV window.

    The sample array is taken from the frozen project loader and is never
    fabricated. ``primary_lead`` is II for the current wearable pathway.
    """
    replay = load_ptbxl_replay_window(ecg_id)
    return {
        "schema": ECG_SCHEMA,
        "device_id": device_id,
        "boot_id": boot_id,
        "seq": seq,
        "t0_ms": now_ms(),
        "fs_hz": replay["fs_hz"],
        "n_samples": replay["n_samples"],
        "samples": replay["samples_mv"],  # full 12-lead nested array (1000 x 12)
        "leads": replay["leads"],
        "primary_lead": "II",
        "unit": replay["units"],
        "quality": {"class": signal_quality, "label": "PUBLIC_PTBXL_REPLAY"},
        "data_origin": "public_dataset",
        "delivery_mode": delivery_mode,
        "source_ref": {"ecg_id": replay["ecg_id"], "filename_lr": replay["filename_lr"]},
        "firmware_version": firmware_version,
        "label": "REAL_PTBXL_ECG_REPLAY",
    }


def vitals_topic(device_id: str) -> str:
    return f"cardiomon/v1/devices/{device_id}/vitals"


def backfill_vitals_topic(device_id: str) -> str:
    return f"cardiomon/v1/devices/{device_id}/backfill/vitals"


def heartbeat_topic(device_id: str) -> str:
    return f"cardiomon/v1/devices/{device_id}/heartbeat"


def status_topic(device_id: str) -> str:
    return f"cardiomon/v1/devices/{device_id}/status"


def ecg_topic(device_id: str) -> str:
    return f"cardiomon/v1/devices/{device_id}/ecg"


def backfill_ecg_topic(device_id: str) -> str:
    return f"cardiomon/v1/devices/{device_id}/backfill/ecg"
