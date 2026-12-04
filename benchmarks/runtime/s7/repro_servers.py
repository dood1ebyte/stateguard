"""
TEST-ONLY servers for S7.3's reproductions (benchmarks/runtime/s7/repro.py).

    repro_servers.py sdk         an mcp 2.x MCPServer with `wait(seconds, tag)`: answers `tag`
                                 after `seconds` (PFI-0087: two calls in flight, one cancelled)
    repro_servers.py silent      a plain JSON-RPC server: answers initialize and tools/list; on
                                 tools/call it closes its stdout and keeps running for 30 s
                                 (PFI-0009: a server that stops answering without exiting)
"""

from __future__ import annotations

import json
import os
import sys
import time

TOOL = {"name": "wait", "description": "Wait, then answer the tag.",
        "inputSchema": {"type": "object", "properties": {"seconds": {"type": "number"},
                                                          "tag": {"type": "string"}}}}


def sdk() -> None:
    import anyio
    from mcp.server.mcpserver import MCPServer

    app = MCPServer("repro-sdk")

    @app.tool(structured_output=False)
    async def wait(seconds: float, tag: str) -> str:
        """Wait, then answer the tag."""
        await anyio.sleep(seconds)
        return tag

    app.run()


def silent() -> None:
    out = sys.stdout
    for line in sys.stdin:
        message = json.loads(line)
        method, ident = message.get("method"), message.get("id")
        if method == "initialize":
            result = {"protocolVersion": message["params"]["protocolVersion"],
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "silent", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": [TOOL]}
        elif method == "tools/call":
            out.flush()
            os.close(1)  # stdout closed for good; the process keeps running
            time.sleep(30)
            return
        else:
            continue  # notifications
        out.write(json.dumps({"jsonrpc": "2.0", "id": ident, "result": result}) + "\n")
        out.flush()


if __name__ == "__main__":
    {"sdk": sdk, "silent": silent}[sys.argv[1]]()
