"""Model Context Protocol (MCP) server exposing ToolRegistry to LLM hosts."""

import asyncio
import json
from typing import Any

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from agentic_platform.core.config import settings
from agentic_platform.core.schemas import ToolInvocationRequest
from agentic_platform.core.security import AuditStore
from agentic_platform.tools.executor import ToolRegistry


def build_mcp_server(
    registry: ToolRegistry | None = None,
    *,
    default_scopes: list[str] | None = None,
) -> Server:
    """Create an MCP Server wired to `ToolRegistry` for tool discovery and execution."""
    active_registry = registry or ToolRegistry(audit_store=AuditStore())
    scopes = default_scopes if default_scopes is not None else list(settings.mcp_default_scopes)
    server = Server("agentic-platform-mcp")

    async def handle_list_tools(
        _ctx: Any, _params: types.PaginatedRequestParams
    ) -> types.ListToolsResult:
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=tool.name,
                    description=tool.description,
                    inputSchema=tool.input_schema,
                )
                for tool in active_registry.list_tools()
                if tool.enabled
            ]
        )

    async def handle_call_tool(
        _ctx: Any, params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        result = await active_registry.invoke(
            params.name,
            ToolInvocationRequest(
                agent_id="mcp-host",
                caller_scopes=scopes,
                arguments=params.arguments or {},
            ),
        )
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(result.output))]
        )

    server.add_request_handler("tools/list", types.PaginatedRequestParams, handle_list_tools)
    server.add_request_handler("tools/call", types.CallToolRequestParams, handle_call_tool)
    return server


async def _run_stdio() -> None:
    server = build_mcp_server()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(_run_stdio())
