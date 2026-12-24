"""A practice refund server over stdio, standard library only: ``python server.py LEDGER DELAY``.

A refund is a row, saved DELAY seconds after the call arrives; the answer goes out DELAY seconds
after that. The same ``key`` never refunds twice, across server restarts too.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time

db = sqlite3.connect(sys.argv[1], isolation_level=None, timeout=10)
db.execute("CREATE TABLE IF NOT EXISTS refunds (id INTEGER PRIMARY KEY, key TEXT UNIQUE)")
delay = float(sys.argv[2])


def answer(message: dict) -> dict:
    method = message["method"]
    if method == "initialize":
        return {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "refunds", "version": "1"},
        }
    if method == "tools/list":
        return {"tools": [{"name": "refund", "inputSchema": {"type": "object"}}]}
    if method != "tools/call":
        return {}
    key = message["params"]["arguments"].get("key")
    time.sleep(delay)
    db.execute("INSERT OR IGNORE INTO refunds (key) VALUES (?)", (key,))
    (row,) = db.execute("SELECT id FROM refunds WHERE key = ?", (key,)).fetchone()
    time.sleep(delay)
    return {"content": [{"type": "text", "text": f"refund #{row}"}], "isError": False}


for line in sys.stdin:
    message = json.loads(line)
    if "id" in message:
        print(
            json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": answer(message)}),
            flush=True,
        )
