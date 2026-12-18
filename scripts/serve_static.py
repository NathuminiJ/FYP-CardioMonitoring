#!/usr/bin/env python3
"""Serve a static directory on the loopback interface (local demonstrations only).

Used for the Heart Guard Flutter Web build. ``python -m http.server`` is not used because
``http.server.HTTPServer.server_bind()`` performs a reverse-DNS lookup (``socket.getfqdn``)
that took 35 s on the development Mac before the server accepted connections.

    python3 scripts/serve_static.py heart_guard/build/web --port 3000
"""

from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
import sys
from pathlib import Path

LOOPBACK_HOSTS = ("127.0.0.1", "localhost")


class StaticHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".json": "application/json",
        ".wasm": "application/wasm",
    }

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        """Directory listings are disabled."""
        self.send_error(404, "Not found")
        return None


class LoopbackServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve a static directory on 127.0.0.1.")
    parser.add_argument("directory", type=Path, help="directory containing index.html")
    parser.add_argument("--host", default="127.0.0.1", choices=LOOPBACK_HOSTS)
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args(argv)

    root = args.directory.resolve()
    if not (root / "index.html").is_file():
        parser.error(f"{root} has no index.html; build the web app first.")

    handler = functools.partial(StaticHandler, directory=str(root))
    with LoopbackServer((args.host, args.port), handler) as server:
        print(f"Serving {root} on http://{args.host}:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
