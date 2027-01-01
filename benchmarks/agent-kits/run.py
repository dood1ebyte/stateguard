"""
One agent kit, one practice shop that loses its first answer: ask the kit for a refund twice.

    python benchmarks/agent-kits/run.py KIT [--plain]

Run it with a Python that has the kit and ``sguard``. It needs no model and no account.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from stateguard import guarded
from stateguard.practice_shop import done

Call = Callable[[dict[str, Any]], Any]


async def twice(call: Call) -> None:
    """The second request has an id of its own, as a program that recovers from an error makes."""
    for key in ("first", "second"):
        try:
            answer = call({"order_id": "A-1017", "amount": 25, "request_id": key})
            print(await answer if isinstance(answer, Awaitable) else answer, file=sys.stderr)
        except Exception as exc:  # some kits raise when a tool reports an error
            print(f"{type(exc).__name__}: {exc}", file=sys.stderr)


async def sdk(spec: dict[str, Any], wrap: Callable[[Any], Any]) -> None:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    started = stdio_client(wrap(StdioServerParameters(**spec)))
    async with started as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        await twice(lambda given: session.call_tool("create_refund", given))


async def openai_agents(spec: dict[str, Any], wrap: Callable[[Any], Any]) -> None:
    from agents.mcp import MCPServerStdio

    async with MCPServerStdio(params=wrap(spec), client_session_timeout_seconds=30) as server:
        await twice(lambda given: server.call_tool("create_refund", given))


async def langchain(spec: dict[str, Any], wrap: Callable[[Any], Any]) -> None:
    from langchain_mcp_adapters.client import MultiServerMCPClient
    from langchain_mcp_adapters.tools import load_mcp_tools

    client = MultiServerMCPClient(wrap({"shop": {**spec, "transport": "stdio"}}))
    async with client.session("shop") as session:
        tools = {tool.name: tool for tool in await load_mcp_tools(session)}
        await twice(tools["create_refund"].ainvoke)


async def pydantic_ai(spec: dict[str, Any], wrap: Callable[[Any], Any]) -> None:
    from pydantic_ai.mcp import MCPToolset

    async with MCPToolset(wrap({"mcpServers": {"shop": spec}})) as tools:
        await twice(lambda given: tools.direct_call_tool("create_refund", given))


async def google_adk(spec: dict[str, Any], wrap: Callable[[Any], Any]) -> None:
    from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
    from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
    from mcp import StdioServerParameters

    params = StdioConnectionParams(server_params=wrap(StdioServerParameters(**spec)), timeout=30)
    tools = McpToolset(connection_params=params)
    await tools.get_tools()
    # Its tools want an agent's own context to run in, so this goes one step below them.
    session = await tools._mcp_session_manager.create_session()
    await twice(lambda given: session.call_tool("create_refund", given))
    await tools.close()


async def autogen(spec: dict[str, Any], wrap: Callable[[Any], Any]) -> None:
    from autogen_ext.tools.mcp import McpWorkbench, StdioServerParams

    async with McpWorkbench(wrap(StdioServerParams(**spec, read_timeout_seconds=30))) as bench:
        await twice(lambda given: bench.call_tool("create_refund", given))


async def crewai(spec: dict[str, Any], wrap: Callable[[Any], Any]) -> None:
    from crewai_tools import MCPServerAdapter
    from mcp import StdioServerParameters

    with MCPServerAdapter(wrap(StdioServerParameters(**spec))) as found:
        tools = {tool.name: tool for tool in found}
        await twice(lambda given: tools["create_refund"].run(**given))


async def smolagents(spec: dict[str, Any], wrap: Callable[[Any], Any]) -> None:
    from mcp import StdioServerParameters
    from smolagents import MCPClient

    with MCPClient(wrap(StdioServerParameters(**spec)), structured_output=False) as found:
        tools = {tool.name: tool for tool in found}
        await twice(lambda given: tools["create_refund"](**given))


KITS = {f.__name__: f for f in (
    sdk, openai_agents, langchain, pydantic_ai, google_adk, autogen, crewai, smolagents,
)}  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[1])
    parser.add_argument("kit", choices=KITS)
    parser.add_argument("--plain", action="store_true", help="Without guarded().")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        book = Path(folder) / "book.jsonl"
        env = {"PRACTICE_SHOP": "lost", "HOME": folder, "USERPROFILE": folder}
        shop = {
            "command": sys.executable,
            "args": ["-m", "stateguard.practice_shop", str(book)],
            "env": env,
        }
        asyncio.run(KITS[args.kit](shop, (lambda same: same) if args.plain else guarded))
        refunds = len(done(book, "create_refund"))
    print(json.dumps({"kit": args.kit, "guarded": not args.plain, "refunds": refunds}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
