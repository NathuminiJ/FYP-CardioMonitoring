from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class BufferedMessage:
    topic: str
    payload: dict[str, Any]
    queued_at_ms: int
    reason: str

    @property
    def identity(self) -> str:
        p = self.payload
        return f"{p.get('device_id')}:{p.get('boot_id')}:{self.topic.rsplit('/', 1)[-1]}:{p.get('seq')}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BufferedMessage:
        return cls(
            topic=str(data["topic"]),
            payload=dict(data["payload"]),
            queued_at_ms=int(data["queued_at_ms"]),
            reason=str(data.get("reason") or "buffered"),
        )


class OfflineBuffer:
    """JSONL offline buffer preserving full MQTT message identity.

    Messages are removed only after the caller confirms successful replay publish.
    QoS 1 PUBACK is not the same as confirmed backend DB persistence; the backend's
    idempotent ``(device_id, boot_id, stream, seq)`` key is the dedupe safety net.
    """

    def __init__(self, path: str | Path, max_messages: int = 5000):
        self.path = Path(path)
        self.max_messages = max_messages
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, message: BufferedMessage) -> None:
        records = self.load()
        records.append(message)
        if len(records) > self.max_messages:
            records = records[-self.max_messages :]
        self._write(records)

    def load(self) -> list[BufferedMessage]:
        if not self.path.exists():
            return []
        rows: list[BufferedMessage] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rows.append(BufferedMessage.from_dict(json.loads(line)))
        return rows

    def clear_after_ack(self, identities: set[str]) -> None:
        remaining = [m for m in self.load() if m.identity not in identities]
        self._write(remaining)

    def _write(self, messages: list[BufferedMessage]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            "".join(json.dumps(m.to_dict(), ensure_ascii=True) + "\n" for m in messages),
            encoding="utf-8",
        )
        tmp.replace(self.path)

    def __len__(self) -> int:
        return len(self.load())
