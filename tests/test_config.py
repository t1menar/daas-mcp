"""Конфиг читает только переменные окружения MCP."""

from __future__ import annotations

import pytest

from daas_mcp.config import ConfigError, load_settings

SECRET = "super-secret-value"


def test_defaults_when_environment_is_empty() -> None:
    settings = load_settings({})
    assert settings.http_host == "0.0.0.0"
    assert settings.http_port == 8080
    assert settings.core_base_url == "http://core:8080"
    assert settings.log_level == "info"


def test_explicit_values_override_defaults() -> None:
    settings = load_settings(
        {
            "DAAS_MCP_HTTP_ADDR": "127.0.0.1:9090",
            "DAAS_MCP_CORE_BASE_URL": "https://core.example:8443/base/",
            "DAAS_LOG_LEVEL": "debug",
        }
    )
    assert settings.http_host == "127.0.0.1"
    assert settings.http_port == 9090
    assert settings.core_base_url == "https://core.example:8443/base"
    assert settings.log_level == "debug"


def test_blank_values_use_defaults() -> None:
    settings = load_settings(
        {
            "DAAS_MCP_HTTP_ADDR": "  ",
            "DAAS_MCP_CORE_BASE_URL": "",
            "DAAS_LOG_LEVEL": "",
        }
    )
    assert settings.http_host == "0.0.0.0"
    assert settings.http_port == 8080
    assert settings.core_base_url == "http://core:8080"
    assert settings.log_level == "info"


def test_colon_address_binds_all_interfaces() -> None:
    settings = load_settings({"DAAS_MCP_HTTP_ADDR": " :9091 "})
    assert settings.http_host == "0.0.0.0"
    assert settings.http_port == 9091


def test_log_level_is_stripped() -> None:
    settings = load_settings({"DAAS_LOG_LEVEL": " warn "})
    assert settings.log_level == "warn"


def test_highest_port_is_valid() -> None:
    settings = load_settings({"DAAS_MCP_HTTP_ADDR": ":65535"})
    assert settings.http_port == 65535


def test_unrelated_variables_are_ignored() -> None:
    settings = load_settings({"DAAS_LLM_API_KEY": SECRET, "DAAS_LOG_LEVEL": "error"})
    assert settings.log_level == "error"


def test_reads_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DAAS_MCP_HTTP_ADDR", ":9092")
    monkeypatch.delenv("DAAS_MCP_CORE_BASE_URL", raising=False)
    monkeypatch.delenv("DAAS_LOG_LEVEL", raising=False)
    settings = load_settings()
    assert settings.http_port == 9092
    assert settings.core_base_url == "http://core:8080"
    assert settings.log_level == "info"


@pytest.mark.parametrize(
    "env",
    [
        {"DAAS_LOG_LEVEL": "verbose"},
        {"DAAS_LOG_LEVEL": "INFO"},
        {"DAAS_MCP_HTTP_ADDR": "8080"},
        {"DAAS_MCP_HTTP_ADDR": ":0"},
        {"DAAS_MCP_HTTP_ADDR": ":65536"},
        {"DAAS_MCP_HTTP_ADDR": ":"},
        {"DAAS_MCP_CORE_BASE_URL": "core:8080"},
        {"DAAS_MCP_CORE_BASE_URL": "ftp://core:8080"},
        {"DAAS_MCP_CORE_BASE_URL": "http://"},
        {"DAAS_MCP_CORE_BASE_URL": "http://core:8080?x=1"},
        {"DAAS_MCP_CORE_BASE_URL": "http://core:8080#frag"},
        {"DAAS_MCP_CORE_BASE_URL": "http://user:pass@core:8080"},
    ],
)
def test_invalid_value_names_the_variable(env: dict[str, str]) -> None:
    with pytest.raises(ConfigError) as exc:
        load_settings(env)
    assert exc.value.name in env
    raw = next(iter(env.values()))
    assert raw not in str(exc.value)
    assert raw not in repr(exc.value)


def test_invalid_log_level_does_not_echo_secret() -> None:
    with pytest.raises(ConfigError) as exc:
        load_settings({"DAAS_LOG_LEVEL": SECRET})
    assert exc.value.name == "DAAS_LOG_LEVEL"
    assert SECRET not in str(exc.value)
    assert SECRET not in repr(exc.value)
