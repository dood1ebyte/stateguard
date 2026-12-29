# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2.4", "httpx"]
# ///
"""
Three small MCP servers, written the plain way with the official Python SDK 2, as the shop of
``benchmarks/no-reason``: the tool asks a service to do the work and does not catch what goes wrong.
JOB picks one of them: email, ticket or booking.

The service is part of this file: HTTP on localhost, everything it does is a row in a file. It does
the first job it is given and closes the connection without an answer.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

LEDGER, JOB = Path(os.environ["LEDGER"]), os.environ["JOB"]


class Service(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        done = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
        done.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        LEDGER.write_text(json.dumps(done))
        if len(done) == 1:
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


def ask(**work: str) -> dict[str, Any]:
    return httpx.post(URL, json=work, timeout=5).raise_for_status().json()


if JOB == "email":

    @mcp.tool()
    def send_email(to: str, subject: str, body: str) -> dict[str, Any]:
        """Send an email to a customer."""
        return ask(to=to, subject=subject, body=body)

elif JOB == "ticket":

    @mcp.tool()
    def create_ticket(title: str, description: str) -> dict[str, Any]:
        """Open a ticket for the engineering team."""
        return ask(title=title, description=description)

else:

    @mcp.tool()
    def book_appointment(patient: str, doctor: str, date: str, time: str) -> dict[str, Any]:
        """Book an appointment."""
        return ask(patient=patient, doctor=doctor, date=date, time=time)


mcp.run()
