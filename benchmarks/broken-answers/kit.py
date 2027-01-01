# /// script
# requires-python = ">=3.11"
# dependencies = ["openai-agents", "mcp"]
# ///
"""
Lets any agent use the shop through the OpenAI Agents SDK, without an OpenAI model: an MCP server
with the shop's tool, which calls it with the SDK's own code and hands on, word for word, what the
SDK would show its model. $SHOP is the shop's command, as a JSON list.
"""

import asyncio
import json
import os
from typing import Any

from agents import Agent, RunContextWrapper
from agents.mcp import MCPServerStdio
from agents.tool_context import ToolContext
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool


async def main() -> None:
    command, *args = json.loads(os.environ["SHOP"])
    params = {"command": command, "args": args, "env": dict(os.environ)}
    async with MCPServerStdio(params=params, client_session_timeout_seconds=30) as shop:
        agent = Agent(name="shop", mcp_servers=[shop])
        tools = {t.name: t for t in await agent.get_mcp_tools(RunContextWrapper(None))}
        server: Server = Server("shop")

        @server.list_tools()
        async def listed() -> list[Tool]:
            return [
                Tool(name=t.name, description=t.description, inputSchema=t.params_json_schema)
                for t in tools.values()
            ]

        @server.call_tool()
        async def call(name: str, arguments: dict[str, Any]) -> list[TextContent]:
            given = json.dumps(arguments)
            context = ToolContext(None, tool_name=name, tool_call_id="1", tool_arguments=given)
            shown = await tools[name].on_invoke_tool(context, given)
            blocks = shown if isinstance(shown, list) else [shown]
            texts = [b["text"] if isinstance(b, dict) and "text" in b else str(b) for b in blocks]
            return [TextContent(type="text", text=text) for text in texts]

        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())


asyncio.run(main())
