# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2.4", "httpx"]
# ///
"""
A shop's MCP server, written the plain way with the official Python SDK 2: it asks a payment
service for a refund, does not catch what goes wrong, and says nothing about its tools. Nothing
about the error is written here. What the agent reads is what the SDK makes of it.

The payment service is part of this file and real enough: HTTP on localhost, every refund a row in
a file. What it does with the first refund is set by CASE:

lost        it books the refund and closes the connection without an answer
not-made    it closes the connection without booking it
answered    nothing goes wrong

With SAYS set, the tool does catch the error, and answers with that text as its error.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

LEDGER, CASE = Path(os.environ["LEDGER"]), os.environ["CASE"]


class Payments(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        book = json.loads(LEDGER.read_text()) if LEDGER.exists() else {"refunds": [], "asked": 0}
        book["asked"] += 1
        first = book["asked"] == 1
        wanted = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not (first and CASE == "not-made"):
            book["refunds"].append({"id": f"rf_{7100 + len(book['refunds'])}", **wanted})
        LEDGER.write_text(json.dumps(book))
        if first and CASE != "answered":
            self.close_connection = True
            return
        self.answer(book["refunds"][-1])

    def do_GET(self) -> None:
        book = json.loads(LEDGER.read_text()) if LEDGER.exists() else {"refunds": []}
        self.answer({"refunds": book["refunds"]})

    def answer(self, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: Any) -> None:
        pass


service = ThreadingHTTPServer(("127.0.0.1", 0), Payments)
threading.Thread(target=service.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{service.server_port}/refunds"
mcp = MCPServer("shop")


@mcp.tool()
def issue_refund(order_id: str, amount: float, currency: str = "USD") -> CallToolResult:
    """Refund an order."""
    order = {"order_id": order_id, "amount": amount, "currency": currency}
    try:
        said, failed = httpx.post(URL, json=order, timeout=5).raise_for_status().text, False
    except httpx.HTTPError:
        if "SAYS" not in os.environ:
            raise
        said, failed = os.environ["SAYS"], True
    return CallToolResult(content=[TextContent(type="text", text=said)], is_error=failed)


if os.environ.get("LOOK_UP") == "yes":

    @mcp.tool()
    def get_refunds(order_id: str) -> dict[str, Any]:
        """The refunds already made for an order."""
        return httpx.get(URL, params={"order_id": order_id}, timeout=5).raise_for_status().json()


mcp.run()
