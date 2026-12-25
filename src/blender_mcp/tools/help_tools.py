"""
Help and documentation portmanteau for Blender MCP.

Single tool for help, list_tools, search, tool_info, and categories.
"""

import logging
from typing import Literal

from fastmcp.server.server import ToolResult
from prefab_ui import PrefabApp
from prefab_ui.components import Heading, Row

from ..compat import *

logger = logging.getLogger(__name__)

_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_MUTATING = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
_DESTRUCTIVE = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}


def get_app():
    from blender_mcp.app import app

    return app


def _register_help_tools():
    """Register the blender_help portmanteau tool."""
    app = get_app()

    @app.tool(annotations=_READ_ONLY)
    async def blender_help(
        operation: Literal["help", "list_tools", "search", "tool_info", "categories"] = "help",
        function_name: str | None = None,
        category: str | None = None,
        detail_level: str = "normal",
        query: str | None = None,
        tool_name: str | None = None,
    ) -> str:
        """
        Get help, list tools, search, tool info, or categories (portmanteau).

        Operations:
        - help: Overview, one category (category) or one tool (function_name)
        - list_tools: List all tools, optionally filtered by category
        - search: Find tools by name, description or operation, e.g. "create_torus" (use query)
        - tool_info: Detailed info for one tool (use tool_name)
        - categories: List all categories with tool counts

        Args:
            operation: One of help, list_tools, search, tool_info, categories
            function_name: For help - tool name
            category: For help/list_tools - category filter
            detail_level: For help - brief, normal, detailed
            query: For search - search term
            tool_name: For tool_info - tool to describe

        Returns:
            Formatted help/list/search/info/categories text

        ## Return Format
        Formatted string with operation results

        ## Examples
        ```python
        await call_tool("blender_help", {"operation": "list_tools"})
        ```
        """
        from blender_mcp import help as catalog_help

        catalog = await catalog_help.load_catalog(app)
        name = tool_name or function_name

        if operation == "tool_info" or (operation == "help" and name):
            if not name:
                return "tool_name parameter required for tool_info"
            tool = catalog_help.find_tool(catalog, name)
            if not tool:
                return f"Unknown tool: {name}. " + catalog_help.search(catalog, name)
            return f"{tool.name}: {tool.summary}" if detail_level == "brief" else catalog_help.format_tool(tool)

        if operation == "search":
            if not query:
                return "query parameter required for search"
            return catalog_help.search(catalog, query)

        if operation == "categories" or (operation == "help" and detail_level == "brief" and not category):
            return catalog_help.format_categories(catalog)

        if category:
            chosen = catalog_help.only_category(catalog, category)
            if not chosen:
                return f"Unknown category: {category}. Available: {', '.join(catalog)}"
            if detail_level == "detailed":
                return "\n\n".join(catalog_help.format_tool(tool) for tools in chosen.values() for tool in tools)
            return catalog_help.format_list(chosen)

        return catalog_help.format_list(catalog)

    @app.tool(app=True, annotations=_READ_ONLY)
    async def show_tools_app() -> ToolResult:
        """List all tools organized by category as a Prefab card.

        ## Return Format
        Prefab card with Headings per category and Rows per tool

        ## Examples
        ```python
        await call_tool("show_tools_app")
        ```
        """
        from blender_mcp.help import load_catalog

        catalog = await load_catalog(app)
        total = sum(len(tools) for tools in catalog.values())

        with PrefabApp(title="Blender MCP Tools") as card:
            for category, tools in catalog.items():
                Heading(f"{category} ({len(tools)})")
                for tool in tools:
                    Row(label=tool.name, value="")
        return ToolResult(
            content=f"{total} tools across {len(catalog)} categories",
            structured_content=card,
        )


_register_help_tools()
