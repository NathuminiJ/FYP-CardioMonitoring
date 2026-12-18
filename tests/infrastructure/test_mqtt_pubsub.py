"""Integration test: publish/subscribe round trip through the local Mosquitto broker.

Skipped (not failed) when the broker is not running, so unit-test runs stay
independent of local services. Start it with ``scripts/start_mqtt.sh``.
"""

from __future__ import annotations

import json
import socket
import threading
import uuid

import pytest

mqtt = pytest.importorskip("paho.mqtt.client")

BROKER = ("127.0.0.1", 1883)
# Test traffic stays in the system/test tree so it can never be mistaken for device telemetry.
TEST_TOPIC_PREFIX = "cardiomon/v1/system/test"
pytestmark = pytest.mark.integration


def _broker_available() -> bool:
    try:
        with socket.create_connection(BROKER, timeout=0.5):
            return True
    except OSError:
        return False


@pytest.fixture(scope="module", autouse=True)
def _require_broker():
    if not _broker_available():
        pytest.skip(f"MQTT broker not reachable on {BROKER[0]}:{BROKER[1]} (run scripts/start_mqtt.sh)")


def _client(name: str):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"pytest-{name}-{uuid.uuid4().hex[:8]}")
    client.connect(*BROKER, keepalive=15)
    client.loop_start()
    return client


@pytest.mark.parametrize("qos", [0, 1])
def test_round_trip_delivers_exact_payload(qos):
    topic = f"{TEST_TOPIC_PREFIX}/pytest-{uuid.uuid4().hex[:12]}"
    payload = {"test": "round_trip", "seq": 1, "value": 72, "unit": "bpm", "data_origin": "test"}
    received: list[tuple[str, dict]] = []
    subscribed, delivered = threading.Event(), threading.Event()

    subscriber = _client("sub")
    subscriber.on_subscribe = lambda client, userdata, mid, codes, props: subscribed.set()

    def on_message(client, userdata, message):
        received.append((message.topic, json.loads(message.payload)))
        delivered.set()

    subscriber.on_message = on_message
    publisher = _client("pub")
    try:
        subscriber.subscribe(topic, qos=qos)
        assert subscribed.wait(5), "broker did not acknowledge the subscription"
        publisher.publish(topic, json.dumps(payload), qos=qos).wait_for_publish(5)
        assert delivered.wait(5), "message was not delivered"
    finally:
        for client in (publisher, subscriber):
            client.loop_stop()
            client.disconnect()

    assert received == [(topic, payload)]


def test_retained_status_message_is_delivered_to_late_subscriber():
    topic = f"{TEST_TOPIC_PREFIX}/pytest-{uuid.uuid4().hex[:12]}/status"
    status = {"state": "online", "reason": "connected", "data_origin": "test"}
    publisher = _client("status-pub")
    try:
        publisher.publish(topic, json.dumps(status), qos=1, retain=True).wait_for_publish(5)
    finally:
        publisher.loop_stop()
        publisher.disconnect()

    received: list[dict] = []
    delivered = threading.Event()
    subscriber = _client("late-sub")

    def on_message(client, userdata, message):
        if not message.payload:  # an empty retained payload deletes the retained message
            return
        received.append({"payload": json.loads(message.payload), "retain": message.retain})
        delivered.set()

    subscriber.on_message = on_message
    try:
        subscriber.subscribe(topic, qos=1)
        assert delivered.wait(5), "retained message was not delivered"
    finally:
        subscriber.loop_stop()
        subscriber.disconnect()
        cleaner = _client("cleanup")
        cleaner.publish(topic, b"", qos=1, retain=True).wait_for_publish(5)
        cleaner.loop_stop()
        cleaner.disconnect()

    assert received == [{"payload": status, "retain": True}]
