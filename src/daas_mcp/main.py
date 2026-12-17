"""Точка входа: /healthz и /readyz на адресе DAAS_MCP_HTTP_ADDR."""

from __future__ import annotations

import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from daas_mcp.config import ConfigError, Settings, load_settings
from daas_mcp.core_client import CoreClient, CoreError
from daas_mcp.log import configure_logging, emit_config_invalid, get_logger


class HealthServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def build_handler(client: CoreClient) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/healthz":
                self._write(200, b"ok")
                return
            if path == "/readyz":
                self._readyz()
                return
            self.send_error(404)

        def _readyz(self) -> None:
            trace_id = str(uuid.uuid4())
            try:
                client.get_health(trace_id)
            except CoreError:
                get_logger().error("readyz_failed", trace_id=trace_id)
                self._write(503, b"unavailable")
                return
            self._write(200, b"ok")

        def _write(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    return Handler


def make_server(
    settings: Settings,
    client: CoreClient,
    host: str | None = None,
    port: int | None = None,
) -> HealthServer:
    bind_host = settings.http_host if host is None else host
    bind_port = settings.http_port if port is None else port
    return HealthServer((bind_host, bind_port), build_handler(client))


def serve(
    settings: Settings,
    client: CoreClient,
    server: ThreadingHTTPServer | None = None,
) -> None:
    httpd = server if server is not None else make_server(settings, client)
    get_logger().info("http_listen")
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()


def main(server: ThreadingHTTPServer | None = None) -> None:
    try:
        settings = load_settings()
    except ConfigError as exc:
        emit_config_invalid(exc.name)
        raise SystemExit(1) from None
    configure_logging(settings.log_level)
    serve(settings, CoreClient(settings.core_base_url), server)


if __name__ == "__main__":
    main()
