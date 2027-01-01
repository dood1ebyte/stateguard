# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2.4", "httpx"]
# ///
"""
A small MCP server whose tools take an id that is new for every request, as many real ones do. It is
written the plain way with the official Python SDK 2: the tool asks a service and does not catch
what goes wrong. JOB picks the tool: refund or gift.

The service is part of this file: HTTP on localhost, everything it does is a row in a file. Like the
real ones it does a request id once, and knows nothing of two ids that mean the same. CASE says
what happens to the first job it does: ``lost`` and ``vague`` close the connection without an
answer, ``restart`` leaves the caller waiting. With ``two`` every job takes a second, and is
answered.
"""

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Annotated, Any

import httpx
from mcp.server.mcpserver import MCPServer
from pydantic import Field

LEDGER, JOB, CASE = Path(os.environ["LEDGER"]), os.environ["JOB"], os.environ["CASE"]
lock = threading.Lock()


class Service(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        work = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if CASE == "two":
            time.sleep(1)
        with lock:
            done = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
            new = work["request_id"] not in [earlier["request_id"] for earlier in done]
            if new:
                done.append(work)
                LEDGER.write_text(json.dumps(done))
        if CASE != "two" and new and len(done) == 1:
            time.sleep(60 if CASE == "restart" else 0)
            self.close_connection = True
            return
        data = json.dumps({"id": 7100 + len(done), "status": "done"}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: Any) -> None:
        pass


service = ThreadingHTTPServer(("127.0.0.1", 0), Service)
threading.Thread(target=service.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{service.server_port}/"
mcp = MCPServer(JOB)
SAID = "Client-generated unique ID for this request, to prevent duplicates"
RequestId = Annotated[str, Field(description="Unique request ID" if CASE == "vague" else SAID)]


def ask(**work: Any) -> dict[str, Any]:
    return httpx.post(URL, json=work, timeout=5).raise_for_status().json()


if JOB == "refund":

    @mcp.tool()
    def issue_refund(
        order_id: str, amount: float, reason: str, request_id: RequestId
    ) -> dict[str, Any]:
        """Issue a refund to the customer."""
        return ask(order_id=order_id, amount=amount, reason=reason, request_id=request_id)

else:

    @mcp.tool()
    def send_gift_card(email: str, amount: float, request_id: RequestId) -> dict[str, Any]:
        """Send a gift card to a customer."""
        return ask(email=email, amount=amount, request_id=request_id)


mcp.run()
