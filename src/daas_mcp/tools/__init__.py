"""Имена инструментов MCP. Регистрация в SDK не входит в каркас CI."""

from daas_mcp.tools.get_api import TOOL_NAME as GET_API_NAME
from daas_mcp.tools.get_dependencies import TOOL_NAME as GET_DEPENDENCIES_NAME
from daas_mcp.tools.get_graph import TOOL_NAME as GET_GRAPH_NAME
from daas_mcp.tools.get_section import TOOL_NAME as GET_SECTION_NAME
from daas_mcp.tools.get_service import TOOL_NAME as GET_SERVICE_NAME
from daas_mcp.tools.impact_analysis import TOOL_NAME as IMPACT_ANALYSIS_NAME
from daas_mcp.tools.search_docs import TOOL_NAME as SEARCH_DOCS_NAME

TOOL_NAMES = (
    SEARCH_DOCS_NAME,
    GET_SERVICE_NAME,
    GET_SECTION_NAME,
    GET_API_NAME,
    GET_DEPENDENCIES_NAME,
    GET_GRAPH_NAME,
    IMPACT_ANALYSIS_NAME,
)
