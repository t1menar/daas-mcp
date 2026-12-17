"""Структурный JSON-лог в stdout."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import MutableMapping
from typing import Any, Protocol, cast

import structlog

SERVICE = "daas-mcp"

_LEVELS = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warn": logging.WARNING,
    "error": logging.ERROR,
}


def utc_now_rfc3339_nano() -> str:
    seconds, nano = divmod(time.time_ns(), 1_000_000_000)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(seconds))
    return f"{stamp}.{nano:09d}Z"


def _add_ts(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    event_dict["ts"] = utc_now_rfc3339_nano()
    return event_dict


def _rename_level(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    if event_dict.get("level") == "warning":
        event_dict["level"] = "warn"
    return event_dict


def _add_service(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    event_dict["service"] = SERVICE
    return event_dict


def _event_to_msg(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    event_dict["msg"] = event_dict.pop("event")
    return event_dict


def _dumps(payload: Any, **kwargs: Any) -> str:
    kwargs["ensure_ascii"] = False
    return json.dumps(payload, **kwargs)


def configure_logging(level: str) -> None:
    structlog.reset_defaults()
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            _rename_level,
            _add_ts,
            _add_service,
            _event_to_msg,
            structlog.processors.JSONRenderer(serializer=_dumps),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(_LEVELS[level]),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


class Logger(Protocol):
    def debug(self, event: str, **kwargs: Any) -> None: ...

    def info(self, event: str, **kwargs: Any) -> None: ...

    def warning(self, event: str, **kwargs: Any) -> None: ...

    def error(self, event: str, **kwargs: Any) -> None: ...


def get_logger() -> Logger:
    return cast(Logger, structlog.get_logger())


def emit_config_invalid(name: str) -> None:
    line = _dumps(
        {
            "ts": utc_now_rfc3339_nano(),
            "level": "error",
            "service": SERVICE,
            "msg": "CONFIG_INVALID",
            "name": name,
        }
    )
    print(line, flush=True)
