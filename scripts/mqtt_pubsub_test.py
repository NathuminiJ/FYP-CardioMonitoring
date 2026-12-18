#!/usr/bin/env python3
"""MQTT publish-subscribe round-trip verification against the local broker.

Subscribes to a unique test topic, publishes N JSON messages at the requested
QoS, and checks that every message is received intact and in order. Latency is
measured on this machine (loopback) and describes the broker set-up only; it is
not an end-to-end wearable latency measurement.

    .venv/bin/python scripts/mqtt_pubsub_test.py --count 20 --qos 1 \
        --output documentation/evidence/phase1/mqtt_pubsub_result.json
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import platform
import statistics
import sys
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import paho.mqtt.client as mqtt

TOPIC_PREFIX = "cardiomon/v1/system/test"


def run(host: str, port: int, count: int, qos: int, timeout: float) -> dict:
    run_id = uuid.uuid4().hex[:12]
    topic = f"{TOPIC_PREFIX}/{run_id}"
    received: list[tuple[float, dict]] = []
    subscribed = threading.Event()
    all_received = threading.Event()

    def on_subscribe(client, userdata, mid, reason_codes, properties):
        subscribed.set()

    def on_message(client, userdata, message):
        received.append((time.perf_counter(), json.loads(message.payload)))
        if len(received) >= count:
            all_received.set()

    subscriber = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"cm-test-sub-{run_id}")
    subscriber.on_subscribe = on_subscribe
    subscriber.on_message = on_message
    publisher = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"cm-test-pub-{run_id}")

    subscriber.connect(host, port, keepalive=30)
    subscriber.loop_start()
    publisher.connect(host, port, keepalive=30)
    publisher.loop_start()
    try:
        subscriber.subscribe(topic, qos=qos)
        if not subscribed.wait(timeout):
            raise TimeoutError("Subscription was not acknowledged by the broker")
        sent_at: dict[int, float] = {}
        for seq in range(count):
            payload = {"run_id": run_id, "seq": seq, "sent_at": datetime.now(UTC).isoformat()}
            sent_at[seq] = time.perf_counter()
            publisher.publish(topic, json.dumps(payload), qos=qos).wait_for_publish(timeout)
        all_received.wait(timeout)
    finally:
        publisher.loop_stop()
        publisher.disconnect()
        subscriber.loop_stop()
        subscriber.disconnect()

    sequences = [payload["seq"] for _, payload in received]
    latencies = [(t - sent_at[p["seq"]]) * 1000 for t, p in received if p.get("run_id") == run_id]
    passed = sequences == list(range(count))
    return {
        "test": "mqtt_publish_subscribe_round_trip",
        "executed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "broker": f"{host}:{port}",
        "topic": topic,
        "qos": qos,
        "messages_published": count,
        "messages_received": len(received),
        "in_order_and_complete": passed,
        "latency_ms": {
            "min": round(min(latencies), 3) if latencies else None,
            "median": round(statistics.median(latencies), 3) if latencies else None,
            "max": round(max(latencies), 3) if latencies else None,
        },
        "environment": {"python": platform.python_version(), "paho_mqtt": importlib.metadata.version("paho-mqtt")},
        "note": "Loopback broker verification only; not a wearable end-to-end latency measurement.",
        "passed": passed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--qos", type=int, choices=(0, 1, 2), default=1)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--output", type=Path, help="Optional JSON file for the result")
    args = parser.parse_args()

    try:
        result = run(args.host, args.port, args.count, args.qos, args.timeout)
    except (OSError, TimeoutError) as exc:
        print(f"[FAIL] MQTT round trip failed: {exc}. Is the broker running? (scripts/start_mqtt.sh)", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    status = "[ OK ] " if result["passed"] else "[FAIL] "
    print(f"{status}{result['messages_received']}/{args.count} messages received")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
