from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

DEVICE_RE = re.compile(r"^cm-(esp32|sim)-[0-9a-f]{6}$")
SCENARIOS = ("A", "B", "C", "D", "E", "F", "G")


@dataclass
class SimulatorConfig:
    device_id: str = "cm-sim-000001"
    boot_id: int = 1
    interval_s: float = 2.0
    iterations: int | None = None
    duration_s: float | None = None
    scenario: str = "A"
    ecg_id: int = 3
    seed: int = 7
    broker_host: str = "127.0.0.1"
    broker_port: int = 1883
    qos_vitals: int = 1
    qos_status: int = 1
    firmware_version: str = "sim-0.1.0"
    buffer_path: str = ".tmp/simulator_buffer.jsonl"
    evidence_out: str | None = None
    replay_buffer: bool = False
    once: bool = False
    # Never store real credentials in tracked config. Local anonymous broker is default.
    mqtt_username: str | None = None
    mqtt_password_env: str | None = None

    def validate(self) -> None:
        if not DEVICE_RE.match(self.device_id):
            raise ValueError(f"device_id must match {DEVICE_RE.pattern}")
        if self.boot_id < 0:
            raise ValueError("boot_id must be >= 0")
        if not (0.2 <= self.interval_s <= 60):
            raise ValueError("interval_s must be between 0.2 and 60")
        self.scenario = self.scenario.upper()
        if self.scenario not in SCENARIOS:
            raise ValueError(f"scenario must be one of {SCENARIOS}")
        if self.iterations is not None and self.iterations < 1:
            raise ValueError("iterations must be >= 1")
        if self.duration_s is not None and self.duration_s <= 0:
            raise ValueError("duration_s must be > 0")
        if not (1 <= self.ecg_id <= 99999):
            raise ValueError("ecg_id must be a positive PTB-XL record id")
        if self.broker_port <= 0:
            raise ValueError("broker_port must be positive")

    def mqtt_password(self) -> str | None:
        if self.mqtt_password_env:
            return os.getenv(self.mqtt_password_env)
        return None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SimulatorConfig:
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in data.items() if k in known}
        cfg = cls(**filtered)
        cfg.validate()
        return cfg

    @classmethod
    def from_json_file(cls, path: str | Path) -> SimulatorConfig:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("config file must contain a JSON object")
        return cls.from_dict(data)

    @classmethod
    def from_args(cls, args: Any) -> SimulatorConfig:
        base: dict[str, Any] = {}
        config_path = getattr(args, "config", None)
        if config_path:
            base = json.loads(Path(config_path).read_text(encoding="utf-8"))
        mapping = {
            "device": "device_id",
            "boot_id": "boot_id",
            "interval": "interval_s",
            "iterations": "iterations",
            "duration": "duration_s",
            "scenario": "scenario",
            "ecg_id": "ecg_id",
            "seed": "seed",
            "broker_host": "broker_host",
            "broker_port": "broker_port",
            "firmware_version": "firmware_version",
            "buffer_path": "buffer_path",
            "evidence_out": "evidence_out",
            "replay_buffer": "replay_buffer",
            "once": "once",
        }
        for arg_name, field in mapping.items():
            value = getattr(args, arg_name, None)
            if value is not None:
                base[field] = value
        # env overrides (no secrets in files)
        base["broker_host"] = os.getenv("MQTT_HOST", base.get("broker_host", "127.0.0.1"))
        base["broker_port"] = int(os.getenv("MQTT_PORT", str(base.get("broker_port", 1883))))
        return cls.from_dict(base)
