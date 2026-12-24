"""A practice refund server. It honours an idempotency key, as Stripe's API does.

    python server.py LEDGER        (stdio)

Its first answer is slow: the refund is saved at once and the reply comes four seconds later.
"""

from __future__ import annotations

import sqlite3
import sys

import anyio
from mcp.server.mcpserver import MCPServer

db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("CREATE TABLE IF NOT EXISTS refunds (id INTEGER PRIMARY KEY, key TEXT UNIQUE,"
           " order_id TEXT, rupees INTEGER)")  # fmt: skip
app = MCPServer("refunds")
slow = True


@app.tool()
async def refund_order(order_id: str, rupees: int, idempotency_key: str) -> str:
    """Refund an order. The same idempotency_key never refunds twice."""
    global slow
    db.execute("INSERT OR IGNORE INTO refunds (key, order_id, rupees) VALUES (?, ?, ?)",
               (idempotency_key, order_id, rupees))  # fmt: skip
    (refund,) = db.execute("SELECT id FROM refunds WHERE key = ?", (idempotency_key,)).fetchone()
    if slow:
        slow = False
        await anyio.sleep(4)
    return f"refund #{refund} for {order_id}: Rs {rupees}"


if __name__ == "__main__":
    app.run("stdio")
