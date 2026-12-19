from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

SCENARIO_DESCRIPTIONS = {
    "A": "Stable monitoring: synthetic vitals, good quality, one real PTB-XL ECG replay.",
    "B": "Elevated experimental ECG score: stable synthetic vitals plus real PTB-XL ECG replay selected by --ecg-id.",
    "C": "High motion: simulated movement, poor ECG signal quality, no ECG inference from invalid input.",
    "D": "Sensor disconnection: missing SpO2/temperature with explicit missing_reason and sensor availability false.",
    "E": "Network interruption: buffer vitals during interruption, reconnect and backfill with preserved identities.",
    "F": "Low battery: declining battery in synthetic status context; no cardiovascular interpretation.",
    "G": "Recovery demonstration: disconnected/missing-sensor event then transitions to stable synthetic vitals.",
}


@dataclass
class ScenarioStep:
    name: str
    vitals: dict[str, Any]
    emit_vitals: bool = True
    emit_heartbeat: bool = True
    emit_ecg: bool = False
    network_online: bool = True
    status: dict[str, str] | None = None
    note: str = ""
    wait_s: float | None = None


def _base_vitals(rng: random.Random) -> dict[str, Any]:
    return {
        "heart_rate_bpm": round(72 + rng.uniform(-3, 3), 1),
        "spo2_percent": round(97 + rng.uniform(-0.5, 0.5), 1),
        "skin_temperature_c": round(36.6 + rng.uniform(-0.2, 0.2), 2),
        "movement_index": round(8 + rng.uniform(-2, 2), 2),
        "activity_class": "rest",
        "battery_percent": 88.0,
        "signal_quality": "good",
        "sensor_availability": {
            "heart_rate": True,
            "spo2": True,
            "skin_temperature": True,
            "movement_index": True,
        },
        "missing_reasons": {},
        "data_origin": "simulated",
        "delivery_mode": "live",
    }


def build_scenario(scenario: str, *, seed: int, ecg_id: int, iterations: int | None = None) -> list[ScenarioStep]:
    scenario = scenario.upper()
    if scenario not in SCENARIO_DESCRIPTIONS:
        raise ValueError(f"Unknown scenario {scenario!r}")
    rng = random.Random(seed)  # noqa: S311 - deterministic simulation, not cryptography
    base = _base_vitals(rng)
    steps: list[ScenarioStep] = []

    if scenario == "A":
        count = iterations or 6
        for i in range(count):
            row = {**base, "heart_rate_bpm": round(70 + rng.uniform(-2, 4), 1)}
            steps.append(ScenarioStep("stable", row, emit_ecg=(i == 1), note="stable synthetic telemetry"))
    elif scenario == "B":
        count = iterations or 4
        for i in range(count):
            row = {**base, "heart_rate_bpm": round(78 + rng.uniform(-2, 3), 1)}
            steps.append(
                ScenarioStep(
                    "elevated_ecg_replay",
                    row,
                    emit_ecg=(i == 0),
                    note=(
                        f"real PTB-XL ECG replay ecg_id={ecg_id} (public dataset); "
                        "model inference happens via backend API"
                    ),
                )
            )
    elif scenario == "C":
        count = iterations or 5
        for _ in range(count):
            row = {
                **base,
                "movement_index": round(180 + rng.uniform(-20, 40), 2),
                "activity_class": "moving",
                "signal_quality": "poor",
                "heart_rate_bpm": round(96 + rng.uniform(-6, 8), 1),
            }
            steps.append(
                ScenarioStep(
                    "high_motion",
                    row,
                    emit_ecg=False,
                    note="high motion / poor signal quality; no invalid-model inference",
                )
            )
    elif scenario == "D":
        count = iterations or 5
        for _ in range(count):
            row = {
                **base,
                "spo2_percent": None,
                "skin_temperature_c": None,
                "movement_index": round(10 + rng.uniform(-1, 1), 2),
                "signal_quality": "acceptable",
                "sensor_availability": {
                    "heart_rate": True,
                    "spo2": False,
                    "skin_temperature": False,
                    "movement_index": True,
                },
                "missing_reasons": {
                    "spo2": "sensor_disconnected",
                    "skin_temperature": "sensor_absent",
                },
            }
            steps.append(
                ScenarioStep(
                    "sensor_disconnection",
                    row,
                    note="explicit missing sensors; no fabricated values",
                )
            )
    elif scenario == "E":
        count = iterations or 6
        for i in range(count):
            offline = i in {2, 3}
            row = {**base, "heart_rate_bpm": round(74 + i, 1), "delivery_mode": "live"}
            status = None
            if i == 2:
                status = {"state": "offline", "reason": "simulated_network_interruption"}
            if i == 4:
                status = {"state": "online", "reason": "reconnected"}
            steps.append(
                ScenarioStep(
                    "network_interruption",
                    row,
                    network_online=not offline,
                    status=status,
                    note="buffer during interruption then replay preserved identities",
                )
            )
    elif scenario == "F":
        count = iterations or 6
        for i in range(count):
            battery = max(6.0, 20.0 - (i * 3.0))
            row = {**base, "battery_percent": battery}
            steps.append(
                ScenarioStep(
                    "low_battery",
                    row,
                    note="simulated declining battery; device maintenance event only",
                )
            )
    elif scenario == "G":
        count = iterations or 6
        for i in range(count):
            if i < 2:
                row = {
                    **base,
                    "spo2_percent": None,
                    "signal_quality": "poor",
                    "sensor_availability": {
                        "heart_rate": True,
                        "spo2": False,
                        "skin_temperature": True,
                        "movement_index": True,
                    },
                    "missing_reasons": {"spo2": "sensor_disconnected"},
                }
                steps.append(ScenarioStep("degraded", row, note="monitoring event context (synthetic)"))
            else:
                row = {**base, "signal_quality": "good"}
                steps.append(
                    ScenarioStep(
                        "stable_recovery_demo",
                        row,
                        note="returns to stable demo state; no clinical recovery claim",
                    )
                )
    else:  # pragma: no cover
        raise ValueError(scenario)
    return steps
