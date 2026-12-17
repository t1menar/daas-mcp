"""HTTP-клиент core. Разрешены GET и POST только на /api/v1/search."""

from __future__ import annotations

import json
import uuid
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urlsplit

FORBIDDEN = "METHOD_NOT_ALLOWED: Метод клиента запрещён"
UPSTREAM_BARE = "UPSTREAM_ERROR: Ответ core без кода ошибки"
UNAVAILABLE = "UPSTREAM_UNAVAILABLE: Core недоступен"
BAD_PATH = "VALIDATION_ERROR: Путь должен начинаться со слэша"


class CoreError(Exception):
    """Ошибка core или запрещённый вызов. Текст уже в форме code: message."""

    def __init__(self, text: str) -> None:
        super().__init__(text)


def split_origin(base_url: str) -> tuple[str, str, int, str]:
    parsed = urlsplit(base_url)
    host = parsed.hostname
    if parsed.scheme not in {"http", "https"} or host is None:
        raise CoreError("CONFIG_INVALID: Базовый URL core не разобран")
    if parsed.port is None:
        port = 443 if parsed.scheme == "https" else 80
    else:
        port = parsed.port
    return parsed.scheme, host, port, parsed.path.rstrip("/")


class CoreClient:
    def __init__(self, base_url: str, timeout_sec: float = 5.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_sec

    def get_health(self, trace_id: str | None = None) -> None:
        self.call("GET", "/healthz", trace_id=trace_id)

    def call(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        trace_id: str | None = None,
    ) -> bytes:
        self._ensure_path(path)
        verb = method.upper()
        self._ensure_allowed(verb, path)
        if not trace_id:
            trace_id = str(uuid.uuid4())
        scheme, host, port, prefix = split_origin(self._base_url)
        headers = {"X-Trace-Id": trace_id, "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if scheme == "https":
            connection: HTTPConnection = HTTPSConnection(host, port, timeout=self._timeout)
        else:
            connection = HTTPConnection(host, port, timeout=self._timeout)
        try:
            try:
                connection.request(verb, prefix + path, body=body, headers=headers)
                response = connection.getresponse()
                payload = response.read()
                status = response.status
            except OSError:
                raise CoreError(UNAVAILABLE) from None
        finally:
            connection.close()
        if status < 200 or status > 299:
            raise CoreError(_error_text(payload))
        return payload

    def _ensure_path(self, path: str) -> None:
        if not path.startswith("/"):
            raise CoreError(BAD_PATH)

    def _ensure_allowed(self, method: str, path: str) -> None:
        route = path.split("?", 1)[0]
        if method == "GET":
            return
        if method == "POST" and route == "/api/v1/search":
            return
        raise CoreError(FORBIDDEN)


def _error_text(payload: bytes) -> str:
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return UPSTREAM_BARE
    if not isinstance(data, dict):
        return UPSTREAM_BARE
    error = data.get("error")
    if not isinstance(error, dict):
        return UPSTREAM_BARE
    code = error.get("code")
    message = error.get("message")
    if not isinstance(code, str) or not code or not isinstance(message, str):
        return UPSTREAM_BARE
    return f"{code}: {message}"
