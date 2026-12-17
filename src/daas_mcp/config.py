"""Чтение переменных окружения daas-mcp."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

DEFAULT_HTTP_ADDR = ":8080"
DEFAULT_CORE_BASE_URL = "http://core:8080"
DEFAULT_LOG_LEVEL = "info"
LOG_LEVELS = frozenset({"debug", "info", "warn", "error"})


class ConfigError(Exception):
    """Переменная окружения не разбирается. Значение в текст исключения не входит."""

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(name)


@dataclass(frozen=True)
class Settings:
    http_host: str
    http_port: int
    core_base_url: str
    log_level: str


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    source = os.environ if environ is None else environ
    http_host, http_port = _http_addr(_raw(source, "DAAS_MCP_HTTP_ADDR", DEFAULT_HTTP_ADDR))
    core_base_url = _core_url(_raw(source, "DAAS_MCP_CORE_BASE_URL", DEFAULT_CORE_BASE_URL))
    log_level = _log_level(_raw(source, "DAAS_LOG_LEVEL", DEFAULT_LOG_LEVEL))
    return Settings(
        http_host=http_host,
        http_port=http_port,
        core_base_url=core_base_url,
        log_level=log_level,
    )


def _raw(source: Mapping[str, str], name: str, default: str) -> str:
    value = source.get(name)
    if value is None:
        return default
    stripped = value.strip()
    if not stripped:
        return default
    return stripped


def _http_addr(value: str) -> tuple[str, int]:
    try:
        if value.startswith(":"):
            host = "0.0.0.0"
            port_text = value[1:]
        else:
            host, port_text = value.rsplit(":", 1)
        if not host or not port_text.isdigit():
            raise ValueError
        port = int(port_text)
        if port < 1 or port > 65535:
            raise ValueError
    except ValueError:
        raise ConfigError("DAAS_MCP_HTTP_ADDR") from None
    return host, port


def _core_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ConfigError("DAAS_MCP_CORE_BASE_URL")
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme}://{parsed.netloc}{path}"


def _log_level(value: str) -> str:
    if value not in LOG_LEVELS:
        raise ConfigError("DAAS_LOG_LEVEL")
    return value
