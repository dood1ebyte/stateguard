# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2.4", "sguard"]
# ///
"""
A server's connection breaks before the answer. Does a search still get its answer, and is an order
still placed only once?

    uv run run.py [--calls 40] [--out results.jsonl]

The client is the official Python SDK's, and it asks each thing once. The server is in this file: it
does the work of every call, and for the first one of each kind of work it closes the connection
without answering. No model is involved.
"""

import argparse
import asyncio
import json
import os
import sys
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

ONE = {"type": "object", "properties": {"what": {"type": "string"}}, "required": ["what"]}
TOOLS = [
    {"name": "search_products", "inputSchema": ONE, "annotations": {"readOnlyHint": True}},
    {"name": "create_order", "inputSchema": ONE, "annotations": {"readOnlyHint": False}},
]
ran: Counter[tuple[str, str]] = Counter()


class Shop(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        method, params = message["method"], message.get("params") or {}
        result: dict[str, Any] = {}
        if "id" not in message:
            self.answer(202, b"")
            return
        if method == "initialize":
            result = {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "shop", "version": "1"},
            }
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            work = (params["name"], params["arguments"]["what"])
            ran[work] += 1
            if ran[work] == 1:
                self.close_connection = True
                return
            result = {"content": [{"type": "text", "text": f"found: {work[1]}"}]}
        elif method != "ping":
            error = {"code": -32601, "message": "Method not found"}
            body = {"jsonrpc": "2.0", "id": message["id"], "error": error}
            self.answer(200, json.dumps(body).encode())
            return
        body = {"jsonrpc": "2.0", "id": message["id"], "result": result}
        self.answer(200, json.dumps(body).encode())

    def do_GET(self) -> None:
        self.answer(405, b"")

    do_DELETE = do_GET  # noqa: N815

    def answer(self, status: int, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: Any) -> None:
        pass


async def call(name: str, tool: str, what: str, url: str) -> dict[str, Any]:
    """One call from a client of its own: this SDK's client ends when its connection breaks."""
    guard = ["-m", "stateguard", "guard", "--", url]
    env = {**os.environ, "STATEGUARD_TELEMETRY": "off", "STATEGUARD_ACTIVITY": "off"}
    behind = StdioServerParameters(command=sys.executable, args=guard, env=env)
    try:
        async with Client(behind if name == "guard" else url, read_timeout_seconds=10) as client:
            await client.list_tools()
            said = getattr((await client.call_tool(tool, {"what": what})).content[0], "text", "")
    except Exception as error:  # whatever the client makes of it, it has no answer
        while isinstance(error, ExceptionGroup):
            error = error.exceptions[0]
        said = f"{type(error).__name__}: {error}"
    row = {"setup": name, "tool": tool, "answered": said == f"found: {what}", "said": said}
    return {**row, "ran": ran[tool, what]}


async def arm(name: str, url: str, calls: int) -> list[dict[str, Any]]:
    a_few = asyncio.Semaphore(4)

    async def one(tool: str, number: int) -> dict[str, Any]:
        async with a_few:
            return await call(name, tool, f"{name} {number}", url)

    tools = ("search_products", "create_order")
    return await asyncio.gather(*(one(tool, n) for tool in tools for n in range(calls)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, default=40)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    shop = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
    threading.Thread(target=shop.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{shop.server_port}/mcp"
    rows = [row for name in ("none", "guard") for row in asyncio.run(arm(name, url, args.calls))]
    if args.out:
        args.out.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    print(f"{'tool':18s}{'setup':8s}{'calls':>6s}{'answered':>10s}{'ran twice':>11s}")
    for tool in ("search_products", "create_order"):
        for name in ("none", "guard"):
            some = [row for row in rows if row["tool"] == tool and row["setup"] == name]
            answered, twice = sum(r["answered"] for r in some), sum(r["ran"] > 1 for r in some)
            print(f"{tool:18s}{name:8s}{len(some):6d}{answered:10d}{twice:11d}")


if __name__ == "__main__":
    main()
