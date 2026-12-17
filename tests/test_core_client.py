"""Клиент core: только GET и POST /api/v1/search, ошибка не становится успехом."""

from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from daas_mcp.core_client import CoreClient, CoreError, split_origin

FORBIDDEN = "METHOD_NOT_ALLOWED: Метод клиента запрещён"
UPSTREAM_BARE = "UPSTREAM_ERROR: Ответ core без кода ошибки"
UNAVAILABLE = "UPSTREAM_UNAVAILABLE: Core недоступен"


def test_split_origin_default_ports() -> None:
    assert split_origin("http://core/v1/") == ("http", "core", 80, "/v1")
    assert split_origin("https://core") == ("https", "core", 443, "")
    assert split_origin("http://127.0.0.1:8080") == ("http", "127.0.0.1", 8080, "")


def _start(
    routes: dict[str, tuple[int, bytes]],
) -> tuple[ThreadingHTTPServer, threading.Thread, list[dict[str, object]]]:
    calls: list[dict[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._record(b"")

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            body = self.rfile.read(length) if length else b""
            self._record(body)

        def _record(self, body: bytes) -> None:
            calls.append(
                {
                    "method": self.command,
                    "path": self.path,
                    "trace": self.headers.get("X-Trace-Id"),
                    "content_type": self.headers.get("Content-Type"),
                    "body": body,
                }
            )
            status, payload = routes.get(self.path.split("?", 1)[0], (404, b"missing"))
            self.send_response(status)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, calls


def _stop(server: ThreadingHTTPServer, thread: threading.Thread) -> None:
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


def test_get_returns_body_and_sends_trace_id() -> None:
    server, thread, calls = _start({"/core/healthz": (200, b"ok")})
    port = int(server.server_address[1])
    try:
        client = CoreClient(f"http://127.0.0.1:{port}/core/")
        body = client.call("get", "/healthz?live=1", trace_id="trace-42")
    finally:
        _stop(server, thread)
    assert body == b"ok"
    assert calls == [
        {
            "method": "GET",
            "path": "/core/healthz?live=1",
            "trace": "trace-42",
            "content_type": None,
            "body": b"",
        }
    ]


def test_post_search_sends_json_body() -> None:
    server, thread, calls = _start({"/api/v1/search": (200, b'{"items":[]}')})
    port = int(server.server_address[1])
    try:
        client = CoreClient(f"http://127.0.0.1:{port}")
        body = client.call(
            "Post", "/api/v1/search?x=1", body=b'{"query":"checkout"}', trace_id="t-1"
        )
    finally:
        _stop(server, thread)
    assert body == b'{"items":[]}'
    assert calls[0]["method"] == "POST"
    assert calls[0]["path"] == "/api/v1/search?x=1"
    assert calls[0]["content_type"] == "application/json"
    assert calls[0]["body"] == b'{"query":"checkout"}'
    assert calls[0]["trace"] == "t-1"


def test_missing_trace_id_is_uuid() -> None:
    server, thread, calls = _start({"/healthz": (200, b"ok")})
    port = int(server.server_address[1])
    try:
        client = CoreClient(f"http://127.0.0.1:{port}")
        client.get_health()
    finally:
        _stop(server, thread)
    trace = calls[0]["trace"]
    assert isinstance(trace, str)
    parsed = uuid.UUID(trace)
    assert str(parsed) == trace


def test_get_health_succeeds_on_204() -> None:
    server, thread, _calls = _start({"/healthz": (204, b"")})
    port = int(server.server_address[1])
    try:
        client = CoreClient(f"http://127.0.0.1:{port}")
        client.get_health("trace-health")
    finally:
        _stop(server, thread)


def test_error_json_is_code_and_message() -> None:
    payload = json.dumps(
        {"error": {"code": "SERVICE_NOT_FOUND", "message": "Сервис не найден", "details": {}}}
    ).encode()
    server, thread, _calls = _start({"/healthz": (404, payload)})
    port = int(server.server_address[1])
    try:
        client = CoreClient(f"http://127.0.0.1:{port}")
        with pytest.raises(CoreError) as exc:
            client.get_health("trace-miss")
    finally:
        _stop(server, thread)
    assert str(exc.value) == "SERVICE_NOT_FOUND: Сервис не найден"


@pytest.mark.parametrize(
    "payload",
    [b"boom", b"\xff", b"[]", b"{}", b'{"error":{"code":"X"}}', b'{"error":"X"}'],
)
def test_error_without_code_is_not_success(payload: bytes) -> None:
    server, thread, _calls = _start({"/healthz": (500, payload)})
    port = int(server.server_address[1])
    try:
        client = CoreClient(f"http://127.0.0.1:{port}")
        with pytest.raises(CoreError) as exc:
            client.get_health("trace-bad")
    finally:
        _stop(server, thread)
    assert str(exc.value) == UPSTREAM_BARE
    assert b"boom" not in str(exc.value).encode()


def test_redirect_is_not_success() -> None:
    server, thread, _calls = _start({"/healthz": (302, b"")})
    port = int(server.server_address[1])
    try:
        client = CoreClient(f"http://127.0.0.1:{port}")
        with pytest.raises(CoreError) as exc:
            client.get_health("trace-redirect")
    finally:
        _stop(server, thread)
    assert str(exc.value) == UPSTREAM_BARE


def test_connection_refused() -> None:
    client = CoreClient("http://127.0.0.1:1", timeout_sec=0.5)
    with pytest.raises(CoreError) as exc:
        client.get_health("trace-down")
    assert str(exc.value) == UNAVAILABLE


def test_https_connection_refused() -> None:
    client = CoreClient("https://127.0.0.1:1", timeout_sec=0.5)
    with pytest.raises(CoreError) as exc:
        client.get_health("trace-tls")
    assert str(exc.value) == UNAVAILABLE


def test_path_must_start_with_slash() -> None:
    client = CoreClient("http://127.0.0.1:1", timeout_sec=0.2)
    with pytest.raises(CoreError) as exc:
        client.call("GET", "healthz")
    assert str(exc.value) == "VALIDATION_ERROR: Путь должен начинаться со слэша"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("DELETE", "/api/v1/search"),
        ("PATCH", "/api/v1/services/x"),
        ("PUT", "/healthz"),
        ("POST", "/healthz"),
        ("POST", "/api/v1/search/extra"),
        ("POST", "/api/v1/services"),
    ],
)
def test_forbidden_method_does_not_call_network(method: str, path: str) -> None:
    client = CoreClient("http://127.0.0.1:1", timeout_sec=0.2)
    with pytest.raises(CoreError) as exc:
        client.call(method, path, body=b"{}")
    assert str(exc.value) == FORBIDDEN
