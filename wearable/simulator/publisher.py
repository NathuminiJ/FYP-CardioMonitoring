from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt

from backend.services.ecg import load_ptbxl_replay_window

from .buffer import BufferedMessage, OfflineBuffer
from .config import SimulatorConfig
from .payloads import (
    backfill_vitals_topic,
    ecg_payload,
    ecg_topic,
    heartbeat_payload,
    heartbeat_topic,
    now_ms,
    status_payload,
    status_topic,
    vitals_payload,
    vitals_topic,
)
from .scenarios import build_scenario


@dataclass
class PublishEvidence:
    topic: str
    seq: int | None
    boot_id: int | None
    published_at_ms: int
    mode: str
    ok: bool

    def to_json(self) -> str:
        return json.dumps(self.__dict__, ensure_ascii=True)


class Simulator:
    def __init__(self, config: SimulatorConfig):
        self.config = config
        self.config.validate()
        self.buffer = OfflineBuffer(config.buffer_path)
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"cardiomon-{config.device_id}-{config.boot_id}",
            clean_session=True,
        )
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self._connected = False
        self._evidence_path = Path(config.evidence_out) if config.evidence_out else None
        if self._evidence_path:
            self._evidence_path.parent.mkdir(parents=True, exist_ok=True)
            # Each simulator run owns its evidence file; never mix runs.
            self._evidence_path.write_text("", encoding="utf-8")
        self._seq = {"vitals": 0, "heartbeat": 0, "status": 0, "ecg": 0}

    def _next_seq(self, stream: str) -> int:
        self._seq[stream] += 1
        return self._seq[stream]

    def _on_connect(self, _client: Any, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any = None) -> None:
        rc = int(getattr(reason_code, "value", reason_code))
        self._connected = rc == 0
        state = "connected" if self._connected else f"connect_failed(rc={rc})"
        print(
            f"[mqtt] {state} broker={self.config.broker_host}:{self.config.broker_port} device={self.config.device_id}"
        )

    def _on_disconnect(
        self, _client: Any, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any = None
    ) -> None:
        rc = int(getattr(reason_code, "value", reason_code))
        self._connected = False
        if rc != 0:
            print(f"[mqtt] disconnected rc={rc}; paho will not auto-reconnect in this simple demo client")

    def connect(self) -> None:
        # LWT: retained offline status with preserved identity
        will = status_payload(
            device_id=self.config.device_id,
            boot_id=self.config.boot_id,
            seq=0,
            state="offline",
            reason="last_will",
            firmware_version=self.config.firmware_version,
        )
        self.client.will_set(status_topic(self.config.device_id), json.dumps(will), qos=1, retain=True)
        password = self.config.mqtt_password()
        if self.config.mqtt_username:
            self.client.username_pw_set(self.config.mqtt_username, password)
        self.client.connect(self.config.broker_host, self.config.broker_port, keepalive=30)
        self.client.loop_start()
        deadline = time.time() + 5
        while time.time() < deadline and not self._connected:
            time.sleep(0.05)

    def close(self) -> None:
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception as exc:  # noqa: BLE001
            print(f"[mqtt] close warning: {exc}")

    def _publish(self, *, topic: str, payload: dict[str, Any], retain: bool = False, mode: str = "live") -> bool:
        published_at_ms = now_ms()
        info = self.client.publish(topic, json.dumps(payload, ensure_ascii=True), qos=1, retain=retain)
        ok = int(getattr(info, "rc", 1)) == 0
        if ok:
            try:
                info.wait_for_publish(timeout=5)
            except Exception:  # noqa: BLE001
                ok = False
        record = PublishEvidence(
            topic=topic,
            seq=payload.get("seq"),
            boot_id=payload.get("boot_id"),
            published_at_ms=published_at_ms,
            mode=mode,
            ok=ok,
        )
        if self._evidence_path:
            with self._evidence_path.open("a", encoding="utf-8") as fh:
                fh.write(record.to_json() + "\n")
        print(f"[publish] ok={ok} mode={mode} topic={topic} seq={payload.get('seq')} boot_id={payload.get('boot_id')}")
        return ok

    def _buffer_or_publish(
        self, *, topic: str, payload: dict[str, Any], retain: bool = False, network_online: bool
    ) -> None:
        if network_online:
            ok = self._publish(topic=topic, payload=payload, retain=retain, mode="live")
            if not ok:
                self.buffer.append(
                    BufferedMessage(topic=topic, payload=payload, queued_at_ms=now_ms(), reason="publish_failed")
                )
                print(f"[buffer] queued after publish failure topic={topic} seq={payload.get('seq')}")
        else:
            self.buffer.append(
                BufferedMessage(
                    topic=topic, payload=payload, queued_at_ms=now_ms(), reason="simulated_network_interruption"
                )
            )
            print(f"[buffer] queued offline topic={topic} seq={payload.get('seq')}")

    def publish_status(self, *, state: str, reason: str, network_online: bool = True) -> None:
        seq = self._next_seq("status")
        payload = status_payload(
            device_id=self.config.device_id,
            boot_id=self.config.boot_id,
            seq=seq,
            state=state,
            reason=reason,
            firmware_version=self.config.firmware_version,
        )
        if network_online:
            ok = self._publish(topic=status_topic(self.config.device_id), payload=payload, retain=True, mode="live")
            if not ok:
                self.buffer.append(
                    BufferedMessage(
                        topic=status_topic(self.config.device_id),
                        payload=payload,
                        queued_at_ms=now_ms(),
                        reason="publish_failed",
                    )
                )
        else:
            self.buffer.append(
                BufferedMessage(
                    topic=status_topic(self.config.device_id),
                    payload=payload,
                    queued_at_ms=now_ms(),
                    reason="simulated_network_interruption",
                )
            )

    def replay_buffer(self) -> int:
        messages = self.buffer.load()
        if not messages:
            print("[buffer] empty")
            return 0
        acked: set[str] = set()
        for msg in messages:
            topic = msg.topic
            if topic.endswith("/vitals"):
                topic = backfill_vitals_topic(self.config.device_id)
                msg.payload["delivery_mode"] = "backfill"
            ok = self._publish(topic=topic, payload=msg.payload, retain=topic.endswith("/status"), mode="backfill")
            if ok:
                acked.add(msg.identity)
            time.sleep(0.05)
        self.buffer.clear_after_ack(acked)
        print(f"[buffer] replayed={len(acked)} remaining={len(self.buffer)}")
        return len(acked)

    def run(self) -> dict[str, Any]:
        steps = build_scenario(
            self.config.scenario,
            seed=self.config.seed,
            ecg_id=self.config.ecg_id,
            iterations=self.config.iterations,
        )
        if self.config.once:
            steps = steps[:1]
        self.connect()
        self.publish_status(state="online", reason="connected", network_online=True)
        published = 0
        ecg_published = 0
        started = time.time()
        try:
            for index, step in enumerate(steps, start=1):
                if self.config.duration_s is not None and (time.time() - started) >= self.config.duration_s:
                    break
                print(f"[step {index}/{len(steps)}] {step.name}: {step.note}")

                if step.status:
                    self.publish_status(
                        state=step.status["state"], reason=step.status["reason"], network_online=step.network_online
                    )

                if step.emit_vitals:
                    seq = self._next_seq("vitals")
                    vitals = vitals_payload(
                        device_id=self.config.device_id,
                        boot_id=self.config.boot_id,
                        seq=seq,
                        window_start_ms=now_ms() - int(self.config.interval_s * 1000),
                        **step.vitals,
                    )
                    self._buffer_or_publish(
                        topic=vitals_topic(self.config.device_id), payload=vitals, network_online=step.network_online
                    )
                    published += 1

                if step.emit_heartbeat:
                    seq = self._next_seq("heartbeat")
                    hb = heartbeat_payload(
                        device_id=self.config.device_id,
                        boot_id=self.config.boot_id,
                        seq=seq,
                        firmware_version=self.config.firmware_version,
                    )
                    self._buffer_or_publish(
                        topic=heartbeat_topic(self.config.device_id), payload=hb, network_online=step.network_online
                    )
                    published += 1

                if step.emit_ecg:
                    seq = self._next_seq("ecg")
                    print(
                        f"[ecg] loading real PTB-XL ecg_id={self.config.ecg_id} "
                        "via backend.services.ecg.load_ptbxl_replay_window"
                    )
                    ecg_window = load_ptbxl_replay_window(self.config.ecg_id)
                    print(
                        f"[ecg] loaded ecg_id={ecg_window['ecg_id']} file={ecg_window['filename_lr']} "
                        f"fs={ecg_window['fs_hz']} n={ecg_window['n_samples']} "
                        f"leads={len(ecg_window['leads'])} unit={ecg_window['units']}"
                    )
                    ecg = ecg_payload(
                        device_id=self.config.device_id,
                        boot_id=self.config.boot_id,
                        seq=seq,
                        ecg_id=self.config.ecg_id,
                        signal_quality=step.vitals.get("signal_quality", "good"),
                    )
                    topic = ecg_topic(self.config.device_id)
                    if step.network_online:
                        ok = self._publish(topic=topic, payload=ecg, retain=False, mode="live")
                        if not ok:
                            self.buffer.append(
                                BufferedMessage(
                                    topic=topic, payload=ecg, queued_at_ms=now_ms(), reason="publish_failed"
                                )
                            )
                    else:
                        self.buffer.append(
                            BufferedMessage(
                                topic=topic,
                                payload=ecg,
                                queued_at_ms=now_ms(),
                                reason="simulated_network_interruption",
                            )
                        )
                    ecg_published += 1
                    published += 1

                if step.network_online and len(self.buffer):
                    self.replay_buffer()

                if index < len(steps):
                    time.sleep(step.wait_s if step.wait_s is not None else self.config.interval_s)

            self.publish_status(state="online", reason="graceful_shutdown", network_online=True)
        finally:
            self.close()
        return {"published": published, "ecg_published": ecg_published, "buffer_remaining": len(self.buffer)}
