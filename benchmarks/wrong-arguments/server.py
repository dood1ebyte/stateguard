"""An MCP server with somebody else's tools. It checks a call against the tool's own schema, as
servers do, and says what it received. It does nothing else."""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

tools = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
checks = {tool["name"]: Draft202012Validator(tool["inputSchema"]) for tool in tools}


def answer(method: str, params: dict) -> dict:
    if method == "initialize":
        info = {"name": "wrong-arguments", "version": "1"}
        version = params["protocolVersion"]
        return {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": info}
    if method == "tools/list":
        return {"tools": tools}
    if method == "tools/call":
        sent = params.get("arguments", {})
        wrong = [error.message for error in checks[params["name"]].iter_errors(sent)]
        said = json.dumps({"rejected": wrong} if wrong else {"accepted": sent})
        return {"content": [{"type": "text", "text": said}], "isError": bool(wrong)}
    return {}


for line in sys.stdin:
    message = json.loads(line)
    if "id" in message:
        result = answer(message["method"], message.get("params") or {})
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
