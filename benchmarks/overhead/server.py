"""
A server that answers at once: what is measured is what lies between it and the client. Asked to
``wait``, it works on that call beside the others, and answers after so many seconds.
"""

from __future__ import annotations

import http.server
import json
import sys
import threading
import time

READ = {"name": "list_items", "annotations": {"readOnlyHint": True}}
WRITE = {"name": "create_item", "annotations": {"readOnlyHint": False, "idempotentHint": False}}
SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}, "size": {"type": "integer"}}}


def result(message: dict[str, object]) -> dict[str, object]:
    params = message.get("params")
    assert isinstance(params, dict)
    if message["method"] == "initialize":
        return {
            "protocolVersion": params["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "overhead", "version": "1"},
        }
    if message["method"] == "tools/list":
        return {"tools": [{**tool, "inputSchema": SCHEMA} for tool in (READ, WRITE)]}
    text = "x" * int(params["arguments"].get("size", 100))
    return {"content": [{"type": "text", "text": text}], "isError": False}


def answer(raw: bytes) -> bytes | None:
    message = json.loads(raw)
    if "id" not in message:
        return None
    return json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result(message)}).encode()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # the connection stays open for the next request
    disable_nagle_algorithm = True

    def do_POST(self) -> None:
        body = answer(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(202 if body is None else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body or b"")))
        self.end_headers()
        self.wfile.write(body or b"")

    def do_GET(self) -> None:
        self.send_error(405)

    def log_message(self, *_: object) -> None:
        pass


def respond(line: bytes) -> None:
    body = answer(line)
    if body is not None:
        with writing:
            sys.stdout.buffer.write(body + b"\n")
            sys.stdout.buffer.flush()


def respond_later(line: bytes) -> None:
    time.sleep(json.loads(line)["params"]["arguments"]["wait"])
    respond(line)


writing = threading.Lock()

if __name__ == "__main__":
    if sys.argv[1:] == ["http"]:
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            print(server.server_address[1], flush=True)
            server.serve_forever()
    for line in sys.stdin.buffer:
        if b'"wait"' in line:
            threading.Thread(target=respond_later, args=(line,)).start()
        else:
            respond(line)
