"""AC-MCP-011: lint, unit с порогом 80 процентов, образ и контракт схем."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC_COMMIT = "95d3278ab1b2dfa1509241699e6b233b986696ac"
SCHEMA_NAMES = [
    "get_api.input.schema.json",
    "get_dependencies.input.schema.json",
    "get_graph.input.schema.json",
    "get_section.input.schema.json",
    "get_service.input.schema.json",
    "impact_analysis.input.schema.json",
    "search_docs.input.schema.json",
    "search_docs.output.schema.json",
]
LONG_DASHES = ("\u2014", "\u2013")


def test_ci_workflow_has_lint_unit_contracts_and_both_platforms() -> None:
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "ruff format --check" in text
    assert "ruff check" in text
    assert "mypy" in text
    assert "pytest" in text
    assert "--cov=src/daas_mcp" in text
    assert "--cov-fail-under=80" in text
    assert "linux/amd64,linux/arm64" in text
    assert "type=cacheonly" in text
    assert "docker push" not in text
    assert "scripts/check-contracts.sh" in text
    assert "docker/setup-qemu-action@v3" in text
    assert "docker/setup-buildx-action@v3" in text
    assert "t1menar/daas-infra" in text
    assert 'python-version: "3.12"' in text
    for job in ("lint:", "unit:", "contracts:", "image:"):
        assert job in text


def test_dockerfile_is_multistage_unprivileged_with_healthcheck() -> None:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert text.count("FROM python:3.12-slim") >= 2
    assert "AS build" in text
    assert "AS runtime" in text
    assert "--uid 10001" in text
    assert "USER daas" in text
    assert text.rfind("USER ") == text.rfind("USER daas")
    assert "HEALTHCHECK" in text
    assert "/healthz" in text
    assert "--require-hashes" in text
    assert "python -m daas_mcp.main" in text or 'python", "-m", "daas_mcp.main"' in text


def test_spec_lock_pins_tag_and_commit() -> None:
    lines = (ROOT / "spec.lock").read_text(encoding="utf-8").splitlines()
    values = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    assert values["repo"] == "https://github.com/t1menar/daas-infra.git"
    assert values["tag"] == "spec-v1.0"
    assert values["commit"] == SPEC_COMMIT
    assert "sha" not in values


def test_contract_script_uses_diff_and_python() -> None:
    text = (ROOT / "scripts/check-contracts.sh").read_text(encoding="utf-8")
    assert text.startswith("#!/usr/bin/env bash")
    assert "diff" in text
    assert "python3" in text
    assert "src/daas_mcp/schemas" in text
    assert "docs/contracts/mcp" in text
    assert "tag=" in text
    assert "sha=" in text
    assert "spec.lock" in text


def test_schema_files_match_contract_names() -> None:
    schema_dir = ROOT / "src" / "daas_mcp" / "schemas"
    names = sorted(path.name for path in schema_dir.glob("*.json"))
    assert names == SCHEMA_NAMES
    search = json.loads((schema_dir / "search_docs.input.schema.json").read_text(encoding="utf-8"))
    assert search["required"] == ["query"]
    assert search["additionalProperties"] is False
    assert "service_id" not in search["properties"]
    assert "service_ids" in search["properties"]
    output = json.loads((schema_dir / "search_docs.output.schema.json").read_text(encoding="utf-8"))
    assert output["required"] == ["items"]
    impact = json.loads(
        (schema_dir / "impact_analysis.input.schema.json").read_text(encoding="utf-8")
    )
    assert impact["properties"]["depth"]["minimum"] == 1
    assert impact["properties"]["depth"]["maximum"] == 5


def test_tooling_pins_coverage_and_typecheck() -> None:
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "disallow_untyped_defs" in project
    assert "warn_return_any" in project
    assert "--cov-fail-under=80" in project
    ruff = (ROOT / "ruff.toml").read_text(encoding="utf-8")
    assert 'target-version = "py312"' in ruff
    assert "line-length = 100" in ruff
    for code in ("E", "F", "I", "UP", "B"):
        assert code in ruff
    direct = (ROOT / "requirements.in").read_text(encoding="utf-8")
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    assert "mcp==" in direct
    assert "structlog==" in direct
    assert "mcp==" in lock
    assert "structlog==" in lock
    assert "--hash=sha256:" in lock


def test_readme_describes_run_layers_and_contract() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for token in LONG_DASHES:
        assert token not in text
    assert "DAAS_MCP_HTTP_ADDR" in text
    assert "DAAS_MCP_CORE_BASE_URL" in text
    assert "DAAS_LOG_LEVEL" in text
    assert "/healthz" in text
    assert "/readyz" in text
    assert "/mcp" in text
    assert "docs/contracts/mcp" in text
    assert "Слои" in text
    assert "linux/amd64" in text
    assert "linux/arm64" in text


def test_status_file_records_task() -> None:
    text = (ROOT / "docs/status/T-MCP-000.md").read_text(encoding="utf-8")
    for token in LONG_DASHES:
        assert token not in text
    assert "T-MCP-000" in text
    assert "AC-MCP-011" in text
    assert "spec-v1.0" in text
    assert "in_progress" in text


def test_repository_text_has_no_long_dashes_or_fixme() -> None:
    roots = [ROOT / "README.md", ROOT / "docs", ROOT / "src", ROOT / "tests", ROOT / "scripts"]
    files: list[Path] = []
    for root in roots:
        if root.is_file():
            files.append(root)
        elif root.exists():
            files.extend(path for path in root.rglob("*") if path.is_file())
    assert files
    for path in files:
        if path.suffix not in {".py", ".md", ".sh", ".toml", ".yml", ".yaml", ".txt", ".in"}:
            continue
        text = path.read_text(encoding="utf-8")
        for token in LONG_DASHES:
            assert token not in text, path
        for token in ("TO" + "DO", "FIX" + "ME"):
            assert token not in text, path
