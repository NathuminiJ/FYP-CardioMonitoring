"""Regression test for the local development server start-up delay (reverse-DNS lookup at bind time)."""

from __future__ import annotations

import json
import socket
import threading
import urllib.request

from backend.devserver import LocalDevServer


def test_dev_server_binds_without_reverse_dns_and_serves_health(app, monkeypatch):
    def reverse_dns_lookup(*args, **kwargs):
        raise AssertionError("socket.getfqdn() must not be called while binding")

    monkeypatch.setattr(socket, "getfqdn", reverse_dns_lookup)
    server = LocalDevServer("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=5) as response:  # noqa: S310
            body = json.loads(response.read())
            status = response.status
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert status == 200
    assert body["data"]["status"] == "healthy"
