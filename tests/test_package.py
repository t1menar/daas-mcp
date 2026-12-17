"""Каркас пакета: дерево спеки, семь имён инструментов, слои без чужих драйверов."""

from __future__ import annotations

import ast
import importlib
from importlib.metadata import version
from pathlib import Path

from daas_mcp.tools import TOOL_NAMES

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TOOL_MODULES = (
    "search_docs",
    "get_service",
    "get_section",
    "get_api",
    "get_dependencies",
    "get_graph",
    "impact_analysis",
)
BANNED_TOOL_IMPORTS = {"http", "urllib", "requests", "httpx", "socket"}


def test_tool_names_match_contract() -> None:
    assert TOOL_NAMES == TOOL_MODULES


def test_each_tool_module_exports_its_name() -> None:
    for name in TOOL_MODULES:
        module = importlib.import_module(f"daas_mcp.tools.{name}")
        assert module.TOOL_NAME == name


def test_all_modules_import() -> None:
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).with_suffix("")
        importlib.import_module(".".join(relative.parts))


def test_tools_do_not_import_http_stack() -> None:
    tools = SRC / "daas_mcp" / "tools"
    for path in sorted(tools.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".", 1)[0])
        assert imported.isdisjoint(BANNED_TOOL_IMPORTS)


def test_config_does_not_import_client() -> None:
    tree = ast.parse((SRC / "daas_mcp" / "config.py").read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert "daas_mcp" not in imported
    assert "http" not in imported


def test_mcp_sdk_meets_minimum() -> None:
    major_text, minor_text, *_rest = version("mcp").split(".")
    assert (int(major_text), int(minor_text)) >= (1, 9)
