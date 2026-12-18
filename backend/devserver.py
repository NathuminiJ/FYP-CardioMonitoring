"""Local development HTTP server for the Flask backend (127.0.0.1 only; not for production).

Werkzeug's development server inherits ``http.server.HTTPServer.server_bind()``, which calls
``socket.getfqdn(host)`` after binding the socket but before it starts listening. On the
development Mac this reverse-DNS lookup was measured at 35.0 s, during which incoming
connections timed out (see documentation/evidence/development-log.md). ``LocalDevServer`` is
Werkzeug's standard threaded development server without that lookup.
"""

from __future__ import annotations

import socketserver

from flask import Flask
from werkzeug.serving import ThreadedWSGIServer


class LocalDevServer(ThreadedWSGIServer):
    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)


def serve(app: Flask, host: str, port: int) -> None:
    server = LocalDevServer(host, port, app)
    server.log_startup()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
