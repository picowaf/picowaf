"""HTTP server na standardnoj biblioteci (`http.server`)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Union
from urllib.parse import parse_qs, urlparse

from generator.store import DEFAULT_PATH

from .app import App

__all__ = ["serve", "AppHTTPServer"]


class _Handler(BaseHTTPRequestHandler):
    server_version = "PicoWAF-API/0.1"
    protocol_version = "HTTP/1.1"

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        headers = {k.lower(): v for k, v in self.headers.items()}
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length else b""

        response = self.server.app.handle(method, parsed.path, query, headers, raw)
        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(response.body)))
        for key, value in response.headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(response.body)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def log_message(self, fmt, *args):  # pragma: no cover
        pass


class AppHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, app: App):
        super().__init__(address, _Handler)
        self.app = app


def serve(
    config_path: Union[str, Path] = DEFAULT_PATH,
    host: str = "0.0.0.0",
    port: int = 8000,
    *,
    require_auth: bool = True,
) -> AppHTTPServer:
    app = App(config_path, require_auth=require_auth)
    return AppHTTPServer((host, port), app)
