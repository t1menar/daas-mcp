"""Структурный JSON-лог: ts, level, service, msg."""

from __future__ import annotations

import json
import re

import pytest

from daas_mcp.log import configure_logging, emit_config_invalid, get_logger

TS = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{9}Z")


def _last_event(stdout: str) -> dict[str, object]:
    lines = [line for line in stdout.splitlines() if line.strip()]
    assert lines
    payload = json.loads(lines[-1])
    assert isinstance(payload, dict)
    return payload


def test_info_log_has_required_fields(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("info")
    get_logger().info("http_listen")
    payload = _last_event(capsys.readouterr().out)
    assert payload["level"] == "info"
    assert payload["service"] == "daas-mcp"
    assert payload["msg"] == "http_listen"
    assert isinstance(payload["ts"], str)
    assert TS.fullmatch(payload["ts"])


def test_warn_level_is_spelled_warn(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("warn")
    get_logger().warning("slow_core")
    payload = _last_event(capsys.readouterr().out)
    assert payload["level"] == "warn"
    assert payload["msg"] == "slow_core"


def test_debug_is_hidden_when_level_is_info(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("info")
    get_logger().debug("hidden_detail")
    get_logger().info("visible_event")
    output = capsys.readouterr().out
    assert "hidden_detail" not in output
    assert "visible_event" in output


def test_error_level_hides_info(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("error")
    get_logger().info("hidden_info")
    get_logger().error("shown_error")
    output = capsys.readouterr().out
    assert "hidden_info" not in output
    payload = _last_event(output)
    assert payload["level"] == "error"
    assert payload["msg"] == "shown_error"


def test_trace_id_is_kept(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("info")
    get_logger().error("readyz_failed", trace_id="trace-1")
    payload = _last_event(capsys.readouterr().out)
    assert payload["trace_id"] == "trace-1"
    assert payload["msg"] == "readyz_failed"


def test_debug_level_emits_debug(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("debug")
    get_logger().debug("detail")
    payload = _last_event(capsys.readouterr().out)
    assert payload["level"] == "debug"
    assert payload["msg"] == "detail"


def test_config_invalid_is_one_json_line(capsys: pytest.CaptureFixture[str]) -> None:
    emit_config_invalid("DAAS_LOG_LEVEL")
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["msg"] == "CONFIG_INVALID"
    assert payload["level"] == "error"
    assert payload["service"] == "daas-mcp"
    assert payload["name"] == "DAAS_LOG_LEVEL"
    assert TS.fullmatch(payload["ts"])
    assert SECRET not in lines[0]


SECRET = "super-secret-value"
