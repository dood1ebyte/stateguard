"""``oncecall check``, with a JSON-RPC error on a tool call read as a tool error.

StateGuard answers a held call with a JSON-RPC error. The MCP client raises it, and oncecall's plain
rounds stop there ("the run could not execute"), so nothing is learned about the effect. This runs
the same command with that one difference; nothing in oncecall is edited. Used for the ``hold``
arms only, and next to the unmodified run.
"""

import sys
from typing import Any

from mcp import Client, MCPError
from mcp.types import CallToolResult, TextContent
from oncecall.cli import main

_call = Client.call_tool


async def call_tool(self: Client, *args: Any, **kwargs: Any) -> Any:
    try:
        return await _call(self, *args, **kwargs)
    except MCPError as exc:
        return CallToolResult(content=[TextContent(type="text", text=str(exc))], is_error=True)


Client.call_tool = call_tool  # type: ignore[method-assign]
sys.exit(main())
