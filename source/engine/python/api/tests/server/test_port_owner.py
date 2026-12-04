"""The Engine says who holds a port it cannot bind: another Dryv API, or another service."""

from __future__ import annotations

import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from dryv_api.cli.port_owner import address_in_use_message, port_owner


def _serve(body: bytes) -> tuple[HTTPServer, int]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def test_a_dryv_api_is_recognised() -> None:
    server, port = _serve(b'{"status":"ok","service":"dryv-api"}')
    try:
        assert port_owner("127.0.0.1", port) == "dryv-api"
        assert "already running" in address_in_use_message("127.0.0.1", port, "http://x")
    finally:
        server.shutdown()


def test_another_http_service_is_not_mistaken_for_a_dryv_api() -> None:
    server, port = _serve(b'{"status":"ok","service":"something-else"}')
    try:
        message = address_in_use_message("127.0.0.1", port, f"http://127.0.0.1:{port}")
        assert "another service" in message and "--port" in message
    finally:
        server.shutdown()


def test_a_port_that_does_not_speak_http_is_another_service() -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    try:
        assert port_owner("127.0.0.1", listener.getsockname()[1], timeout=0.3) == "other"
    finally:
        listener.close()
