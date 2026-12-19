"""Phase 7 wearable simulator contract tests (software only, no broker required)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from wearable.simulator.buffer import BufferedMessage, OfflineBuffer
from wearable.simulator.config import SimulatorConfig
from wearable.simulator.payloads import ecg_payload, vitals_payload
from wearable.simulator.scenarios import SCENARIO_DESCRIPTIONS, build_scenario


class _PublishInfo:
    rc = 0

    def wait_for_publish(self, timeout: float = 5) -> bool:  # noqa: ARG002
        return True


class _FakeMqttClient:
    """Minimal in-memory paho stand-in to exercise the publisher without a broker."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:  # noqa: ARG002
        self.on_connect: Any = None
        self.on_disconnect: Any = None
        self.published: list[tuple[str, dict[str, Any]]] = []
        self.will: tuple[str, str] | None = None

    def will_set(self, topic: str, payload: str, qos: int, retain: bool) -> None:  # noqa: ARG002
        self.will = (topic, payload)

    def username_pw_set(self, username: str, password: str | None) -> None:  # noqa: ARG002
        return None

    def connect(self, host: str, port: int, keepalive: int) -> None:  # noqa: ARG002
        if self.on_connect:
            self.on_connect(self, None, None, 0, None)

    def loop_start(self) -> None:
        return None

    def loop_stop(self) -> None:
        return None

    def disconnect(self) -> None:
        return None

    def publish(self, topic: str, payload: str, qos: int, retain: bool) -> _PublishInfo:  # noqa: ARG002
        self.published.append((topic, json.loads(payload)))
        return _PublishInfo()


def test_config_validation_and_device_identity() -> None:
    cfg = SimulatorConfig()
    cfg.validate()
    assert cfg.device_id == "cm-sim-000001"
    with pytest.raises(ValueError, match="device_id must match"):
        SimulatorConfig(device_id="not-a-device").validate()
    with pytest.raises(ValueError, match="scenario must be one of"):
        SimulatorConfig(scenario="Z").validate()


def test_vitals_payload_keeps_null_and_zero_distinct() -> None:
    kwargs = dict(
        device_id="cm-sim-000001",
        boot_id=1,
        seq=1,
        window_start_ms=1000,
        activity_class="rest",
        signal_quality="good",
        sensor_availability={"heart_rate": True, "spo2": True},
    )
    missing = vitals_payload(
        **kwargs,
        heart_rate_bpm=None,
        spo2_percent=None,
        skin_temperature_c=None,
        movement_index=0.0,
        battery_percent=0.0,
    )
    assert missing["heart_rate"]["value"] is None
    assert missing["heart_rate"]["missing_reason"] == "sensor_disconnected"
    assert missing["activity"]["movement_index"]["value"] == 0.0
    assert "missing_reason" not in missing["activity"]["movement_index"]
    assert missing["signal_quality"]["battery_percent"] == 0.0
    assert missing["data_origin"] == "simulated"


def test_ecg_payload_is_real_calibrated_ptbxl_replay() -> None:
    payload = ecg_payload(device_id="cm-sim-000001", boot_id=1, seq=1, ecg_id=3)
    assert payload["schema"] == "cardiomon.ecg.v1"
    assert payload["fs_hz"] == 100
    assert payload["n_samples"] == 1000
    assert len(payload["samples"]) == 1000
    assert len(payload["samples"][0]) == 12
    assert payload["unit"] == "mV"
    assert payload["primary_lead"] == "II"
    assert payload["data_origin"] == "public_dataset"
    assert payload["source_ref"]["ecg_id"] == 3
    assert "REAL_PTBXL" in payload["label"]


def test_all_scenarios_are_deterministic_and_labelled() -> None:
    for scenario in SCENARIO_DESCRIPTIONS:
        first = build_scenario(scenario, seed=7, ecg_id=17, iterations=3)
        second = build_scenario(scenario, seed=7, ecg_id=17, iterations=3)
        assert [step.vitals for step in first] == [step.vitals for step in second]
        assert first
        for step in first:
            assert step.vitals["data_origin"] == "simulated"
    degraded = build_scenario("D", seed=7, ecg_id=3, iterations=2)
    assert all(step.vitals["spo2_percent"] is None for step in degraded)
    assert all(step.vitals["sensor_availability"]["spo2"] is False for step in degraded)
    interrupted = build_scenario("E", seed=7, ecg_id=3, iterations=6)
    assert sum(not step.network_online for step in interrupted) == 2


def test_offline_buffer_preserves_identity_and_clears_only_acked(tmp_path: Any) -> None:
    buffer = OfflineBuffer(tmp_path / "buffer.jsonl")
    first = BufferedMessage(
        topic="cardiomon/v1/devices/cm-sim-000001/vitals",
        payload={"device_id": "cm-sim-000001", "boot_id": 1, "seq": 1},
        queued_at_ms=100,
        reason="simulated_network_interruption",
    )
    second = BufferedMessage(
        topic="cardiomon/v1/devices/cm-sim-000001/vitals",
        payload={"device_id": "cm-sim-000001", "boot_id": 1, "seq": 2},
        queued_at_ms=200,
        reason="simulated_network_interruption",
    )
    buffer.append(first)
    buffer.append(second)
    assert len(buffer) == 2
    assert first.identity == "cm-sim-000001:1:vitals:1"
    buffer.clear_after_ack({first.identity})
    assert [message.identity for message in buffer.load()] == [second.identity]


def test_scenario_e_publishes_backfill_with_preserved_identity(tmp_path: Any, monkeypatch: Any) -> None:
    import wearable.simulator.publisher as publisher_module

    monkeypatch.setattr(publisher_module.mqtt, "Client", _FakeMqttClient)
    client = _FakeMqttClient()
    monkeypatch.setattr(
        publisher_module.mqtt,
        "Client",
        lambda *args, **kwargs: client,  # noqa: ARG005
    )
    cfg = SimulatorConfig(
        device_id="cm-sim-000001",
        boot_id=77,
        scenario="E",
        interval_s=0.2,
        iterations=6,
        buffer_path=str(tmp_path / "buffer.jsonl"),
    )
    sim = publisher_module.Simulator(cfg)
    result = sim.run()
    assert result["buffer_remaining"] == 0
    backfill = [(topic, body) for topic, body in client.published if "/backfill/" in topic]
    assert backfill
    assert all(body["boot_id"] == 77 and body["delivery_mode"] == "backfill" for _, body in backfill)
    assert len({body["seq"] for _, body in backfill if body.get("schema") == "cardiomon.vitals.v1"}) == len(backfill)
