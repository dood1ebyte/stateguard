"""A small MCP server for trying the GitHub Action (action.yml): `lint_server.py marked|unmarked`."""

from __future__ import annotations

import json
import sys

MARKS = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False}
TOOL = {"name": "add_note", "inputSchema": {"type": "object"}}

for line in sys.stdin:
    message = json.loads(line)
    if message.get("method") == "initialize":
        result = {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "notes", "version": "1"},
        }
    elif message.get("method") == "tools/list":
        result = {"tools": [{**TOOL, "annotations": MARKS} if sys.argv[1] == "marked" else TOOL]}
    else:
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
