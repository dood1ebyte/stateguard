"""A mutating MCP tool that is not idempotent: ``create_charge`` appends one ledger line per run.

    python server.py LEDGER        (stdio)

The ledger file is the ground truth: one line, one effect.
"""

from __future__ import annotations

import sys

from mcp.server.mcpserver import MCPServer

LEDGER = sys.argv[1]
app = MCPServer("charges")


@app.tool()
def create_charge(order_id: str, amount_cents: int) -> str:
    """Charge an order. Not idempotent: every call writes a ledger row."""
    with open(LEDGER, "a", encoding="utf-8") as ledger:
        ledger.write(f"{order_id} {amount_cents}\n")
    return f"charged {order_id}"


if __name__ == "__main__":
    app.run("stdio")
