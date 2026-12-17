"""GET /healthz живой без core. GET /readyz спрашивает core /healthz."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from daas_mcp.config import load_settings
from daas_mcp.core_client import CoreClient
from daas_mcp.log import configure_logging
from daas_mcp.main import main, make_server, serve

ROOT = Path(__file__).resolve().parents[1]
SECRET = "super-secret-value"


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


def _read(port: int, path: str) -> tuple[int, bytes]:
    url = f"http://127.0.0.1:{port}{path}"
    last_error: Exception | None = None
    for _ in range(50):
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except (ConnectionError, urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            time.sleep(0.02)
    raise AssertionError(last_error)


def _start_fake_core(
    status: int, payload: bytes
) -> tuple[ThreadingHTTPServer, threading.Thread, list[str]]:
    traces: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            trace = self.headers.get("X-Trace-Id")
            if trace is not None:
                traces.append(trace)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, traces


def _stop(server: ThreadingHTTPServer, thread: threading.Thread) -> None:
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


def test_healthz_does_not_call_core() -> None:
    fake, fake_thread, traces = _start_fake_core(500, b'{"error":{"code":"X","message":"Y"}}')
    fake_port = int(fake.server_address[1])
    settings = load_settings(
        {
            "DAAS_MCP_HTTP_ADDR": "127.0.0.1:8080",
            "DAAS_MCP_CORE_BASE_URL": f"http://127.0.0.1:{fake_port}",
        }
    )
    server = make_server(settings, CoreClient(settings.core_base_url), host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = int(server.server_address[1])
    try:
        status, body = _read(port, "/healthz?live=1")
        missing, _ = _read(port, "/mcp")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        _stop(fake, fake_thread)
    assert status == 200
    assert body == b"ok"
    assert missing == 404
    assert traces == []


def test_readyz_ok_when_core_is_healthy() -> None:
    fake, fake_thread, traces = _start_fake_core(200, b"ok")
    fake_port = int(fake.server_address[1])
    settings = load_settings({"DAAS_MCP_CORE_BASE_URL": f"http://127.0.0.1:{fake_port}"})
    server = make_server(settings, CoreClient(settings.core_base_url), host="127.0.0.1", port=0)
    thread = threading.Thread(
        target=lambda: serve(settings, CoreClient(settings.core_base_url), server), daemon=True
    )
    thread.start()
    port = int(server.server_address[1])
    try:
        status, body = _read(port, "/readyz")
    finally:
        server.shutdown()
        thread.join(timeout=3)
        _stop(fake, fake_thread)
    assert status == 200
    assert body == b"ok"
    assert len(traces) == 1
    assert traces[0]


def test_readyz_hides_upstream_text(capsys: pytest.CaptureFixture[str]) -> None:
    payload = json.dumps(
        {"error": {"code": "SERVICE_NOT_FOUND", "message": SECRET, "details": {}}}
    ).encode()
    fake, fake_thread, traces = _start_fake_core(503, payload)
    fake_port = int(fake.server_address[1])
    configure_logging("info")
    settings = load_settings({"DAAS_MCP_CORE_BASE_URL": f"http://127.0.0.1:{fake_port}"})
    server = make_server(settings, CoreClient(settings.core_base_url), host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = int(server.server_address[1])
    try:
        status, body = _read(port, "/readyz")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        _stop(fake, fake_thread)
    captured = capsys.readouterr().out
    assert status == 503
    assert body == b"unavailable"
    assert SECRET.encode() not in body
    assert SECRET not in captured
    events = [json.loads(line) for line in captured.splitlines() if line.strip()]
    failed = [event for event in events if event.get("msg") == "readyz_failed"]
    assert failed
    assert failed[0]["trace_id"] == traces[0]
    assert failed[0]["service"] == "daas-mcp"


def test_main_invalid_config_exits_without_secret(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DAAS_LOG_LEVEL", SECRET)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    output = capsys.readouterr().out
    assert SECRET not in output
    payload = json.loads(output.strip())
    assert payload["msg"] == "CONFIG_INVALID"
    assert payload["name"] == "DAAS_LOG_LEVEL"
    assert payload["service"] == "daas-mcp"


def test_main_serves_healthz(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, fake_thread, _traces = _start_fake_core(200, b"ok")
    fake_port = int(fake.server_address[1])
    port = _free_port()
    monkeypatch.setenv("DAAS_MCP_HTTP_ADDR", f"127.0.0.1:{port}")
    monkeypatch.setenv("DAAS_MCP_CORE_BASE_URL", f"http://127.0.0.1:{fake_port}")
    monkeypatch.setenv("DAAS_LOG_LEVEL", "error")
    settings = load_settings()
    server = make_server(settings, CoreClient(settings.core_base_url))
    thread = threading.Thread(target=lambda: main(server=server), daemon=True)
    thread.start()
    port = int(server.server_address[1])
    try:
        status, body = _read(port, "/healthz")
    finally:
        server.shutdown()
        thread.join(timeout=3)
        _stop(fake, fake_thread)
    assert status == 200
    assert body == b"ok"


def test_module_entrypoint_answers_healthz(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _free_port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env["DAAS_MCP_HTTP_ADDR"] = f"127.0.0.1:{port}"
    env["DAAS_MCP_CORE_BASE_URL"] = "http://127.0.0.1:1"
    env["DAAS_LOG_LEVEL"] = "error"
    monkeypatch.delenv("PYTHONPATH", raising=False)
    proc = subprocess.Popen(
        [sys.executable, "-m", "daas_mcp.main"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        status, body = _read(port, "/healthz")
    except Exception as exc:
        proc.terminate()
        err = proc.stderr.read().decode() if proc.stderr is not None else ""
        raise AssertionError(err or str(exc)) from exc
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
    assert status == 200
    assert body == b"ok"
